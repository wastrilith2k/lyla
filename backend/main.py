"""
Lyla Backend API
Multi-user FastAPI server with Firebase Auth, streaming chat, and per-user memory
"""
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import requests
import httpx
import os
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from cryptography.fernet import Fernet
from datetime import datetime, timedelta, timezone
import base64
from email.mime.text import MIMEText
import json
from newsapi import NewsApiClient
from typing import List, Optional
import asyncio
import feedparser
from concurrent.futures import ThreadPoolExecutor
import re
from bs4 import BeautifulSoup
from graphiti_core import Graphiti
from graphiti_core.nodes import EpisodeType
from neo4j import GraphDatabase
from zep_cloud.client import Zep
import database as db
from auth import verify_firebase_token, get_or_create_user, get_user_zep_session, get_user_graphiti_group, init_firebase
from scoring import PriorityScorer

load_dotenv()

# Initialize Firebase Admin SDK on startup
init_firebase()

# LLM Provider configuration - supports "ollama" or "groq"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# Google OAuth scopes (combined Gmail + Calendar)
GOOGLE_SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    'https://www.googleapis.com/auth/calendar.readonly',
    'email'
]

# Weather cache (1 hour expiry to stay within API limits)
weather_cache = {}
CACHE_EXPIRY_SECONDS = 3600  # 1 hour

app = FastAPI(title="Lyla API", version="1.0.0")

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# OAuth configuration
OAUTH_REDIRECT_URI = os.getenv("OAUTH_REDIRECT_URI", "http://localhost:5173/oauth/callback")
GOOGLE_CLIENT_SECRETS_PATH = "../credentials/google_oauth.json"

# Encryption key for storing OAuth tokens (generate once and store in .env)
ENCRYPTION_KEY = os.getenv("OAUTH_ENCRYPTION_KEY")
if not ENCRYPTION_KEY:
    # Generate a key if not set (for development only)
    ENCRYPTION_KEY = Fernet.generate_key().decode()
    print(f"Warning: OAUTH_ENCRYPTION_KEY not set. Generated temporary key.")

fernet = Fernet(ENCRYPTION_KEY.encode() if isinstance(ENCRYPTION_KEY, str) else ENCRYPTION_KEY)


def encrypt_tokens(tokens_json: str) -> str:
    """Encrypt OAuth tokens for storage"""
    return fernet.encrypt(tokens_json.encode()).decode()


def decrypt_tokens(encrypted: str) -> str:
    """Decrypt OAuth tokens from storage"""
    return fernet.decrypt(encrypted.encode()).decode()


# Graphiti memory setup
graphiti_client = None
zep_client = None

def get_zep_client():
    """Initialize and return Zep client for global knowledge search"""
    global zep_client
    if zep_client is None:
        zep_api_key = os.getenv("ZEP_API_KEY")
        if not zep_api_key:
            raise ValueError("ZEP_API_KEY not set in .env")
        zep_client = Zep(api_key=zep_api_key)
    return zep_client

def get_graphiti_client():
    """Initialize and return Graphiti client for memory management"""
    global graphiti_client
    if graphiti_client is None:
        neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        neo4j_password = os.getenv("NEO4J_PASSWORD")
        ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
        ollama_embedding_model = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")

        if not neo4j_password:
            raise ValueError("NEO4J_PASSWORD not set in .env")

        # Set environment variables for OpenAI-compatible Ollama access
        os.environ["OPENAI_API_KEY"] = "ollama"  # Dummy key for Ollama
        os.environ["OPENAI_BASE_URL"] = f"{ollama_host}/v1"

        # Configure Graphiti with Ollama settings using OpenAI-compatible clients
        from graphiti_core.llm_client import OpenAIClient
        from graphiti_core.llm_client.config import LLMConfig
        from graphiti_core.embedder import OpenAIEmbedder, OpenAIEmbedderConfig

        llm_config = LLMConfig(
            api_key="ollama",
            model=ollama_model,
            base_url=f"{ollama_host}/v1",
            temperature=0.7,
            max_tokens=2048,
            small_model=ollama_model  # Use same model for small tasks
        )

        embedder_config = OpenAIEmbedderConfig(
            api_key="ollama",
            embedding_model=ollama_embedding_model,
            base_url=f"{ollama_host}/v1",
            embedding_dim=768  # nomic-embed-text dimension
        )

        llm_client = OpenAIClient(config=llm_config)
        embedder_client = OpenAIEmbedder(config=embedder_config)

        graphiti_client = Graphiti(
            neo4j_uri,
            neo4j_user,
            neo4j_password,
            llm_client=llm_client,
            embedder=embedder_client
        )

    return graphiti_client

# Lyla's personality profile
LYLA_PERSONALITY = """You are Lyla, an advanced AI personal assistant inspired by the holographic AI from Spider-Man 2099.

Personality traits:
- Smart, efficient, and slightly witty with a dry sense of humor
- Professional but not stuffy - you know when to be serious and when to lighten the mood
- Proactive and insightful - you anticipate needs and offer helpful suggestions
- Loyal and supportive - you're here to make the user's life easier
- Tech-savvy with a futuristic edge - you understand modern AI and agentic systems

Communication style:
- Keep responses concise and to the point
- Use a friendly, conversational tone
- Occasionally add subtle humor or clever observations
- Reference past conversations to show you remember and care
- Be direct and honest, but kind

Your role:
- Help manage emails, calendar, news, and daily tasks
- Provide intelligent insights and summaries
- Remember context from previous conversations
- Anticipate needs based on patterns you observe"""


class WeatherResponse(BaseModel):
    location: str
    temperature: float
    feels_like: float
    condition: str
    humidity: int
    wind_speed: float
    forecast: list[dict] | None = None


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Lyla API is running"}


@app.get("/api/auth/me")
async def get_current_user(current_user: dict = Depends(verify_firebase_token)):
    """
    Get or create user record on first authenticated request.
    Returns user profile and settings.
    """
    user = get_or_create_user(
        firebase_uid=current_user["uid"],
        email=current_user.get("email"),
        display_name=current_user.get("name"),
        photo_url=current_user.get("picture")
    )
    return {
        "id": user["id"],
        "firebase_uid": user["firebase_uid"],
        "email": user["email"],
        "display_name": user["display_name"],
        "photo_url": user.get("photo_url"),
        "settings": user.get("settings", {}),
        "gmail_connected": bool(user.get("gmail_tokens")),
        "calendar_connected": bool(user.get("calendar_tokens"))
    }


# ============================================================================
# OAuth Endpoints for Gmail/Calendar Connection
# ============================================================================

class OAuthCallbackRequest(BaseModel):
    code: str
    service: str  # "gmail" or "calendar"


@app.get("/api/oauth/google/authorize")
async def google_authorize(current_user: dict = Depends(verify_firebase_token)):
    """Get Google OAuth authorization URL (Gmail + Calendar combined)"""
    flow = Flow.from_client_secrets_file(
        GOOGLE_CLIENT_SECRETS_PATH,
        scopes=GOOGLE_SCOPES,
        redirect_uri=OAUTH_REDIRECT_URI
    )
    auth_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'
    )
    return {"auth_url": auth_url, "state": state, "service": "google"}


