"""
Firebase Authentication module for Lyla
Provides JWT validation and user management
"""
import os
from typing import Optional
from functools import lru_cache

import firebase_admin
from firebase_admin import auth, credentials
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

import database as db

# Security scheme for Swagger UI
security = HTTPBearer(auto_error=False)

# Initialize Firebase Admin SDK
_firebase_app = None


def init_firebase():
    """Initialize Firebase Admin SDK with service account credentials"""
    global _firebase_app

    if _firebase_app is not None:
        return _firebase_app

    # Check for service account file
    service_account_path = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_PATH",
        "../credentials/firebase-service-account.json"
    )

    if os.path.exists(service_account_path):
        cred = credentials.Certificate(service_account_path)
        _firebase_app = firebase_admin.initialize_app(cred)
    else:
        # Try default credentials (for Cloud Run, etc.)
        try:
            _firebase_app = firebase_admin.initialize_app()
        except ValueError:
            # App already initialized
            _firebase_app = firebase_admin.get_app()

    return _firebase_app


def verify_firebase_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> dict:
    """
    FastAPI dependency that validates Firebase JWT and returns user info.

    Usage:
        @app.get("/api/protected")
        async def protected_endpoint(current_user: dict = Depends(verify_firebase_token)):
            user_id = current_user["uid"]
            ...

    Returns:
        dict with keys: uid, email, email_verified, name, picture

    Raises:
        HTTPException 401 if token is invalid or missing
    """
    # Ensure Firebase is initialized
    init_firebase()

    # Check for token in Authorization header
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    try:
        # Verify the token with Firebase
        decoded_token = auth.verify_id_token(token)

        return {
            "uid": decoded_token["uid"],
            "email": decoded_token.get("email"),
            "email_verified": decoded_token.get("email_verified", False),
            "name": decoded_token.get("name"),
            "picture": decoded_token.get("picture"),
        }

    except auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.RevokedIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.InvalidIdTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_or_create_user(firebase_uid: str, email: Optional[str] = None,
                       display_name: Optional[str] = None,
                       photo_url: Optional[str] = None) -> dict:
    """
    Get existing user or create new one based on Firebase UID.

    Args:
        firebase_uid: The Firebase user ID
        email: User's email address
        display_name: User's display name
        photo_url: User's profile photo URL

    Returns:
        User dict with id, firebase_uid, email, display_name, etc.
    """
    # Try to get existing user
    user = db.get_user_by_firebase_uid(firebase_uid)

    if user:
        # Update last login
        db.update_user_last_login(user["id"])
        return user

    # Create new user
    user_id = db.create_user(
        firebase_uid=firebase_uid,
        email=email,
        display_name=display_name,
        photo_url=photo_url
    )

    return db.get_user_by_id(user_id)


def optional_firebase_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[dict]:
    """
    Optional auth dependency - returns None if no token provided.
    Useful for endpoints that work with or without auth.
    """
    if credentials is None:
        return None

    try:
        return verify_firebase_token(request, credentials)
    except HTTPException:
        return None


def get_user_zep_session(firebase_uid: str) -> str:
    """Generate user-specific Zep session ID"""
    return f"user_{firebase_uid}_global"


def get_user_graphiti_group(firebase_uid: str) -> str:
    """Generate user-specific Graphiti group ID"""
    return f"user_{firebase_uid}"
