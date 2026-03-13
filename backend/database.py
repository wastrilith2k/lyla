"""
Lyla SQLite Database Module
Stores users, articles, memories, and other persistent data
Multi-user support with Firebase authentication
"""
import sqlite3
import os
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from contextlib import contextmanager

DATABASE_PATH = os.path.join(os.path.dirname(__file__), "data", "lyla.db")


def ensure_data_dir():
    """Ensure the data directory exists"""
    data_dir = os.path.dirname(DATABASE_PATH)
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)


def column_exists(cursor, table: str, column: str) -> bool:
    """Check if a column exists in a table"""
    cursor.execute(f"PRAGMA table_info({table})")
    columns = [row[1] for row in cursor.fetchall()]
    return column in columns


def migrate_database():
    """Run database migrations for multi-user support"""
    ensure_data_dir()
    if not os.path.exists(DATABASE_PATH):
        return  # No migration needed for fresh database

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Add user_id column to articles if it doesn't exist
        if not column_exists(cursor, 'articles', 'user_id'):
            print("Migrating articles table: adding user_id column...")
            cursor.execute("ALTER TABLE articles ADD COLUMN user_id INTEGER")
            conn.commit()

        # Add user_id column to zep_references if it doesn't exist
        if not column_exists(cursor, 'zep_references', 'user_id'):
            print("Migrating zep_references table: adding user_id column...")
            cursor.execute("ALTER TABLE zep_references ADD COLUMN user_id INTEGER")
            conn.commit()

        # Add user_id column to learned_preferences if it doesn't exist
        if not column_exists(cursor, 'learned_preferences', 'user_id'):
            print("Migrating learned_preferences table: adding user_id column...")
            cursor.execute("ALTER TABLE learned_preferences ADD COLUMN user_id INTEGER")
            conn.commit()

        # Add user_id column to chat_messages if it exists and doesn't have user_id
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='chat_messages'")
            if cursor.fetchone() and not column_exists(cursor, 'chat_messages', 'user_id'):
                print("Migrating chat_messages table: adding user_id column...")
                cursor.execute("ALTER TABLE chat_messages ADD COLUMN user_id INTEGER")
                conn.commit()
        except Exception as e:
            print(f"Note: chat_messages migration skipped: {e}")

        print("Database migration complete.")