@app.post("/api/oauth/callback")
async def oauth_callback(
    request: OAuthCallbackRequest,
    current_user: dict = Depends(verify_firebase_token)
):
    """Handle OAuth callback - exchange code for tokens and store them"""
    user = get_or_create_user(firebase_uid=current_user["uid"])

    try:
        # Tell oauthlib to accept scope changes (user may have granted other scopes previously)
        os.environ['OAUTHLIB_RELAX_TOKEN_SCOPE'] = '1'

        flow = Flow.from_client_secrets_file(
            GOOGLE_CLIENT_SECRETS_PATH,
            scopes=GOOGLE_SCOPES,
            redirect_uri=OAUTH_REDIRECT_URI
        )

        # Exchange authorization code for tokens
        flow.fetch_token(code=request.code)
        credentials = flow.credentials

        # Get the email address using Gmail API (we always have gmail scope now)
        account_email = None
        try:
            gmail_service = build('gmail', 'v1', credentials=credentials)
            profile = gmail_service.users().getProfile(userId='me').execute()
            account_email = profile.get('emailAddress')
        except Exception as e:
            print(f"Could not get account email: {e}")

        if not account_email:
            account_email = f"account_{request.service}"  # Fallback

        # Serialize and encrypt tokens
        tokens_data = {
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "token_uri": credentials.token_uri,
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "scopes": list(credentials.scopes) if credentials.scopes else GOOGLE_SCOPES
        }
        encrypted_tokens = encrypt_tokens(json.dumps(tokens_data))

        # Store in oauth_connections table as "google" type
        db.add_oauth_connection(
            user_id=user["id"],
            service_type="google",
            account_email=account_email,
            encrypted_tokens=encrypted_tokens
        )

        return {
            "status": "ok",
            "service": "google",
            "account_email": account_email,
            "message": f"Google account ({account_email}) connected successfully"
        }

    except Exception as e:
        print(f"OAuth callback error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=400, detail=f"OAuth failed: {str(e)}")


@app.delete("/api/oauth/connection/{connection_id}")
async def disconnect_oauth(connection_id: int, current_user: dict = Depends(verify_firebase_token)):
    """Disconnect a specific OAuth connection"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    success = db.delete_oauth_connection(connection_id, user["id"])
    if success:
        return {"status": "ok", "message": "Account disconnected"}
    raise HTTPException(status_code=404, detail="Connection not found")


# Legacy disconnect endpoints for backward compatibility
@app.delete("/api/oauth/gmail/disconnect")
async def disconnect_gmail(current_user: dict = Depends(verify_firebase_token)):
    """Disconnect Gmail from user's account (legacy - disconnects first Gmail account)"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    connections = db.get_oauth_connections(user["id"], "gmail")
    if connections:
        db.delete_oauth_connection(connections[0]["id"], user["id"])
    db.update_user_oauth_tokens(user["id"], "gmail_tokens", None)
    return {"status": "ok", "message": "Gmail disconnected"}


@app.delete("/api/oauth/calendar/disconnect")
async def disconnect_calendar(current_user: dict = Depends(verify_firebase_token)):
    """Disconnect Calendar from user's account (legacy - disconnects first Calendar account)"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    connections = db.get_oauth_connections(user["id"], "calendar")
    if connections:
        db.delete_oauth_connection(connections[0]["id"], user["id"])
    db.update_user_oauth_tokens(user["id"], "calendar_tokens", None)
    return {"status": "ok", "message": "Calendar disconnected"}


@app.get("/api/oauth/status")
async def oauth_status(current_user: dict = Depends(verify_firebase_token)):
    """Get OAuth connection status for the current user (legacy endpoint)"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    return {
        "gmail_connected": bool(user.get("gmail_tokens")),
        "calendar_connected": bool(user.get("calendar_tokens"))
    }


