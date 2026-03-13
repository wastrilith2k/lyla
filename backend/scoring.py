"""
Lyla Priority Scoring Engine
Uses LLM to analyze emails, meetings, and articles for user-specific prioritization
"""
import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
import httpx
import database as db

# LLM Configuration
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

# Cache TTL settings (in hours)
CACHE_TTL = {
    "email": 1,      # 1 hour - emails change frequently
    "meeting": 24,   # 24 hours - meetings are stable
    "article": 24    # 24 hours - articles don't change
}

# ============================================================================
# LLM Prompts
# ============================================================================

EMAIL_SCORING_PROMPT = """You are analyzing an email to determine its priority for the user.

USER PREFERENCES:
VIP Contacts: {vip_contacts}
Topics of Interest: {interests}
Topics to Deprioritize: {dislikes}

EMAIL:
From: {sender}
Subject: {subject}
Preview: {snippet}
Date: {date}

Analyze and score this email on three dimensions (0.0-1.0):

1. SENDER_SCORE: How important is this sender?
   - VIP contact = 0.9-1.0
   - Known work contact = 0.6-0.8
   - Newsletter/automated = 0.1-0.3

2. URGENCY_SCORE: How time-sensitive is this?
   - Deadline mentioned = 0.8-1.0
   - Action required soon = 0.6-0.8
   - Informational only = 0.2-0.4

3. RELEVANCE_SCORE: How relevant to user's interests?
   - Matches interests = 0.8-1.0
   - Neutral = 0.5
   - Matches dislikes = 0.1-0.3

Respond ONLY with valid JSON (no markdown, no explanation):
{{"sender_score": 0.X, "urgency_score": 0.X, "relevance_score": 0.X, "priority_score": 0.X, "reasoning": "One sentence explanation"}}
"""

MEETING_SCORING_PROMPT = """Analyze this calendar event for priority.

USER PREFERENCES:
VIP Contacts: {vip_contacts}
Topics of Interest: {interests}

EVENT:
Title: {summary}
Attendees: {attendees}
Description: {description}
Time: {start_time}
Days Until: {days_until}

Score this meeting on:
1. SENDER_SCORE: Based on attendee importance (VIPs present = high)
2. URGENCY_SCORE: Based on timing (today = 1.0, tomorrow = 0.8, this week = 0.5)
3. RELEVANCE_SCORE: Based on topic alignment with interests

Calculate priority_score as weighted average: sender*0.4 + urgency*0.35 + relevance*0.25

Respond ONLY with valid JSON (no markdown, no explanation):
{{"sender_score": 0.X, "urgency_score": 0.X, "relevance_score": 0.X, "priority_score": 0.X, "reasoning": "One sentence explanation"}}
"""

ARTICLE_SCORING_PROMPT = """Analyze this article's relevance to the user.

USER INTERESTS: {interests}
DISLIKED TOPICS: {dislikes}

ARTICLE:
Title: {title}
Source: {source}
Description: {description}

Rate interest level and generate appropriate summary:

If HIGH interest (0.8-1.0):
- User should definitely read this
- Provide detailed 2-3 sentence summary

If MEDIUM interest (0.5-0.79):
- Somewhat relevant, worth knowing about
- Provide brief 1 sentence summary

If LOW interest (0.0-0.49):
- Not very relevant
- Provide one-line mention only

Respond ONLY with valid JSON (no markdown, no explanation):
{{"interest_level": "high|medium|low", "relevance_score": 0.X, "summary": "...", "recommendation": "Read this about..." or null}}
"""

BATCH_EMAIL_SCORING_PROMPT = """You are analyzing multiple emails to determine their priority for the user.

USER PREFERENCES:
VIP Contacts: {vip_contacts}
Topics of Interest: {interests}
Topics to Deprioritize: {dislikes}

EMAILS TO ANALYZE:
{emails_json}

For EACH email, score on three dimensions (0.0-1.0):
- sender_score: VIP=0.9+, work contact=0.6-0.8, newsletter=0.1-0.3
- urgency_score: deadline=0.8+, action needed=0.6-0.8, info only=0.2-0.4
- relevance_score: matches interests=0.8+, neutral=0.5, matches dislikes=0.1-0.3
- priority_score: weighted average (sender*0.4 + urgency*0.35 + relevance*0.25)

Respond ONLY with a valid JSON array (no markdown, no explanation):
[{{"id": "email_id", "sender_score": 0.X, "urgency_score": 0.X, "relevance_score": 0.X, "priority_score": 0.X, "reasoning": "..."}}]
"""


# ============================================================================
# LLM Calling
# ============================================================================