@contextmanager
def get_db_connection():
    """Context manager for database connections"""
    ensure_data_dir()
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_database():
    """Initialize the database with required tables"""
    ensure_data_dir()
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Users table - Firebase authenticated users
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                firebase_uid TEXT UNIQUE NOT NULL,
                email TEXT,
                display_name TEXT,
                photo_url TEXT,
                settings TEXT DEFAULT '{}',
                gmail_tokens TEXT,
                calendar_tokens TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_login TEXT
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_firebase ON users(firebase_uid)")

        # Articles table - stores news articles Lyla finds
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                source TEXT,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                image_url TEXT,
                content_hash TEXT,
                relevance_score REAL DEFAULT 0.0,
                read_status INTEGER DEFAULT 0,
                starred INTEGER DEFAULT 0,
                tags TEXT,
                ai_summary TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                UNIQUE(user_id, url)
            )
        """)

        # Article sources tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS article_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id INTEGER NOT NULL,
                source_name TEXT NOT NULL,
                FOREIGN KEY (article_id) REFERENCES articles(id),
                UNIQUE(article_id, source_name)
            )
        """)

        # Zep memory references - links to global Zep session data
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS zep_references (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                session_id TEXT NOT NULL,
                content_type TEXT NOT NULL,
                content_summary TEXT,
                zep_fact TEXT,
                local_article_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (local_article_id) REFERENCES articles(id)
            )
        """)

        # User preferences learned over time
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS learned_preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                preference_type TEXT NOT NULL,
                preference_value TEXT NOT NULL,
                confidence REAL DEFAULT 0.5,
                source TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # OAuth connections - supports multiple accounts per user per service
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS oauth_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                service_type TEXT NOT NULL,
                account_email TEXT NOT NULL,
                account_name TEXT,
                encrypted_tokens TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                UNIQUE(user_id, service_type, account_email)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_oauth_user ON oauth_connections(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_oauth_service ON oauth_connections(user_id, service_type)")

        # Create indexes for common queries
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_url ON articles(url)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_user ON articles(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_zep_session ON zep_references(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_zep_user ON zep_references(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_preferences_user ON learned_preferences(user_id)")

        # Priority scores cache - stores LLM-generated priority scores for emails, meetings, articles
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS priority_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                priority_score REAL NOT NULL,
                urgency_score REAL DEFAULT 0.0,
                relevance_score REAL DEFAULT 0.0,
                sender_score REAL DEFAULT 0.0,
                reasoning TEXT,
                scored_at TEXT DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id),
                UNIQUE(user_id, item_type, item_id)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_priority_user ON priority_scores(user_id, item_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_priority_expires ON priority_scores(expires_at)")

        conn.commit()
        print(f"Database initialized at {DATABASE_PATH}")


# ============================================================================
# User Management
# ============================================================================

def get_user_by_firebase_uid(firebase_uid: str) -> Optional[Dict[str, Any]]:
    """Get a user by their Firebase UID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE firebase_uid = ?", (firebase_uid,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    """Get a user by their database ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def create_user(firebase_uid: str, email: Optional[str] = None,
                display_name: Optional[str] = None,
                photo_url: Optional[str] = None) -> int:
    """Create a new user and return their ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO users (firebase_uid, email, display_name, photo_url, last_login)
            VALUES (?, ?, ?, ?, ?)
        """, (firebase_uid, email, display_name, photo_url, datetime.now().isoformat()))
        conn.commit()
        return cursor.lastrowid


def update_user_last_login(user_id: int) -> bool:
    """Update user's last login timestamp"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users SET last_login = ? WHERE id = ?
        """, (datetime.now().isoformat(), user_id))
        conn.commit()
        return cursor.rowcount > 0


def update_user_profile(user_id: int, display_name: Optional[str] = None,
                        photo_url: Optional[str] = None) -> bool:
    """Update user profile information"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        updates = []
        params = []

        if display_name is not None:
            updates.append("display_name = ?")
            params.append(display_name)
        if photo_url is not None:
            updates.append("photo_url = ?")
            params.append(photo_url)

        if not updates:
            return False

        params.append(user_id)
        cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
        conn.commit()
        return cursor.rowcount > 0


def update_user_settings(user_id: int, settings: Dict[str, Any]) -> bool:
    """Update user settings (JSON)"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users SET settings = ? WHERE id = ?
        """, (json.dumps(settings), user_id))
        conn.commit()
        return cursor.rowcount > 0


def get_user_settings(user_id: int) -> Dict[str, Any]:
    """Get user settings"""
    user = get_user_by_id(user_id)
    if user and user.get('settings'):
        try:
            return json.loads(user['settings'])
        except json.JSONDecodeError:
            return {}
    return {}


def update_user_oauth_tokens(user_id: int, token_type: str, tokens: str) -> bool:
    """Update user's OAuth tokens (gmail_tokens or calendar_tokens)"""
    if token_type not in ('gmail_tokens', 'calendar_tokens'):
        return False

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE users SET {token_type} = ? WHERE id = ?", (tokens, user_id))
        conn.commit()
        return cursor.rowcount > 0


def get_user_oauth_tokens(user_id: int, token_type: str) -> Optional[str]:
    """Get user's OAuth tokens"""
    if token_type not in ('gmail_tokens', 'calendar_tokens'):
        return None

    user = get_user_by_id(user_id)
    return user.get(token_type) if user else None


# ============================================================================
# Multi-Account OAuth Connections
# ============================================================================