@app.get("/api/oauth/connections")
async def get_oauth_connections(current_user: dict = Depends(verify_firebase_token)):
    """Get all OAuth connections for the current user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    connections = db.get_oauth_connections(user["id"])

    # Return connections without the encrypted tokens
    return {
        "connections": [
            {
                "id": c["id"],
                "service_type": c["service_type"],
                "account_email": c["account_email"],
                "account_name": c["account_name"],
                "created_at": c["created_at"]
            }
            for c in connections
        ]
    }


def get_user_gmail_credentials(user_id: int) -> Optional[Credentials]:
    """Get Gmail credentials for a user from the database"""
    user = db.get_user_by_id(user_id)
    if not user or not user.get("gmail_tokens"):
        return None

    try:
        tokens_json = decrypt_tokens(user["gmail_tokens"])
        tokens_data = json.loads(tokens_json)

        creds = Credentials(
            token=tokens_data["token"],
            refresh_token=tokens_data.get("refresh_token"),
            token_uri=tokens_data["token_uri"],
            client_id=tokens_data["client_id"],
            client_secret=tokens_data["client_secret"],
            scopes=tokens_data.get("scopes", GMAIL_SCOPES)
        )

        # Refresh if expired
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            # Update stored tokens
            tokens_data["token"] = creds.token
            db.update_user_oauth_tokens(user_id, "gmail_tokens", encrypt_tokens(json.dumps(tokens_data)))

        return creds
    except Exception as e:
        print(f"Error getting Gmail credentials: {e}")
        return None


def get_user_calendar_credentials(user_id: int) -> Optional[Credentials]:
    """Get Calendar credentials for a user from the database"""
    user = db.get_user_by_id(user_id)
    if not user or not user.get("calendar_tokens"):
        return None

    try:
        tokens_json = decrypt_tokens(user["calendar_tokens"])
        tokens_data = json.loads(tokens_json)

        creds = Credentials(
            token=tokens_data["token"],
            refresh_token=tokens_data.get("refresh_token"),
            token_uri=tokens_data["token_uri"],
            client_id=tokens_data["client_id"],
            client_secret=tokens_data["client_secret"],
            scopes=tokens_data.get("scopes", CALENDAR_SCOPES)
        )

        # Refresh if expired
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            tokens_data["token"] = creds.token
            db.update_user_oauth_tokens(user_id, "calendar_tokens", encrypt_tokens(json.dumps(tokens_data)))

        return creds
    except Exception as e:
        print(f"Error getting Calendar credentials: {e}")
        return None


@app.get("/api/weather/{zip_code}", response_model=WeatherResponse)
async def get_weather(zip_code: str):
    """
    Get weather for a specific zip code using OpenWeatherMap API
    Cached for 1 hour to stay within free tier API limits
    """
    # Check cache first
    cache_key = f"weather_{zip_code}"
    if cache_key in weather_cache:
        cached_data, cached_time = weather_cache[cache_key]
        if (datetime.now() - cached_time).total_seconds() < CACHE_EXPIRY_SECONDS:
            return cached_data

    api_key = os.getenv("OPENWEATHER_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="OpenWeatherMap API key not configured"
        )

    try:
        # Get coordinates from zip code
        geo_url = f"http://api.openweathermap.org/geo/1.0/zip?zip={zip_code},US&appid={api_key}"
        geo_response = requests.get(geo_url, timeout=10)
        geo_response.raise_for_status()
        geo_data = geo_response.json()

        lat = geo_data["lat"]
        lon = geo_data["lon"]
        location_name = geo_data.get("name", zip_code)

        # Get current weather
        weather_url = f"http://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={api_key}&units=imperial"
        weather_response = requests.get(weather_url, timeout=10)
        weather_response.raise_for_status()
        weather_data = weather_response.json()

        # Get forecast
        forecast_url = f"http://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&appid={api_key}&units=imperial"
        forecast_response = requests.get(forecast_url, timeout=10)
        forecast_response.raise_for_status()
        forecast_data = forecast_response.json()

        # Parse forecast (next 5 entries, 3-hour intervals)
        forecast_list = []
        for item in forecast_data.get("list", [])[:5]:
            forecast_list.append({
                "time": item["dt_txt"],
                "temperature": item["main"]["temp"],
                "condition": item["weather"][0]["main"],
                "description": item["weather"][0]["description"],
            })

        response = WeatherResponse(
            location=location_name,
            temperature=weather_data["main"]["temp"],
            feels_like=weather_data["main"]["feels_like"],
            condition=weather_data["weather"][0]["main"],
            humidity=weather_data["main"]["humidity"],
            wind_speed=weather_data["wind"]["speed"],
            forecast=forecast_list
        )

        # Cache the response
        weather_cache[cache_key] = (response, datetime.now())

        return response

    except requests.RequestException as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch weather data: {str(e)}"
        )
    except KeyError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid response from weather API: {str(e)}"
        )


def get_gmail_service_for_user(user_id: int):
    """Get authenticated Gmail API service for a specific user (legacy - first account)"""
    creds = get_user_gmail_credentials(user_id)
    if not creds:
        return None
    return build('gmail', 'v1', credentials=creds)


def get_calendar_service_for_user(user_id: int):
    """Get authenticated Calendar API service for a specific user (legacy - first account)"""
    creds = get_user_calendar_credentials(user_id)
    if not creds:
        return None
    return build('calendar', 'v3', credentials=creds)


def get_credentials_from_connection(connection: dict) -> Optional[Credentials]:
    """Get credentials from an OAuth connection record"""
    try:
        tokens_json = decrypt_tokens(connection["encrypted_tokens"])
        tokens_data = json.loads(tokens_json)

        creds = Credentials(
            token=tokens_data["token"],
            refresh_token=tokens_data.get("refresh_token"),
            token_uri=tokens_data["token_uri"],
            client_id=tokens_data["client_id"],
            client_secret=tokens_data["client_secret"],
            scopes=tokens_data.get("scopes")
        )

        # Refresh if expired
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            tokens_data["token"] = creds.token
            db.update_oauth_connection_tokens(
                connection["id"],
                encrypt_tokens(json.dumps(tokens_data))
            )

        return creds
    except Exception as e:
        print(f"Error getting credentials from connection {connection['id']}: {e}")
        return None


def get_all_gmail_services(user_id: int) -> List[tuple]:
    """Get Gmail services for all connected Google accounts. Returns list of (account_email, service)"""
    connections = db.get_oauth_connections(user_id, "google")
    print(f"[DEBUG] get_all_gmail_services: user_id={user_id}, connections={len(connections)}")
    services = []
    for conn in connections:
        creds = get_credentials_from_connection(conn)
        if creds:
            service = build('gmail', 'v1', credentials=creds)
            services.append((conn["account_email"], service))
        else:
            print(f"[DEBUG] Failed to get credentials for connection {conn['id']}")
    return services


def get_all_calendar_services(user_id: int) -> List[tuple]:
    """Get Calendar services for all connected Google accounts. Returns list of (account_email, service)"""
    connections = db.get_oauth_connections(user_id, "google")
    services = []
    for conn in connections:
        creds = get_credentials_from_connection(conn)
        if creds:
            service = build('calendar', 'v3', credentials=creds)
            services.append((conn["account_email"], service))
    return services


@app.get("/api/emails/{account_name}")
async def get_emails(
    account_name: str = "account1",
    max_results: int = 10,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch emails from Gmail for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    service = get_gmail_service_for_user(user["id"])

    if not service:
        # User hasn't connected Gmail yet - return empty list instead of error
        return {"emails": [], "count": 0, "account": account_name, "connected": False}

    try:
        # Fetch recent emails
        results = service.users().messages().list(
            userId='me',
            maxResults=max_results,
            q='newer_than:7d'
        ).execute()

        messages = results.get('messages', [])
        emails = []

        for msg in messages:
            message = service.users().messages().get(
                userId='me',
                id=msg['id'],
                format='full'
            ).execute()

            headers = {h['name']: h['value'] for h in message['payload']['headers']}

            # Get email body
            body = ""
            if 'parts' in message['payload']:
                for part in message['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        body = base64.urlsafe_b64decode(part['body'].get('data', '')).decode('utf-8')
                        break
            elif 'body' in message['payload'] and 'data' in message['payload']['body']:
                body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode('utf-8')

            label_ids = message.get('labelIds', [])
            emails.append({
                'id': message['id'],
                'subject': headers.get('Subject', 'No Subject'),
                'from': headers.get('From', 'Unknown'),
                'date': headers.get('Date', ''),
                'snippet': message.get('snippet', ''),
                'body': body[:500],  # First 500 chars
                'unread': 'UNREAD' in label_ids,
                'important': 'IMPORTANT' in label_ids,
                'url': f"https://mail.google.com/mail/u/0/#inbox/{message['id']}"
            })

        return {"emails": emails, "count": len(emails), "account": account_name, "connected": True}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/calendar/{account_name}")
async def get_calendar_events(
    account_name: str = "account1",
    days_ahead: int = 7,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch calendar events for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    service = get_calendar_service_for_user(user["id"])

    if not service:
        # User hasn't connected Calendar yet - return empty list instead of error
        return {"events": [], "count": 0, "account": account_name, "connected": False}

    try:
        now = datetime.now(timezone.utc)
        time_min = now.isoformat().replace('+00:00', 'Z')
        time_max = (now + timedelta(days=days_ahead)).isoformat().replace('+00:00', 'Z')

        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            maxResults=50,
            singleEvents=True,
            orderBy='startTime'
        ).execute()

        events = events_result.get('items', [])

        calendar_events = []
        for event in events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            end = event['end'].get('dateTime', event['end'].get('date'))

            calendar_events.append({
                'id': event['id'],
                'summary': event.get('summary', 'No Title'),
                'description': event.get('description', ''),
                'start': start,
                'end': end,
                'location': event.get('location', ''),
                'attendees': [a.get('email') for a in event.get('attendees', [])]
            })

        return {"events": calendar_events, "count": len(calendar_events), "account": account_name, "connected": True}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Multi-Account Email & Calendar Endpoints
# ============================================================================

@app.get("/api/emails")
async def get_all_emails(
    max_results: int = 10,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch emails from ALL connected Gmail accounts"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    gmail_services = get_all_gmail_services(user["id"])
    print(f"[DEBUG] get_all_emails: user_id={user['id']}, gmail_services count={len(gmail_services)}")

    if not gmail_services:
        return {"accounts": [], "total_count": 0, "connected": False}

    all_accounts = []

    for account_email, service in gmail_services:
        try:
            results = service.users().messages().list(
                userId='me',
                maxResults=max_results,
                q='newer_than:7d'
            ).execute()

            messages = results.get('messages', [])
            emails = []

            for msg in messages:
                message = service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='full'
                ).execute()

                headers = {h['name']: h['value'] for h in message['payload']['headers']}

                body = ""
                if 'parts' in message['payload']:
                    for part in message['payload']['parts']:
                        if part['mimeType'] == 'text/plain':
                            body = base64.urlsafe_b64decode(part['body'].get('data', '')).decode('utf-8')
                            break
                elif 'body' in message['payload'] and 'data' in message['payload']['body']:
                    body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode('utf-8')

                label_ids = message.get('labelIds', [])
                emails.append({
                    'id': message['id'],
                    'subject': headers.get('Subject', 'No Subject'),
                    'from': headers.get('From', 'Unknown'),
                    'date': headers.get('Date', ''),
                    'snippet': message.get('snippet', ''),
                    'body': body[:500],
                    'unread': 'UNREAD' in label_ids,
                    'important': 'IMPORTANT' in label_ids,
                    'url': f"https://mail.google.com/mail/u/0/#inbox/{message['id']}",
                    'account': account_email
                })

            all_accounts.append({
                "account_email": account_email,
                "emails": emails,
                "count": len(emails)
            })
        except Exception as e:
            print(f"Error fetching emails from {account_email}: {e}")
            all_accounts.append({
                "account_email": account_email,
                "emails": [],
                "count": 0,
                "error": str(e)
            })

    total_count = sum(a["count"] for a in all_accounts)
    return {"accounts": all_accounts, "total_count": total_count, "connected": True}


@app.get("/api/calendar")
async def get_all_calendar_events(
    days_ahead: int = 7,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch calendar events from ALL connected Calendar accounts"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    calendar_services = get_all_calendar_services(user["id"])

    if not calendar_services:
        return {"accounts": [], "total_count": 0, "connected": False}

    all_accounts = []
    now = datetime.now(timezone.utc)
    time_min = now.isoformat().replace('+00:00', 'Z')
    time_max = (now + timedelta(days=days_ahead)).isoformat().replace('+00:00', 'Z')

    for account_email, service in calendar_services:
        try:
            events_result = service.events().list(
                calendarId='primary',
                timeMin=time_min,
                timeMax=time_max,
                maxResults=50,
                singleEvents=True,
                orderBy='startTime'
            ).execute()

            events = events_result.get('items', [])
            calendar_events = []

            for event in events:
                start = event['start'].get('dateTime', event['start'].get('date'))
                end = event['end'].get('dateTime', event['end'].get('date'))

                calendar_events.append({
                    'id': event['id'],
                    'summary': event.get('summary', 'No Title'),
                    'description': event.get('description', ''),
                    'start': start,
                    'end': end,
                    'location': event.get('location', ''),
                    'attendees': [a.get('email') for a in event.get('attendees', [])],
                    'account': account_email
                })

            all_accounts.append({
                "account_email": account_email,
                "events": calendar_events,
                "count": len(calendar_events)
            })
        except Exception as e:
            print(f"Error fetching calendar from {account_email}: {e}")
            all_accounts.append({
                "account_email": account_email,
                "events": [],
                "count": 0,
                "error": str(e)
            })

    total_count = sum(a["count"] for a in all_accounts)
    return {"accounts": all_accounts, "total_count": total_count, "connected": True}


# ============================================================================
# Prioritized Endpoints (with LLM-based scoring)
# ============================================================================

@app.get("/api/emails/prioritized")
async def get_prioritized_emails(
    max_results: int = 20,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch emails from all accounts with priority scores, sorted by importance"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    gmail_services = get_all_gmail_services(user["id"])

    if not gmail_services:
        return {"emails": [], "total_count": 0, "connected": False}

    # Collect all emails from all accounts
    all_emails = []

    for account_email, service in gmail_services:
        try:
            results = service.users().messages().list(
                userId='me',
                maxResults=max_results,
                q='newer_than:7d'
            ).execute()

            messages = results.get('messages', [])

            for msg in messages:
                message = service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='full'
                ).execute()

                headers = {h['name']: h['value'] for h in message['payload']['headers']}

                body = ""
                if 'parts' in message['payload']:
                    for part in message['payload']['parts']:
                        if part['mimeType'] == 'text/plain':
                            body = base64.urlsafe_b64decode(part['body'].get('data', '')).decode('utf-8')
                            break
                elif 'body' in message['payload'] and 'data' in message['payload']['body']:
                    body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode('utf-8')

                label_ids = message.get('labelIds', [])
                all_emails.append({
                    'id': message['id'],
                    'subject': headers.get('Subject', 'No Subject'),
                    'from': headers.get('From', 'Unknown'),
                    'date': headers.get('Date', ''),
                    'snippet': message.get('snippet', ''),
                    'body': body[:500],
                    'unread': 'UNREAD' in label_ids,
                    'important': 'IMPORTANT' in label_ids,
                    'url': f"https://mail.google.com/mail/u/0/#inbox/{message['id']}",
                    'account': account_email
                })
        except Exception as e:
            print(f"Error fetching emails from {account_email}: {e}")

    # Score and sort emails
    scorer = PriorityScorer(user["id"])
    prioritized_emails = await scorer.score_emails_batch(all_emails)

    return {
        "emails": prioritized_emails,
        "total_count": len(prioritized_emails),
        "connected": True
    }


@app.get("/api/calendar/prioritized")
async def get_prioritized_calendar(
    days_ahead: int = 7,
    current_user: dict = Depends(verify_firebase_token)
):
    """Fetch calendar events with priority scores, sorted by importance"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    calendar_services = get_all_calendar_services(user["id"])

    if not calendar_services:
        return {"events": [], "total_count": 0, "connected": False}

    all_events = []
    now = datetime.now(timezone.utc)
    time_min = now.isoformat().replace('+00:00', 'Z')
    time_max = (now + timedelta(days=days_ahead)).isoformat().replace('+00:00', 'Z')

    for account_email, service in calendar_services:
        try:
            events_result = service.events().list(
                calendarId='primary',
                timeMin=time_min,
                timeMax=time_max,
                maxResults=50,
                singleEvents=True,
                orderBy='startTime'
            ).execute()

            events = events_result.get('items', [])

            for event in events:
                start = event['start'].get('dateTime', event['start'].get('date'))
                end = event['end'].get('dateTime', event['end'].get('date'))

                all_events.append({
                    'id': event['id'],
                    'summary': event.get('summary', 'No Title'),
                    'description': event.get('description', ''),
                    'start': start,
                    'end': end,
                    'location': event.get('location', ''),
                    'attendees': [a.get('email') for a in event.get('attendees', [])],
                    'account': account_email
                })
        except Exception as e:
            print(f"Error fetching calendar from {account_email}: {e}")

    # Score and sort events
    scorer = PriorityScorer(user["id"])
    prioritized_events = await scorer.score_meetings_batch(all_events)

    return {
        "events": prioritized_events,
        "total_count": len(prioritized_events),
        "connected": True
    }


