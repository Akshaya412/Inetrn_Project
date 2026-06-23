from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings, is_google_oauth_configured, get_google_oauth_credentials
from app.core.database import get_db
from app.core.oauth_state import store_oauth_state, pop_oauth_state
from app.core.security import (
    create_access_token,
    create_refresh_token,
    encrypt_google_tokens,
    get_current_user_id,
)
from app.models.user import User
from datetime import datetime, timedelta, timezone
from pydantic import BaseModel
from typing import Optional
import os
import logging
import warnings

logger = logging.getLogger(__name__)

# Google normalises "profile"/"email" → "userinfo.profile"/"userinfo.email" in the
# returned token scope.  Without this flag requests-oauthlib raises a Warning as an
# exception and the callback always returns 400.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

router = APIRouter()


def build_google_flow() -> Flow:
    client_id, client_secret = get_google_oauth_credentials()
    client_config = {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
        }
    }
    flow = Flow.from_client_config(
        client_config,
        scopes=settings.GOOGLE_SCOPES,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
    )
    return flow


def _credentials_from_flow(flow: Flow) -> Credentials:
    """
    Build Credentials from the OAuth session.

    google_auth_oauthlib's flow.credentials raises KeyError('expires_at') with
    current requests-oauthlib versions — build credentials manually instead.
    """
    token = flow.oauth2session.token
    if not token or "access_token" not in token:
        raise ValueError("No access token in OAuth session")

    client_id, client_secret = get_google_oauth_credentials()
    scope_raw = token.get("scope") or ""
    scopes = scope_raw.split() if isinstance(scope_raw, str) else list(scope_raw)

    expiry = None
    if token.get("expires_at"):
        expiry = datetime.fromtimestamp(token["expires_at"], timezone.utc).replace(tzinfo=None)
    elif token.get("expires_in"):
        expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
            seconds=int(token["expires_in"])
        )

    return Credentials(
        token=token["access_token"],
        refresh_token=token.get("refresh_token"),
        id_token=token.get("id_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=scopes,
        expiry=expiry,
    )


def _user_info_from_credentials(creds: Credentials) -> dict:
    """Extract user profile from the OIDC id_token (no extra API call)."""
    client_id, _ = get_google_oauth_credentials()
    if creds.id_token:
        idinfo = google_id_token.verify_oauth2_token(
            creds.id_token, google_requests.Request(), client_id
        )
        return {
            "email": idinfo["email"],
            "name": idinfo.get("name", ""),
            "picture": idinfo.get("picture", ""),
            "id": idinfo["sub"],
        }

    # Fallback: userinfo endpoint
    from googleapiclient.discovery import build
    service = build("oauth2", "v2", credentials=creds)
    return service.userinfo().get().execute()


@router.get("/google/login")
async def google_login():
    """Redirect user to Google OAuth consent screen."""
    if not is_google_oauth_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Google OAuth not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
                "in ai-executive-assistant/.env (see .env.example)."
            ),
        )
    flow = build_google_flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    # Store state for CSRF validation. Web apps with client_secret don't need PKCE.
    # getattr is used defensively in case the Flow object does have a code_verifier.
    code_verifier = getattr(flow, "code_verifier", None) or None
    await store_oauth_state(state, code_verifier)
    return {"auth_url": auth_url, "state": state}


@router.get("/google/callback")
async def google_callback(code: str, state: str, db: AsyncSession = Depends(get_db)):
    """Handle Google OAuth callback, create/update user, return JWT."""
    code_verifier = await pop_oauth_state(state)
    # pop_oauth_state returns None only for truly invalid/missing state (CSRF)
    # It returns "" (empty string) for a valid state with no PKCE code_verifier
    if code_verifier is None:
        raise HTTPException(
            status_code=400,
            detail="OAuth session expired or invalid. Please click 'Continue with Google' again.",
        )

    try:
        flow = build_google_flow()
        # Suppress the "Scope has changed" warning raised by requests-oauthlib.
        # Google always expands "profile"/"email" → "userinfo.profile"/"userinfo.email"
        # in the returned token, which oauthlib incorrectly treats as a scope violation.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            # Only pass code_verifier if we actually have one (PKCE)
            fetch_kwargs: dict = {"code": code}
            if code_verifier:
                fetch_kwargs["code_verifier"] = code_verifier
            flow.fetch_token(**fetch_kwargs)
        creds = _credentials_from_flow(flow)
        user_info = _user_info_from_credentials(creds)

        # Find or create user
        result = await db.execute(select(User).where(User.email == user_info["email"]))
        user = result.scalar_one_or_none()

        tokens = {
            "access_token": creds.token,
            "refresh_token": creds.refresh_token,
            "token_uri": creds.token_uri,
            "expiry": creds.expiry.isoformat() if creds.expiry else None,
        }

        if not user:
            user = User(
                email=user_info["email"],
                name=user_info.get("name", ""),
                picture=user_info.get("picture", ""),
                google_id=user_info["id"],
                google_tokens=encrypt_google_tokens(tokens),
                last_login=datetime.utcnow(),
            )
            db.add(user)
        else:
            user.google_tokens = encrypt_google_tokens(tokens)
            user.last_login = datetime.utcnow()
            user.name = user_info.get("name", user.name)
            user.picture = user_info.get("picture", user.picture)

        await db.flush()
        await db.commit()  # Commit explicitly before redirecting so the user record is persisted
        user_id = str(user.id)

        access_token = create_access_token(data={"sub": user_id})
        refresh_token = create_refresh_token(data={"sub": user_id})

        # Redirect to frontend with tokens
        redirect_url = f"{settings.FRONTEND_URL}/auth/callback?token={access_token}&refresh={refresh_token}"
        return RedirectResponse(url=redirect_url)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Google OAuth callback failed")
        raise HTTPException(status_code=400, detail=f"OAuth error: {str(e)}")


class RefreshTokenRequest(BaseModel):
    refresh_token: str


@router.post("/refresh")
async def refresh_token(request: RefreshTokenRequest):
    """Exchange refresh token for new access token."""
    from app.core.security import verify_token, create_access_token
    payload = verify_token(request.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    access_token = create_access_token(data={"sub": payload["sub"]})
    return {"access_token": access_token}


@router.get("/me")
async def get_current_user(
    user_id=Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get current authenticated user profile."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "picture": user.picture,
        "whatsapp_number": user.whatsapp_number,
        "timezone": user.timezone or "UTC",
        "is_admin": user.is_admin,
    }