def add_oauth_connection(user_id: int, service_type: str, account_email: str,
                         encrypted_tokens: str, account_name: str = None) -> Optional[int]:
    """Add a new OAuth connection for a user. Returns connection ID or None if already exists."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO oauth_connections (user_id, service_type, account_email, account_name, encrypted_tokens)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, service_type, account_email, account_name, encrypted_tokens))
            conn.commit()
            return cursor.lastrowid
        except Exception as e:
            # If already exists, update the tokens instead
            cursor.execute("""
                UPDATE oauth_connections
                SET encrypted_tokens = ?, account_name = COALESCE(?, account_name)
                WHERE user_id = ? AND service_type = ? AND account_email = ?
            """, (encrypted_tokens, account_name, user_id, service_type, account_email))
            conn.commit()
            return None


def get_oauth_connections(user_id: int, service_type: str = None) -> List[Dict[str, Any]]:
    """Get all OAuth connections for a user, optionally filtered by service type."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if service_type:
            cursor.execute("""
                SELECT id, user_id, service_type, account_email, account_name, encrypted_tokens, created_at
                FROM oauth_connections
                WHERE user_id = ? AND service_type = ?
                ORDER BY created_at
            """, (user_id, service_type))
        else:
            cursor.execute("""
                SELECT id, user_id, service_type, account_email, account_name, encrypted_tokens, created_at
                FROM oauth_connections
                WHERE user_id = ?
                ORDER BY service_type, created_at
            """, (user_id,))

        columns = ['id', 'user_id', 'service_type', 'account_email', 'account_name', 'encrypted_tokens', 'created_at']
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def get_oauth_connection_by_id(connection_id: int) -> Optional[Dict[str, Any]]:
    """Get a specific OAuth connection by ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, service_type, account_email, account_name, encrypted_tokens, created_at
            FROM oauth_connections
            WHERE id = ?
        """, (connection_id,))
        row = cursor.fetchone()
        if row:
            columns = ['id', 'user_id', 'service_type', 'account_email', 'account_name', 'encrypted_tokens', 'created_at']
            return dict(zip(columns, row))
        return None


def delete_oauth_connection(connection_id: int, user_id: int) -> bool:
    """Delete an OAuth connection. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM oauth_connections
            WHERE id = ? AND user_id = ?
        """, (connection_id, user_id))
        conn.commit()
        return cursor.rowcount > 0


def update_oauth_connection_tokens(connection_id: int, encrypted_tokens: str) -> bool:
    """Update tokens for an existing connection."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE oauth_connections SET encrypted_tokens = ? WHERE id = ?
        """, (encrypted_tokens, connection_id))
        conn.commit()
        return cursor.rowcount > 0


# ============================================================================
# Article Management (User-Scoped)
# ============================================================================