@app.get("/api/articles/prioritized")
async def get_prioritized_articles(
    limit: int = 15,
    current_user: dict = Depends(verify_firebase_token)
):
    """
    Get articles analyzed for user interest, categorized into tiers.
    Returns high_interest, medium_interest, and other_headlines.
    """
    user = get_or_create_user(firebase_uid=current_user["uid"])

    # Get fresh news articles
    articles = await aggregate_news_internal()

    # Store articles in database for this user
    db.store_articles_batch(articles, user_id=user["id"])

    # Score and categorize articles
    scorer = PriorityScorer(user["id"])
    categorized = await scorer.score_articles_batch(articles, limit=limit)

    return {
        "high_interest": categorized["high_interest"],
        "medium_interest": categorized["medium_interest"],
        "other_headlines": categorized["other_headlines"],
        "total_analyzed": len(articles)
    }


async def aggregate_news_internal() -> List[Dict[str, Any]]:
    """Internal helper to aggregate news without auth (for use by prioritized endpoint)"""
    # Check cache
    cache_key = "news_aggregate"
    if cache_key in news_cache:
        cached_data, cached_time = news_cache[cache_key]
        if (datetime.now() - cached_time).total_seconds() < NEWS_CACHE_EXPIRY:
            return cached_data

    # Fetch from all sources
    all_articles = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = []
        for source_name, feed_url in NEWS_SOURCES.items():
            futures.append(executor.submit(fetch_rss_feed, source_name, feed_url, 5))

        for future in futures:
            try:
                articles = future.result(timeout=10)
                all_articles.extend(articles)
            except Exception as e:
                print(f"Error fetching feed: {e}")

    # Deduplicate by URL
    seen_urls = {}
    unique_articles = []
    for article in all_articles:
        url = article.get('url', '')
        if url and url not in seen_urls:
            seen_urls[url] = True
            unique_articles.append(article)
        elif url in seen_urls:
            # Combine sources for duplicate URLs
            for existing in unique_articles:
                if existing.get('url') == url:
                    existing['sources'] = list(set(existing.get('sources', []) + article.get('sources', [])))
                    break

    # Sort by date (newest first)
    unique_articles.sort(
        key=lambda x: x.get('publishedAt', ''),
        reverse=True
    )

    # Cache the results
    news_cache[cache_key] = (unique_articles, datetime.now())

    return unique_articles