async def call_llm_for_scoring(prompt: str) -> str:
    """Call LLM and return raw text response (non-streaming)"""
    if LLM_PROVIDER == "groq" and GROQ_API_KEY:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                json={
                    "model": GROQ_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "temperature": 0.3  # Lower temperature for consistent JSON
                },
                timeout=60
            )
            result = response.json()
            return result["choices"][0]["message"]["content"]
    else:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OLLAMA_HOST}/api/generate",
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.3}
                },
                timeout=60
            )
            result = response.json()
            return result.get("response", "")


def parse_json_response(text: str) -> Optional[Dict]:
    """Parse JSON from LLM response, handling common issues"""
    text = text.strip()

    # Remove markdown code blocks if present
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON in the response
        import re
        json_match = re.search(r'\{[^{}]*\}|\[[^\[\]]*\]', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
    return None


# ============================================================================
# Priority Scorer Class
# ============================================================================

class PriorityScorer:
    """Handles priority scoring for emails, meetings, and articles"""

    def __init__(self, user_id: int):
        self.user_id = user_id
        self.preferences = self._load_preferences()

    def _load_preferences(self) -> Dict[str, List[str]]:
        """Load user preferences from database"""
        prefs = db.get_user_preferences(self.user_id)

        result = {
            "vip_contacts": [],
            "interests": [],
            "dislikes": []
        }

        for pref in prefs:
            pref_type = pref.get("preference_type", "")
            pref_value = pref.get("preference_value", "")

            if pref_type == "vip_contact":
                result["vip_contacts"].append(pref_value)
            elif pref_type == "topic_interest":
                result["interests"].append(pref_value)
            elif pref_type == "topic_dislike":
                result["dislikes"].append(pref_value)

        return result

    def _get_preferences_str(self) -> tuple:
        """Get preferences as formatted strings"""
        vip = ", ".join(self.preferences["vip_contacts"]) or "None specified"
        interests = ", ".join(self.preferences["interests"]) or "None specified"
        dislikes = ", ".join(self.preferences["dislikes"]) or "None specified"
        return vip, interests, dislikes

    async def score_email(self, email: Dict[str, Any]) -> Dict[str, Any]:
        """Score a single email"""
        # Check cache first
        cached = db.get_priority_score(self.user_id, "email", email.get("id", ""))
        if cached:
            return {
                **email,
                "priority_score": cached["priority_score"],
                "urgency_score": cached["urgency_score"],
                "relevance_score": cached["relevance_score"],
                "sender_score": cached["sender_score"],
                "reasoning": cached["reasoning"]
            }

        vip, interests, dislikes = self._get_preferences_str()

        prompt = EMAIL_SCORING_PROMPT.format(
            vip_contacts=vip,
            interests=interests,
            dislikes=dislikes,
            sender=email.get("from", "Unknown"),
            subject=email.get("subject", "No Subject"),
            snippet=email.get("snippet", "")[:200],
            date=email.get("date", "")
        )

        try:
            response = await call_llm_for_scoring(prompt)
            scores = parse_json_response(response)

            if scores:
                # Cache the score
                db.store_priority_score(
                    user_id=self.user_id,
                    item_type="email",
                    item_id=email.get("id", ""),
                    priority_score=scores.get("priority_score", 0.5),
                    urgency_score=scores.get("urgency_score", 0.5),
                    relevance_score=scores.get("relevance_score", 0.5),
                    sender_score=scores.get("sender_score", 0.5),
                    reasoning=scores.get("reasoning", ""),
                    ttl_hours=CACHE_TTL["email"]
                )

                return {
                    **email,
                    "priority_score": scores.get("priority_score", 0.5),
                    "urgency_score": scores.get("urgency_score", 0.5),
                    "relevance_score": scores.get("relevance_score", 0.5),
                    "sender_score": scores.get("sender_score", 0.5),
                    "reasoning": scores.get("reasoning", "")
                }
        except Exception as e:
            print(f"Error scoring email: {e}")

        # Return with default scores on failure
        return {**email, "priority_score": 0.5, "urgency_score": 0.5,
                "relevance_score": 0.5, "sender_score": 0.5, "reasoning": ""}

    async def score_emails_batch(self, emails: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Score multiple emails efficiently using batch LLM call"""
        if not emails:
            return []

        # Check cache for existing scores
        email_ids = [e.get("id", "") for e in emails]
        cached_scores = db.get_priority_scores_batch(self.user_id, "email", email_ids)

        # Separate cached and uncached emails
        uncached_emails = []
        results = {}

        for email in emails:
            email_id = email.get("id", "")
            if email_id in cached_scores:
                cached = cached_scores[email_id]
                results[email_id] = {
                    **email,
                    "priority_score": cached["priority_score"],
                    "urgency_score": cached["urgency_score"],
                    "relevance_score": cached["relevance_score"],
                    "sender_score": cached["sender_score"],
                    "reasoning": cached["reasoning"]
                }
            else:
                uncached_emails.append(email)

        # Score uncached emails in batches of 5
        if uncached_emails:
            vip, interests, dislikes = self._get_preferences_str()

            for i in range(0, len(uncached_emails), 5):
                batch = uncached_emails[i:i+5]
                emails_for_prompt = [
                    {
                        "id": e.get("id", ""),
                        "from": e.get("from", "Unknown"),
                        "subject": e.get("subject", "No Subject"),
                        "snippet": e.get("snippet", "")[:150],
                        "date": e.get("date", "")
                    }
                    for e in batch
                ]

                prompt = BATCH_EMAIL_SCORING_PROMPT.format(
                    vip_contacts=vip,
                    interests=interests,
                    dislikes=dislikes,
                    emails_json=json.dumps(emails_for_prompt, indent=2)
                )

                try:
                    response = await call_llm_for_scoring(prompt)
                    scores_list = parse_json_response(response)

                    if scores_list and isinstance(scores_list, list):
                        scores_by_id = {s.get("id"): s for s in scores_list}

                        for email in batch:
                            email_id = email.get("id", "")
                            scores = scores_by_id.get(email_id, {})

                            # Cache the score
                            db.store_priority_score(
                                user_id=self.user_id,
                                item_type="email",
                                item_id=email_id,
                                priority_score=scores.get("priority_score", 0.5),
                                urgency_score=scores.get("urgency_score", 0.5),
                                relevance_score=scores.get("relevance_score", 0.5),
                                sender_score=scores.get("sender_score", 0.5),
                                reasoning=scores.get("reasoning", ""),
                                ttl_hours=CACHE_TTL["email"]
                            )

                            results[email_id] = {
                                **email,
                                "priority_score": scores.get("priority_score", 0.5),
                                "urgency_score": scores.get("urgency_score", 0.5),
                                "relevance_score": scores.get("relevance_score", 0.5),
                                "sender_score": scores.get("sender_score", 0.5),
                                "reasoning": scores.get("reasoning", "")
                            }
                    else:
                        # Fallback: score individually
                        for email in batch:
                            scored = await self.score_email(email)
                            results[email.get("id", "")] = scored

                except Exception as e:
                    print(f"Error batch scoring emails: {e}")
                    # Fallback: add with default scores
                    for email in batch:
                        results[email.get("id", "")] = {
                            **email, "priority_score": 0.5, "urgency_score": 0.5,
                            "relevance_score": 0.5, "sender_score": 0.5, "reasoning": ""
                        }

        # Return in original order, sorted by priority
        scored_emails = [results.get(e.get("id", ""), e) for e in emails]
        scored_emails.sort(key=lambda x: x.get("priority_score", 0), reverse=True)
        return scored_emails

    async def score_meeting(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Score a single calendar event"""
        # Check cache first
        cached = db.get_priority_score(self.user_id, "meeting", event.get("id", ""))
        if cached:
            return {
                **event,
                "priority_score": cached["priority_score"],
                "urgency_score": cached["urgency_score"],
                "relevance_score": cached["relevance_score"],
                "sender_score": cached["sender_score"],
                "reasoning": cached["reasoning"]
            }

        vip, interests, _ = self._get_preferences_str()

        # Calculate days until event
        start_time = event.get("start", "")
        days_until = 7  # default
        try:
            if "T" in start_time:
                event_date = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
            else:
                event_date = datetime.fromisoformat(start_time)
            days_until = max(0, (event_date.date() - datetime.now().date()).days)
        except:
            pass

        attendees = event.get("attendees", [])
        if isinstance(attendees, list):
            attendees_str = ", ".join([a.get("email", str(a)) if isinstance(a, dict) else str(a) for a in attendees[:5]])
        else:
            attendees_str = str(attendees)

        prompt = MEETING_SCORING_PROMPT.format(
            vip_contacts=vip,
            interests=interests,
            summary=event.get("summary", "No Title"),
            attendees=attendees_str or "None listed",
            description=event.get("description", "")[:200] or "No description",
            start_time=start_time,
            days_until=days_until
        )

        try:
            response = await call_llm_for_scoring(prompt)
            scores = parse_json_response(response)

            if scores:
                db.store_priority_score(
                    user_id=self.user_id,
                    item_type="meeting",
                    item_id=event.get("id", ""),
                    priority_score=scores.get("priority_score", 0.5),
                    urgency_score=scores.get("urgency_score", 0.5),
                    relevance_score=scores.get("relevance_score", 0.5),
                    sender_score=scores.get("sender_score", 0.5),
                    reasoning=scores.get("reasoning", ""),
                    ttl_hours=CACHE_TTL["meeting"]
                )

                return {
                    **event,
                    "priority_score": scores.get("priority_score", 0.5),
                    "urgency_score": scores.get("urgency_score", 0.5),
                    "relevance_score": scores.get("relevance_score", 0.5),
                    "sender_score": scores.get("sender_score", 0.5),
                    "reasoning": scores.get("reasoning", "")
                }
        except Exception as e:
            print(f"Error scoring meeting: {e}")

        return {**event, "priority_score": 0.5, "urgency_score": 0.5,
                "relevance_score": 0.5, "sender_score": 0.5, "reasoning": ""}

    async def score_meetings_batch(self, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Score multiple calendar events"""
        scored = []
        for event in events:
            scored_event = await self.score_meeting(event)
            scored.append(scored_event)

        # Sort by priority, then by start time for same priority
        scored.sort(key=lambda x: (-x.get("priority_score", 0), x.get("start", "")))
        return scored

    async def score_article(self, article: Dict[str, Any]) -> Dict[str, Any]:
        """Score a single article and generate summary"""
        article_id = str(article.get("id", article.get("url", "")))

        # Check cache first
        cached = db.get_priority_score(self.user_id, "article", article_id)
        if cached:
            return {
                **article,
                "relevance_score": cached["relevance_score"],
                "interest_level": self._score_to_level(cached["relevance_score"]),
                "summary": cached["reasoning"],  # We store summary in reasoning field
                "recommendation": None  # Would need separate field to store this
            }

        _, interests, dislikes = self._get_preferences_str()

        prompt = ARTICLE_SCORING_PROMPT.format(
            interests=interests,
            dislikes=dislikes,
            title=article.get("title", "No Title"),
            source=article.get("source", article.get("sources", ["Unknown"])),
            description=article.get("description", "")[:300] or "No description"
        )

        try:
            response = await call_llm_for_scoring(prompt)
            result = parse_json_response(response)

            if result:
                relevance = result.get("relevance_score", 0.5)
                interest_level = result.get("interest_level", self._score_to_level(relevance))
                summary = result.get("summary", "")
                recommendation = result.get("recommendation")

                # Cache the score (store summary in reasoning field)
                db.store_priority_score(
                    user_id=self.user_id,
                    item_type="article",
                    item_id=article_id,
                    priority_score=relevance,
                    relevance_score=relevance,
                    reasoning=summary,
                    ttl_hours=CACHE_TTL["article"]
                )

                # Also update article in database if it has an ID
                if article.get("id"):
                    db.update_article_relevance_and_summary(
                        article["id"], relevance, summary
                    )

                return {
                    **article,
                    "relevance_score": relevance,
                    "interest_level": interest_level,
                    "summary": summary,
                    "recommendation": recommendation
                }
        except Exception as e:
            print(f"Error scoring article: {e}")

        return {
            **article,
            "relevance_score": 0.5,
            "interest_level": "medium",
            "summary": article.get("description", "")[:100],
            "recommendation": None
        }

    def _score_to_level(self, score: float) -> str:
        """Convert numeric score to interest level"""
        if score >= 0.8:
            return "high"
        elif score >= 0.5:
            return "medium"
        return "low"

    async def score_articles_batch(self, articles: List[Dict[str, Any]],
                                    limit: int = 15) -> Dict[str, List[Dict[str, Any]]]:
        """
        Score and categorize articles into interest tiers.
        Returns dict with high_interest, medium_interest, and other_headlines.
        """
        scored = []

        for article in articles:
            scored_article = await self.score_article(article)
            scored.append(scored_article)

        # Sort by relevance score
        scored.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)

        # Categorize into tiers
        high_interest = []
        medium_interest = []
        other_headlines = []

        for article in scored:
            level = article.get("interest_level", "medium")
            if level == "high" and len(high_interest) < 5:
                high_interest.append(article)
            elif level == "medium" and len(medium_interest) < 10:
                medium_interest.append(article)
            else:
                other_headlines.append({
                    "title": article.get("title", ""),
                    "source": article.get("source", article.get("sources", [])),
                    "url": article.get("url", "")
                })

        return {
            "high_interest": high_interest,
            "medium_interest": medium_interest,
            "other_headlines": other_headlines[:10]  # Limit to 10 headlines
        }