def store_article(article: Dict[str, Any], user_id: Optional[int] = None) -> Optional[int]:
    """
    Store an article in the database for a specific user
    Returns the article ID if stored, None if already exists
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT OR IGNORE INTO articles
                (user_id, url, title, description, source, published_at, fetched_at, image_url, tags)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id,
                article.get('url', ''),
                article.get('title', 'No Title'),
                article.get('description', ''),
                ','.join(article.get('sources', [])) if isinstance(article.get('sources'), list) else article.get('source', ''),
                article.get('publishedAt', ''),
                datetime.now().isoformat(),
                article.get('urlToImage', ''),
                ','.join(article.get('tags', [])) if article.get('tags') else None
            ))

            if cursor.rowcount > 0:
                article_id = cursor.lastrowid

                # Store individual sources
                sources = article.get('sources', [])
                if isinstance(sources, list):
                    for source in sources:
                        cursor.execute("""
                            INSERT OR IGNORE INTO article_sources (article_id, source_name)
                            VALUES (?, ?)
                        """, (article_id, source))

                conn.commit()
                return article_id

            return None

        except sqlite3.Error as e:
            print(f"Error storing article: {e}")
            return None


def store_articles_batch(articles: List[Dict[str, Any]], user_id: Optional[int] = None) -> int:
    """
    Store multiple articles in a batch for a specific user
    Returns count of newly stored articles
    """
    stored_count = 0
    for article in articles:
        if store_article(article, user_id):
            stored_count += 1
    return stored_count


def get_recent_articles(limit: int = 20, source: Optional[str] = None,
                        user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get recent articles from the database for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        if user_id is not None:
            if source:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id = ? AND source LIKE ?
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (user_id, f"%{source}%", limit))
            else:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id = ?
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (user_id, limit))
        else:
            # Fallback for articles without user_id (legacy or shared)
            if source:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id IS NULL AND source LIKE ?
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (f"%{source}%", limit))
            else:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id IS NULL
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (limit,))

        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_article_by_url(url: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Get an article by its URL for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("SELECT * FROM articles WHERE url = ? AND user_id = ?", (url, user_id))
        else:
            cursor.execute("SELECT * FROM articles WHERE url = ? AND user_id IS NULL", (url,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_article_summary(article_id: int, ai_summary: str) -> bool:
    """Update an article with an AI-generated summary"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE articles SET ai_summary = ? WHERE id = ?
        """, (ai_summary, article_id))
        conn.commit()
        return cursor.rowcount > 0


def store_zep_reference(session_id: str, content_type: str,
                        content_summary: str, zep_fact: str,
                        local_article_id: Optional[int] = None,
                        user_id: Optional[int] = None) -> int:
    """Store a reference to Zep memory data for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO zep_references
            (user_id, session_id, content_type, content_summary, zep_fact, local_article_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, session_id, content_type, content_summary, zep_fact, local_article_id))
        conn.commit()
        return cursor.lastrowid


def get_article_stats(user_id: Optional[int] = None) -> Dict[str, Any]:
    """Get statistics about stored articles for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        user_filter = "WHERE user_id = ?" if user_id else "WHERE user_id IS NULL"
        params = (user_id,) if user_id else ()

        cursor.execute(f"SELECT COUNT(*) FROM articles {user_filter}", params)
        total = cursor.fetchone()[0]

        cursor.execute(f"SELECT COUNT(*) FROM articles {user_filter} AND read_status = 0", params)
        unread = cursor.fetchone()[0]

        cursor.execute(f"SELECT COUNT(*) FROM articles {user_filter} AND read_status = 1", params)
        read = cursor.fetchone()[0]

        cursor.execute(f"SELECT COUNT(*) FROM articles {user_filter} AND starred = 1", params)
        starred = cursor.fetchone()[0]

        cursor.execute(f"SELECT COUNT(DISTINCT source) FROM articles {user_filter}", params)
        sources = cursor.fetchone()[0]

        cursor.execute(f"""
            SELECT source, COUNT(*) as cnt FROM articles
            {user_filter}
            GROUP BY source ORDER BY cnt DESC LIMIT 5
        """, params)
        top_sources = cursor.fetchall()

        cursor.execute(f"SELECT MIN(fetched_at), MAX(fetched_at) FROM articles {user_filter}", params)
        date_range = cursor.fetchone()

        return {
            "total_articles": total,
            "unread_articles": unread,
            "read_articles": read,
            "starred_articles": starred,
            "unique_sources": sources,
            "top_sources": [{"source": row[0], "count": row[1]} for row in top_sources],
            "oldest_fetch": date_range[0],
            "newest_fetch": date_range[1]
        }


# ============================================================================
# Read Status Management (User-Scoped)
# ============================================================================

def get_article_by_id(article_id: int) -> Optional[Dict[str, Any]]:
    """Get an article by its ID"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def mark_article_read(article_id: int) -> bool:
    """Mark an article as read"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE articles SET read_status = 1 WHERE id = ?
        """, (article_id,))
        conn.commit()
        return cursor.rowcount > 0


def mark_article_unread(article_id: int) -> bool:
    """Mark an article as unread"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE articles SET read_status = 0 WHERE id = ?
        """, (article_id,))
        conn.commit()
        return cursor.rowcount > 0