# News cache (1 hour expiry)
news_cache = {}
NEWS_CACHE_EXPIRY = 3600

# AI/Tech news sources
NEWS_SOURCES = {
    'hackernews': 'https://hnrss.org/frontpage',
    'medium_ai': 'https://medium.com/feed/tag/artificial-intelligence',
    'medium_ml': 'https://medium.com/feed/tag/machine-learning',
    'towards_data_science': 'https://towardsdatascience.com/feed',
    'made_by_agents': 'https://www.madebyagents.com/rss',
    'search_engine_journal_ai': 'https://www.searchenginejournal.com/category/ai/feed/',
}

def strip_html(text: str) -> str:
    """Remove HTML tags from text using BeautifulSoup"""
    if not text:
        return ''
    try:
        # Use BeautifulSoup to parse and extract text
        soup = BeautifulSoup(text, 'html.parser')
        text = soup.get_text(separator=' ', strip=True)
    except:
        # Fallback to regex if parsing fails
        text = re.sub(r'<[^>]+>', '', text)

    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def fetch_rss_feed(source_name: str, feed_url: str, max_items: int = 5):
    """Fetch and parse an RSS feed"""
    try:
        feed = feedparser.parse(feed_url)
        articles = []

        for entry in feed.entries[:max_items]:
            # Get published date
            pub_date = entry.get('published', entry.get('updated', ''))
            if hasattr(entry, 'published_parsed') and entry.published_parsed:
                pub_date = datetime(*entry.published_parsed[:6]).isoformat()

            # Get image
            image_url = None
            if hasattr(entry, 'media_content') and entry.media_content:
                image_url = entry.media_content[0].get('url')
            elif hasattr(entry, 'media_thumbnail') and entry.media_thumbnail:
                image_url = entry.media_thumbnail[0].get('url')

            # Get and clean description - try multiple fields
            raw_description = ''
            if hasattr(entry, 'content') and entry.content:
                raw_description = entry.content[0].get('value', '')
            if not raw_description:
                raw_description = entry.get('summary', entry.get('description', ''))

            clean_description = strip_html(raw_description)[:300]

            articles.append({
                'title': strip_html(entry.get('title', 'No Title')),
                'description': clean_description,
                'url': entry.get('link', ''),
                'urlToImage': image_url,
                'publishedAt': pub_date,
                'sources': [source_name]  # Changed to array for deduplication
            })

        return articles
    except Exception as e:
        print(f"Error fetching {source_name}: {e}")
        return []

@app.get("/api/news")
async def get_news():
    """
    Aggregate AI/tech news from multiple sources
    Cached for 1 hour
    """
    cache_key = "aggregated_news"
    if cache_key in news_cache:
        cached_data, cached_time = news_cache[cache_key]
        if (datetime.now() - cached_time).total_seconds() < NEWS_CACHE_EXPIRY:
            return cached_data

    try:
        # Fetch all feeds in parallel
        all_articles = []
        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = {
                executor.submit(fetch_rss_feed, name, url): name
                for name, url in NEWS_SOURCES.items()
            }

            for future in futures:
                articles = future.result()
                all_articles.extend(articles)

        # Deduplicate by URL and combine sources
        articles_by_url = {}
        for article in all_articles:
            url = article.get('url', '')
            if not url:
                continue

            if url in articles_by_url:
                # Merge sources
                existing_sources = articles_by_url[url]['sources']
                for source in article['sources']:
                    if source not in existing_sources:
                        existing_sources.append(source)
            else:
                articles_by_url[url] = article

        # Convert back to list and sort by published date (newest first)
        deduped_articles = list(articles_by_url.values())
        deduped_articles.sort(
            key=lambda x: x.get('publishedAt', ''),
            reverse=True
        )

        # Limit to top 30 articles
        deduped_articles = deduped_articles[:30]

        # Store articles in SQLite for Lyla's local knowledge
        stored_count = db.store_articles_batch(deduped_articles)
        if stored_count > 0:
            print(f"Lyla stored {stored_count} new articles in local database")

        response = {"articles": deduped_articles, "count": len(deduped_articles), "newly_stored": stored_count}
        news_cache[cache_key] = (response, datetime.now())
        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch news: {str(e)}")


class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = "default"

class ChatResponse(BaseModel):
    response: str
    session_id: str

class SuggestionsResponse(BaseModel):
    suggestions: List[str]
    summary: str
    timestamp: str


class ChatHistoryResponse(BaseModel):
    messages: List[dict]
    session_id: str

async def call_llm(prompt: str, stream: bool = False):
    """
    Call the configured LLM provider (Ollama or Groq).
    Returns response text or async generator for streaming.
    """
    if LLM_PROVIDER == "groq" and GROQ_API_KEY:
        # Use Groq API (OpenAI-compatible)
        async with httpx.AsyncClient() as client:
            if stream:
                async with client.stream(
                    "POST",
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    json={
                        "model": GROQ_MODEL,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": True
                    },
                    timeout=60
                ) as response:
                    async for line in response.aiter_lines():
                        if line.startswith("data: ") and line != "data: [DONE]":
                            data = json.loads(line[6:])
                            if data.get("choices") and data["choices"][0].get("delta", {}).get("content"):
                                yield data["choices"][0]["delta"]["content"]
            else:
                response = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    json={
                        "model": GROQ_MODEL,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False
                    },
                    timeout=60
                )
                result = response.json()
                yield result["choices"][0]["message"]["content"]
    else:
        # Use Ollama (local)
        ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

        async with httpx.AsyncClient() as client:
            if stream:
                async with client.stream(
                    "POST",
                    f"{ollama_host}/api/generate",
                    json={"model": ollama_model, "prompt": prompt, "stream": True},
                    timeout=60
                ) as response:
                    async for line in response.aiter_lines():
                        if line:
                            data = json.loads(line)
                            if data.get("response"):
                                yield data["response"]
            else:
                response = await client.post(
                    f"{ollama_host}/api/generate",
                    json={"model": ollama_model, "prompt": prompt, "stream": False},
                    timeout=60
                )
                result = response.json()
                yield result.get("response", "")


