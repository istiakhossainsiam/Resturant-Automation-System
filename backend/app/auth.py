"""Simple admin auth: username and password from env, bearer token sessions.

This is a demo-grade login for a small restaurant dashboard, not a full
identity system. Change ADMIN_PASSWORD in .env before going live.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dotenv import load_dotenv

load_dotenv()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

_bearer = HTTPBearer(auto_error=False)
_sessions: dict[str, datetime] = {}


def create_token(username: str) -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = datetime.now(timezone.utc) + timedelta(hours=12)
    return token


def verify_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin login required",
        )
    expiry = _sessions.get(credentials.credentials)
    if expiry is None or expiry < datetime.now(timezone.utc):
        _sessions.pop(credentials.credentials, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin login expired or invalid",
        )
    return ADMIN_USERNAME