def mark_article_read_by_url(url: str, user_id: Optional[int] = None) -> bool:
    """Mark an article as read by its URL"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("""
                UPDATE articles SET read_status = 1 WHERE url = ? AND user_id = ?
            """, (url, user_id))
        else:
            cursor.execute("""
                UPDATE articles SET read_status = 1 WHERE url = ? AND user_id IS NULL
            """, (url,))
        conn.commit()
        return cursor.rowcount > 0


def toggle_article_starred(article_id: int) -> Optional[bool]:
    """Toggle starred status, returns new status"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT starred FROM articles WHERE id = ?", (article_id,))
        row = cursor.fetchone()
        if not row:
            return None
        new_status = 0 if row[0] == 1 else 1
        cursor.execute("UPDATE articles SET starred = ? WHERE id = ?", (new_status, article_id))
        conn.commit()
        return new_status == 1


def get_unread_articles(limit: int = 10, source: Optional[str] = None,
                        user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get unread articles for suggestions for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        if user_id is not None:
            if source:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id = ? AND read_status = 0 AND source LIKE ?
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (user_id, f"%{source}%", limit))
            else:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id = ? AND read_status = 0
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (user_id, limit))
        else:
            if source:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id IS NULL AND read_status = 0 AND source LIKE ?
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (f"%{source}%", limit))
            else:
                cursor.execute("""
                    SELECT * FROM articles
                    WHERE user_id IS NULL AND read_status = 0
                    ORDER BY published_at DESC, fetched_at DESC
                    LIMIT ?
                """, (limit,))

        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_starred_articles(limit: int = 20, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get starred articles for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("""
                SELECT * FROM articles
                WHERE user_id = ? AND starred = 1
                ORDER BY published_at DESC
                LIMIT ?
            """, (user_id, limit))
        else:
            cursor.execute("""
                SELECT * FROM articles
                WHERE user_id IS NULL AND starred = 1
                ORDER BY published_at DESC
                LIMIT ?
            """, (limit,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


# ============================================================================
# Zep Article Import (User-Scoped)
# ============================================================================

def store_zep_article(title: str, content: str, metadata: Optional[Dict] = None,
                      source: str = "zep_global", user_id: Optional[int] = None) -> Optional[int]:
    """
    Store an article from Zep memory into local DB for read tracking.
    Uses a synthetic URL based on title hash to prevent duplicates.
    """
    import hashlib

    # Create a synthetic URL for Zep articles
    content_hash = hashlib.md5(content.encode()).hexdigest()[:12]
    synthetic_url = f"zep://global/{content_hash}"

    # Check if already exists for this user
    existing = get_article_by_url(synthetic_url, user_id)
    if existing:
        return existing['id']

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Extract metadata fields
        tags = None
        category = None
        if metadata:
            tags = ','.join(metadata.get('tags', []))
            category = metadata.get('category', '')

        try:
            cursor.execute("""
                INSERT INTO articles
                (user_id, url, title, description, source, published_at, fetched_at, tags, ai_summary, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id,
                synthetic_url,
                title,
                content[:300] if content else '',  # Short description
                f"zep_{category}" if category else source,
                metadata.get('stored_at', '') if metadata else '',
                datetime.now().isoformat(),
                tags,
                content,  # Full content as AI summary since it's already summarized
                content_hash
            ))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.Error as e:
            print(f"Error storing Zep article: {e}")
            return None


def get_zep_article_ids(user_id: Optional[int] = None) -> List[str]:
    """Get all content hashes of Zep articles we've already imported for a user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("""
                SELECT content_hash FROM articles
                WHERE user_id = ? AND url LIKE 'zep://%' AND content_hash IS NOT NULL
            """, (user_id,))
        else:
            cursor.execute("""
                SELECT content_hash FROM articles
                WHERE user_id IS NULL AND url LIKE 'zep://%' AND content_hash IS NOT NULL
            """)
        rows = cursor.fetchall()
        return [row[0] for row in rows]


def search_articles(query: str, include_read: bool = True, limit: int = 20,
                    user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Search articles by title or description for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        user_filter = "user_id = ?" if user_id is not None else "user_id IS NULL"
        params_base = (user_id,) if user_id is not None else ()

        if include_read:
            cursor.execute(f"""
                SELECT * FROM articles
                WHERE {user_filter} AND (title LIKE ? OR description LIKE ? OR ai_summary LIKE ?)
                ORDER BY published_at DESC
                LIMIT ?
            """, params_base + (f"%{query}%", f"%{query}%", f"%{query}%", limit))
        else:
            cursor.execute(f"""
                SELECT * FROM articles
                WHERE {user_filter} AND (title LIKE ? OR description LIKE ? OR ai_summary LIKE ?)
                AND read_status = 0
                ORDER BY published_at DESC
                LIMIT ?
            """, params_base + (f"%{query}%", f"%{query}%", f"%{query}%", limit))

        rows = cursor.fetchall()
        return [dict(row) for row in rows]


# ============================================================================
# Chat Message Persistence (User-Scoped)
# ============================================================================

def init_chat_table():
    """Initialize chat messages table with user support"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                session_id TEXT DEFAULT 'default',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_session ON chat_messages(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_user ON chat_messages(user_id)")
        conn.commit()


def store_chat_message(role: str, message: str, session_id: str = "default",
                       user_id: Optional[int] = None) -> int:
    """Store a chat message for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO chat_messages (user_id, role, message, session_id)
            VALUES (?, ?, ?, ?)
        """, (user_id, role, message, session_id))
        conn.commit()
        return cursor.lastrowid


def get_recent_chat_messages(limit: int = 5, session_id: str = "default",
                             user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Get recent chat messages for a specific user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("""
                SELECT role, message, created_at FROM chat_messages
                WHERE user_id = ? AND session_id = ?
                ORDER BY id DESC
                LIMIT ?
            """, (user_id, session_id, limit))
        else:
            cursor.execute("""
                SELECT role, message, created_at FROM chat_messages
                WHERE user_id IS NULL AND session_id = ?
                ORDER BY id DESC
                LIMIT ?
            """, (session_id, limit))
        rows = cursor.fetchall()
        # Reverse to get chronological order
        return [{"role": row[0], "message": row[1], "created_at": row[2]} for row in reversed(rows)]


def clear_chat_history(session_id: str = "default", user_id: Optional[int] = None) -> int:
    """Clear chat history for a session and user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if user_id is not None:
            cursor.execute("DELETE FROM chat_messages WHERE user_id = ? AND session_id = ?",
                          (user_id, session_id))
        else:
            cursor.execute("DELETE FROM chat_messages WHERE user_id IS NULL AND session_id = ?",
                          (session_id,))
        conn.commit()
        return cursor.rowcount


# ============================================================================
# Learned Preferences (User-Scoped)
# ============================================================================

def store_preference(user_id: int, preference_type: str, preference_value: str,
                     confidence: float = 0.5, source: Optional[str] = None) -> int:
    """Store a learned preference for a user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO learned_preferences (user_id, preference_type, preference_value, confidence, source)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, preference_type, preference_value, confidence, source))
        conn.commit()
        return cursor.lastrowid


def get_user_preferences(user_id: int, preference_type: Optional[str] = None) -> List[Dict[str, Any]]:
    """Get learned preferences for a user"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if preference_type:
            cursor.execute("""
                SELECT * FROM learned_preferences
                WHERE user_id = ? AND preference_type = ?
                ORDER BY confidence DESC
            """, (user_id, preference_type))
        else:
            cursor.execute("""
                SELECT * FROM learned_preferences
                WHERE user_id = ?
                ORDER BY preference_type, confidence DESC
            """, (user_id,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def update_preference_confidence(preference_id: int, confidence: float) -> bool:
    """Update confidence score for a preference"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE learned_preferences
            SET confidence = ?, updated_at = ?
            WHERE id = ?
        """, (confidence, datetime.now().isoformat(), preference_id))
        conn.commit()
        return cursor.rowcount > 0


def delete_preference(preference_id: int, user_id: int) -> bool:
    """Delete a user preference"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM learned_preferences
            WHERE id = ? AND user_id = ?
        """, (preference_id, user_id))
        conn.commit()
        return cursor.rowcount > 0


def get_preference_by_value(user_id: int, preference_type: str, preference_value: str) -> Optional[Dict[str, Any]]:
    """Check if a preference already exists"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM learned_preferences
            WHERE user_id = ? AND preference_type = ? AND preference_value = ?
        """, (user_id, preference_type, preference_value))
        row = cursor.fetchone()
        return dict(row) if row else None


# ============================================================================
# Priority Score Management
# ============================================================================

def store_priority_score(user_id: int, item_type: str, item_id: str,
                         priority_score: float, urgency_score: float = 0.0,
                         relevance_score: float = 0.0, sender_score: float = 0.0,
                         reasoning: str = None, ttl_hours: int = 1) -> int:
    """Store or update a priority score with TTL-based expiration"""
    expires_at = (datetime.now().replace(microsecond=0) +
                  __import__('datetime').timedelta(hours=ttl_hours)).isoformat()

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO priority_scores
            (user_id, item_type, item_id, priority_score, urgency_score,
             relevance_score, sender_score, reasoning, scored_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, item_type, item_id) DO UPDATE SET
                priority_score = excluded.priority_score,
                urgency_score = excluded.urgency_score,
                relevance_score = excluded.relevance_score,
                sender_score = excluded.sender_score,
                reasoning = excluded.reasoning,
                scored_at = excluded.scored_at,
                expires_at = excluded.expires_at
        """, (user_id, item_type, item_id, priority_score, urgency_score,
              relevance_score, sender_score, reasoning,
              datetime.now().isoformat(), expires_at))
        conn.commit()
        return cursor.lastrowid