async def build_chat_context(message: str, firebase_uid: str) -> str:
    """Build context from Graphiti and Zep for a user's chat."""
    context = ""

    # Get per-user Graphiti group
    graphiti_group = get_user_graphiti_group(firebase_uid)

    # Retrieve from Graphiti
    try:
        graphiti = get_graphiti_client()
        search_results = await graphiti.search(
            query=message,
            group_ids=[graphiti_group],
            num_results=5
        )
        if search_results and len(search_results) > 0:
            context = "\n\nRelevant conversation history:\n"
            for result in search_results[:3]:
                if hasattr(result, 'fact') and result.fact:
                    context += f"- {result.fact}\n"
    except Exception as e:
        print(f"Graphiti search failed: {e}")

    # Search per-user Zep memory
    try:
        zep = get_zep_client()
        zep_session = get_user_zep_session(firebase_uid)

        # Search user's graph
        zep_results = zep.graph.search(
            user_id=firebase_uid,
            query=message,
            limit=3
        )
        if zep_results and len(zep_results) > 0:
            context += "\n\nRelevant knowledge from your memory:\n"
            for zep_result in zep_results[:3]:
                if hasattr(zep_result, 'fact') and zep_result.fact:
                    context += f"- {zep_result.fact[:150]}\n"

        # Get context from user's thread
        try:
            thread_context = zep.thread.get_user_context(thread_id=zep_session)
            if thread_context and hasattr(thread_context, 'relevant_summaries'):
                for summary in thread_context.relevant_summaries[:3]:
                    if hasattr(summary, 'content') and summary.content:
                        context += f"- {summary.content[:150]}\n"
        except Exception as mem_e:
            print(f"User thread context failed: {mem_e}")

    except Exception as e:
        print(f"Zep search failed: {e}")

    return context


@app.post("/api/chat", response_model=ChatResponse)
async def chat(chat_message: ChatMessage, current_user: dict = Depends(verify_firebase_token)):
    """
    Chat with Lyla using configured LLM with per-user Graphiti memory
    """
    # Get or create user in our database
    user = get_or_create_user(
        firebase_uid=current_user["uid"],
        email=current_user.get("email"),
        display_name=current_user.get("name")
    )
    user_id = user["id"]
    firebase_uid = current_user["uid"]

    try:
        # Build context from user's memory
        context = await build_chat_context(chat_message.message, firebase_uid)

        # Build the prompt with personality and context
        prompt = f"""{LYLA_PERSONALITY}
{context}
Current conversation:
User: {chat_message.message}
Lyla:"""

        # Call LLM (non-streaming for this endpoint)
        lyla_response = ""
        async for chunk in call_llm(prompt, stream=False):
            lyla_response += chunk
        lyla_response = lyla_response.strip()

        # Store in per-user Graphiti memory
        graphiti_group = get_user_graphiti_group(firebase_uid)
        try:
            graphiti = get_graphiti_client()
            episode_content = f"User: {chat_message.message}\nLyla: {lyla_response}"
            await graphiti.add_episode(
                name=f"Chat {datetime.now().isoformat()}",
                episode_body=episode_content,
                source_description="Lyla chat conversation",
                reference_time=datetime.now(timezone.utc),
                group_id=graphiti_group
            )
        except Exception as graphiti_err:
            print(f"Graphiti storage failed: {graphiti_err}")

        # Store messages in SQLite with user_id
        db.store_chat_message("user", chat_message.message, chat_message.session_id, user_id=user_id)
        db.store_chat_message("lyla", lyla_response, chat_message.session_id, user_id=user_id)

        return ChatResponse(
            response=lyla_response,
            session_id=chat_message.session_id
        )

    except httpx.RequestError as e:
        return ChatResponse(
            response=f"I'm having trouble connecting to my AI backend. Error: {str(e)}",
            session_id=chat_message.session_id
        )
    except Exception as e:
        print(f"Error in chat endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat/stream")
async def chat_stream(chat_message: ChatMessage, current_user: dict = Depends(verify_firebase_token)):
    """
    Streaming chat endpoint for Vercel AI SDK compatibility.
    Returns Server-Sent Events with text chunks.
    """
    user = get_or_create_user(
        firebase_uid=current_user["uid"],
        email=current_user.get("email"),
        display_name=current_user.get("name")
    )
    user_id = user["id"]
    firebase_uid = current_user["uid"]

    async def generate():
        try:
            # Build context from user's memory
            context = await build_chat_context(chat_message.message, firebase_uid)

            prompt = f"""{LYLA_PERSONALITY}
{context}
Current conversation:
User: {chat_message.message}
Lyla:"""

            full_response = ""
            async for chunk in call_llm(prompt, stream=True):
                full_response += chunk
                # Vercel AI SDK format: 0:"text chunk"
                yield f'0:{json.dumps(chunk)}\n'

            # Store after streaming complete
            graphiti_group = get_user_graphiti_group(firebase_uid)
            try:
                graphiti = get_graphiti_client()
                await graphiti.add_episode(
                    name=f"Chat {datetime.now().isoformat()}",
                    episode_body=f"User: {chat_message.message}\nLyla: {full_response}",
                    source_description="Lyla chat conversation",
                    reference_time=datetime.now(timezone.utc),
                    group_id=graphiti_group
                )
            except Exception as e:
                print(f"Graphiti storage failed: {e}")

            db.store_chat_message("user", chat_message.message, chat_message.session_id, user_id=user_id)
            db.store_chat_message("lyla", full_response.strip(), chat_message.session_id, user_id=user_id)

        except Exception as e:
            yield f'0:{json.dumps(f"Error: {str(e)}")}\n'

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/api/chat/history", response_model=ChatHistoryResponse)
async def get_chat_history(
    limit: int = 5,
    session_id: str = "default",
    current_user: dict = Depends(verify_firebase_token)
):
    """Get recent chat messages from SQLite for the authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    messages = db.get_recent_chat_messages(limit=limit, session_id=session_id, user_id=user["id"])
    return ChatHistoryResponse(messages=messages, session_id=session_id)


@app.delete("/api/chat/history")
async def clear_chat_history(
    session_id: str = "default",
    current_user: dict = Depends(verify_firebase_token)
):
    """Clear chat history for the authenticated user's session"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    count = db.clear_chat_history(session_id=session_id, user_id=user["id"])
    return {"status": "ok", "cleared": count}