def get_priority_score(user_id: int, item_type: str, item_id: str) -> Optional[Dict[str, Any]]:
    """Get a cached priority score if not expired"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM priority_scores
            WHERE user_id = ? AND item_type = ? AND item_id = ?
            AND (expires_at IS NULL OR expires_at > ?)
        """, (user_id, item_type, item_id, datetime.now().isoformat()))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_priority_scores_batch(user_id: int, item_type: str, item_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Get cached priority scores for multiple items"""
    if not item_ids:
        return {}

    with get_db_connection() as conn:
        cursor = conn.cursor()
        placeholders = ','.join('?' * len(item_ids))
        cursor.execute(f"""
            SELECT * FROM priority_scores
            WHERE user_id = ? AND item_type = ? AND item_id IN ({placeholders})
            AND (expires_at IS NULL OR expires_at > ?)
        """, [user_id, item_type] + item_ids + [datetime.now().isoformat()])
        rows = cursor.fetchall()
        return {row['item_id']: dict(row) for row in rows}


def clear_expired_priority_scores() -> int:
    """Clear expired priority scores from cache"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM priority_scores
            WHERE expires_at IS NOT NULL AND expires_at < ?
        """, (datetime.now().isoformat(),))
        conn.commit()
        return cursor.rowcount


def clear_priority_scores(user_id: int, item_type: str = None) -> int:
    """Clear priority scores for a user, optionally by type"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if item_type:
            cursor.execute("""
                DELETE FROM priority_scores
                WHERE user_id = ? AND item_type = ?
            """, (user_id, item_type))
        else:
            cursor.execute("""
                DELETE FROM priority_scores
                WHERE user_id = ?
            """, (user_id,))
        conn.commit()
        return cursor.rowcount


def update_article_relevance_and_summary(article_id: int, relevance_score: float,
                                          ai_summary: str) -> bool:
    """Update an article with relevance score and AI summary"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE articles
            SET relevance_score = ?, ai_summary = ?
            WHERE id = ?
        """, (relevance_score, ai_summary, article_id))
        conn.commit()
        return cursor.rowcount > 0


# Initialize database on module import
# Run migrations first for existing databases
migrate_database()
init_database()
init_chat_table()