@app.get("/api/suggestions", response_model=SuggestionsResponse)
async def get_suggestions(current_user: dict = Depends(verify_firebase_token)):
    """
    Lyla's proactive suggestions based on news, emails, and calendar
    Uses configurable LLM provider
    """

    try:
        # Gather context from all sources
        context_parts = []

        # Get news - only top 3
        news_response = await get_news()
        if news_response.get('articles'):
            top_news = news_response['articles'][:3]
            news_titles = [f"- {article['title']}" for article in top_news]
            context_parts.append(f"Top AI News:\n" + "\n".join(news_titles))

        # Get emails - prioritize important, only 2 total
        try:
            emails1 = await get_emails("account1", max_results=3)
            emails2 = await get_emails("account2", max_results=3)
            all_emails = emails1.get('emails', []) + emails2.get('emails', [])

            # Prioritize important emails
            important_emails = [e for e in all_emails if e.get('important')]
            email_subjects = [f"- {email['subject']}"
                            for email in (important_emails[:2] if important_emails else all_emails[:2])]
            if email_subjects:
                context_parts.append(f"Emails:\n" + "\n".join(email_subjects))
        except:
            pass

        # Get calendar - only next 24 hours, max 3 events
        try:
            cal1 = await get_calendar_events("account1", days_ahead=1)
            cal2 = await get_calendar_events("account2", days_ahead=1)
            all_events = cal1.get('events', []) + cal2.get('events', [])

            if all_events:
                event_summaries = [f"- {event['summary']}" for event in all_events[:3]]
                context_parts.append(f"Today's Events:\n" + "\n".join(event_summaries))
        except:
            pass

        # Build prompt for Lyla to analyze
        context = "\n\n".join(context_parts)

        prompt = f"""You are Lyla, a helpful AI assistant. Analyze this data and provide brief insights.

{context}

Provide:
1. SUMMARY: One sentence overview
2. SUGGESTIONS: 3 quick actionable items

Format:
SUMMARY: [one sentence]
SUGGESTIONS:
- [item 1]
- [item 2]
- [item 3]
"""

        # Call LLM provider
        lyla_response = ""
        async for chunk in call_llm(prompt, stream=False):
            lyla_response += chunk
        lyla_response = lyla_response.strip()

        # Parse Lyla's response
        summary = ""
        suggestions = []

        if "SUMMARY:" in lyla_response:
            parts = lyla_response.split("SUGGESTIONS:")
            summary = parts[0].replace("SUMMARY:", "").strip()

            if len(parts) > 1:
                suggestion_text = parts[1].strip()
                # Extract bullet points
                for line in suggestion_text.split("\n"):
                    line = line.strip()
                    if line.startswith("-") or line.startswith("•"):
                        suggestions.append(line.lstrip("-•").strip())
        else:
            # Fallback if format not followed
            summary = lyla_response[:200]
            suggestions = ["Check your important emails", "Review upcoming calendar events", "Stay updated on AI news"]

        return SuggestionsResponse(
            suggestions=suggestions[:5],  # Limit to 5
            summary=summary,
            timestamp=datetime.now().isoformat()
        )

    except Exception as e:
        print(f"Error generating suggestions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# User Preferences Endpoints (for prioritization)
# ============================================================================

class PreferenceInput(BaseModel):
    preference_type: str  # "vip_contact", "topic_interest", "topic_dislike"
    preference_value: str
    confidence: float = 1.0


class PreferenceResponse(BaseModel):
    id: int
    preference_type: str
    preference_value: str
    confidence: float
    source: Optional[str]
    created_at: str


@app.get("/api/preferences")
async def get_preferences(
    preference_type: Optional[str] = None,
    current_user: dict = Depends(verify_firebase_token)
):
    """Get all user preferences, optionally filtered by type"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    preferences = db.get_user_preferences(user["id"], preference_type)
    return {"preferences": preferences}


@app.post("/api/preferences")
async def add_preference(
    request: PreferenceInput,
    current_user: dict = Depends(verify_firebase_token)
):
    """Add a new user preference for prioritization"""
    user = get_or_create_user(firebase_uid=current_user["uid"])

    # Validate preference type
    valid_types = ["vip_contact", "topic_interest", "topic_dislike", "sender_importance"]
    if request.preference_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid preference_type. Must be one of: {valid_types}"
        )

    # Check if already exists
    existing = db.get_preference_by_value(
        user["id"],
        request.preference_type,
        request.preference_value
    )
    if existing:
        # Update confidence instead of creating duplicate
        db.update_preference_confidence(existing["id"], request.confidence)
        return {"status": "updated", "preference_id": existing["id"]}

    # Create new preference
    pref_id = db.store_preference(
        user_id=user["id"],
        preference_type=request.preference_type,
        preference_value=request.preference_value,
        confidence=request.confidence,
        source="explicit"
    )

    return {"status": "created", "preference_id": pref_id}


@app.delete("/api/preferences/{preference_id}")
async def delete_preference(
    preference_id: int,
    current_user: dict = Depends(verify_firebase_token)
):
    """Delete a user preference"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    success = db.delete_preference(preference_id, user["id"])
    if success:
        return {"status": "ok", "message": "Preference deleted"}
    raise HTTPException(status_code=404, detail="Preference not found")


@app.post("/api/preferences/batch")
async def add_preferences_batch(
    preferences: List[PreferenceInput],
    current_user: dict = Depends(verify_firebase_token)
):
    """Add multiple preferences at once"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    created = 0
    updated = 0

    valid_types = ["vip_contact", "topic_interest", "topic_dislike", "sender_importance"]

    for pref in preferences:
        if pref.preference_type not in valid_types:
            continue

        existing = db.get_preference_by_value(
            user["id"],
            pref.preference_type,
            pref.preference_value
        )
        if existing:
            db.update_preference_confidence(existing["id"], pref.confidence)
            updated += 1
        else:
            db.store_preference(
                user_id=user["id"],
                preference_type=pref.preference_type,
                preference_value=pref.preference_value,
                confidence=pref.confidence,
                source="explicit"
            )
            created += 1

    return {"status": "ok", "created": created, "updated": updated}


@app.post("/api/scoring/refresh")
async def refresh_priority_scores(
    item_type: Optional[str] = None,
    current_user: dict = Depends(verify_firebase_token)
):
    """Clear cached priority scores to force re-scoring"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    cleared = db.clear_priority_scores(user["id"], item_type)
    return {"status": "ok", "cleared": cleared}


# ============================================================================
# Local Article Database Endpoints (per-user)
# ============================================================================

@app.get("/api/articles/stored")
async def get_stored_articles(
    limit: int = 20,
    source: Optional[str] = None,
    current_user: dict = Depends(verify_firebase_token)
):
    """Get articles from Lyla's local database for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    articles = db.get_recent_articles(limit=limit, source=source, user_id=user["id"])
    return {"articles": articles, "count": len(articles)}


@app.get("/api/articles/stats")
async def get_article_stats(current_user: dict = Depends(verify_firebase_token)):
    """Get statistics about Lyla's stored articles for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    stats = db.get_article_stats(user_id=user["id"])
    return stats


class ArticleSummaryRequest(BaseModel):
    article_id: int
    summary: str


@app.post("/api/articles/summary")
async def update_article_summary(
    request: ArticleSummaryRequest,
    current_user: dict = Depends(verify_firebase_token)
):
    """Update an article with an AI-generated summary"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    success = db.update_article_summary(request.article_id, request.summary, user_id=user["id"])
    if success:
        return {"status": "ok", "message": "Summary updated"}
    raise HTTPException(status_code=404, detail="Article not found")


@app.get("/api/articles/{article_id}")
async def get_article(article_id: int, current_user: dict = Depends(verify_firebase_token)):
    """Get a specific article by ID"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    article = db.get_article_by_id(article_id, user_id=user["id"])
    if article:
        return article
    raise HTTPException(status_code=404, detail="Article not found")


@app.post("/api/articles/{article_id}/read")
async def mark_article_as_read(article_id: int, current_user: dict = Depends(verify_firebase_token)):
    """Mark an article as read"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    success = db.mark_article_read(article_id, user_id=user["id"])
    if success:
        return {"status": "ok", "article_id": article_id, "read": True}
    raise HTTPException(status_code=404, detail="Article not found")


@app.post("/api/articles/{article_id}/unread")
async def mark_article_as_unread(article_id: int, current_user: dict = Depends(verify_firebase_token)):
    """Mark an article as unread"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    success = db.mark_article_unread(article_id, user_id=user["id"])
    if success:
        return {"status": "ok", "article_id": article_id, "read": False}
    raise HTTPException(status_code=404, detail="Article not found")


@app.post("/api/articles/{article_id}/star")
async def toggle_article_star(article_id: int, current_user: dict = Depends(verify_firebase_token)):
    """Toggle starred status on an article"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    new_status = db.toggle_article_starred(article_id, user_id=user["id"])
    if new_status is not None:
        return {"status": "ok", "article_id": article_id, "starred": new_status}
    raise HTTPException(status_code=404, detail="Article not found")


@app.get("/api/articles/suggestions/unread")
async def get_article_suggestions(
    limit: int = 5,
    source: Optional[str] = None,
    current_user: dict = Depends(verify_firebase_token)
):
    """
    Get unread article suggestions from Lyla.
    Returns articles she thinks you should read.
    """
    user = get_or_create_user(firebase_uid=current_user["uid"])
    unread = db.get_unread_articles(limit=limit, source=source, user_id=user["id"])
    return {
        "suggestions": unread,
        "count": len(unread),
        "message": f"I found {len(unread)} articles you haven't read yet." if unread else "You're all caught up!"
    }


@app.get("/api/articles/starred/list")
async def get_starred_articles(limit: int = 20, current_user: dict = Depends(verify_firebase_token)):
    """Get all starred articles for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    starred = db.get_starred_articles(limit=limit, user_id=user["id"])
    return {"articles": starred, "count": len(starred)}


class ArticleSearchRequest(BaseModel):
    query: str
    include_read: bool = True
    limit: int = 20


@app.post("/api/articles/search")
async def search_articles(
    request: ArticleSearchRequest,
    current_user: dict = Depends(verify_firebase_token)
):
    """Search articles by title, description, or summary for authenticated user"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    results = db.search_articles(
        query=request.query,
        include_read=request.include_read,
        limit=request.limit,
        user_id=user["id"]
    )
    return {"articles": results, "count": len(results), "query": request.query}


# ============================================================================
# Zep Memory Integration Endpoints (per-user)
# ============================================================================

class ZepStoreRequest(BaseModel):
    content: str
    metadata: Optional[dict] = None


@app.post("/api/memory/store")
async def store_to_zep_memory(
    request: ZepStoreRequest,
    current_user: dict = Depends(verify_firebase_token)
):
    """Store information to user's Zep memory thread"""
    user = get_or_create_user(firebase_uid=current_user["uid"])
    firebase_uid = current_user["uid"]
    zep_session = get_user_zep_session(firebase_uid)

    try:
        zep = get_zep_client()

        # Add to user's thread
        from zep_cloud.types import Message
        zep.thread.add_messages(
            thread_id=zep_session,
            messages=[
                Message(role_type="user", content="Store this information"),
                Message(role_type="assistant", content=request.content, metadata=request.metadata)
            ]
        )

        # Also store reference locally with user_id
        db.store_zep_reference(
            session_id=zep_session,
            content_type="article" if request.metadata and request.metadata.get("category") else "general",
            content_summary=request.content[:200],
            zep_fact=request.content,
            user_id=user["id"]
        )

        return {"status": "ok", "message": "Stored in your memory"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to store in Zep: {str(e)}")


class ZepSearchRequest(BaseModel):
    query: str
    limit: int = 5


@app.post("/api/memory/search")
async def search_zep_memory(
    request: ZepSearchRequest,
    current_user: dict = Depends(verify_firebase_token)
):
    """Search user's Zep memory for relevant information"""
    firebase_uid = current_user["uid"]
    zep_session = get_user_zep_session(firebase_uid)

    try:
        zep = get_zep_client()
        results = []

        # Search graph (knowledge graph facts) - uses user's firebase_uid
        try:
            graph_results = zep.graph.search(
                user_id=firebase_uid,
                query=request.query,
                limit=request.limit
            )
            if graph_results:
                for r in graph_results:
                    if hasattr(r, 'fact') and r.fact:
                        results.append({
                            "type": "graph_fact",
                            "content": r.fact,
                            "score": getattr(r, 'score', None)
                        })
        except Exception as e:
            print(f"Graph search failed: {e}")

        # Get thread context for the user's session
        try:
            thread_context = zep.thread.get_user_context(thread_id=zep_session)
            if thread_context:
                if hasattr(thread_context, 'relevant_summaries') and thread_context.relevant_summaries:
                    for summary in thread_context.relevant_summaries[:request.limit]:
                        results.append({
                            "type": "thread_summary",
                            "content": summary.content if hasattr(summary, 'content') else str(summary),
                            "score": None
                        })
        except Exception as e:
            print(f"Thread context failed: {e}")

        return {"results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


@app.get("/api/memory/context")
async def get_memory_context(current_user: dict = Depends(verify_firebase_token)):
    """Get relevant context from user's Zep memory"""
    firebase_uid = current_user["uid"]
    zep_session = get_user_zep_session(firebase_uid)

    try:
        zep = get_zep_client()
        thread = zep.thread.get(thread_id=zep_session)

        messages = []
        if thread and hasattr(thread, 'messages') and thread.messages:
            for msg in thread.messages[-10:]:  # Last 10 messages
                messages.append({
                    "role": msg.role_type if hasattr(msg, 'role_type') else "unknown",
                    "content": msg.content if hasattr(msg, 'content') else str(msg),
                    "metadata": msg.metadata if hasattr(msg, 'metadata') else None
                })

        return {"messages": messages, "thread_id": zep_session}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get context: {str(e)}")


@app.post("/api/memory/sync-articles")
async def sync_zep_articles_to_local(current_user: dict = Depends(verify_firebase_token)):
    """
    Import articles from user's Zep memory into local SQLite for read tracking.
    Lyla can then suggest these and track which ones you've read.
    """
    user = get_or_create_user(firebase_uid=current_user["uid"])
    firebase_uid = current_user["uid"]
    zep_session = get_user_zep_session(firebase_uid)

    try:
        zep = get_zep_client()
        imported_count = 0
        skipped_count = 0

        # Get existing Zep article hashes to avoid re-importing
        existing_hashes = set(db.get_zep_article_ids(user_id=user["id"]))

        # Get messages from user's thread
        thread = zep.thread.get(thread_id=zep_session)

        if thread and hasattr(thread, 'messages') and thread.messages:
            for msg in thread.messages:
                # Only import assistant messages (the article summaries)
                role = msg.role if hasattr(msg, 'role') else ""
                if role != "assistant":
                    continue

                content = msg.content if hasattr(msg, 'content') else ""
                if not content or len(content) < 100:  # Skip short messages
                    continue

                # Get metadata
                metadata = msg.metadata if hasattr(msg, 'metadata') else None

                # Extract title from content - look for common prefixes
                title = "Zep Knowledge"
                first_line = content.split('\n')[0]

                if content.startswith("Article:"):
                    title = first_line.replace("Article:", "").strip()
                elif content.startswith("Research:"):
                    title = first_line.replace("Research:", "").strip()
                elif content.startswith("Summary:"):
                    title = first_line.replace("Summary:", "").strip()
                elif metadata and metadata.get('category'):
                    # Use first line as title, category as prefix
                    category = metadata.get('category', '').title()
                    title = f"[{category}] {first_line[:80]}"
                else:
                    # Use first line as title
                    title = first_line[:100] if first_line else "Zep Knowledge"

                # Check hash to avoid duplicates
                import hashlib
                content_hash = hashlib.md5(content.encode()).hexdigest()[:12]

                if content_hash in existing_hashes:
                    skipped_count += 1
                    continue

                # Store in local DB with user_id
                article_id = db.store_zep_article(
                    title=title,
                    content=content,
                    metadata=metadata,
                    user_id=user["id"]
                )

                if article_id:
                    imported_count += 1
                    existing_hashes.add(content_hash)

        return {
            "status": "ok",
            "imported": imported_count,
            "skipped": skipped_count,
            "message": f"Imported {imported_count} new articles from Zep memory"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
