from dataclasses import dataclass  # Lightweight container for authenticated user identity
from fastapi import Depends, HTTPException, status  # FastAPI DI & HTTP error helpers
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # Extracts Bearer JWT from Authorization header
import jwt  # PyJWT library for verifying Supabase HS256 JWT tokens

from app.config import settings  # Access demo_mode and supabase_jwt_secret

_bearer_scheme = HTTPBearer(auto_error=False)  # Optional Bearer parser so Demo Mode can run without token


@dataclass
class AuthUser:
    """Authenticated user context injected into protected API endpoints."""

    user_id: str  # Supabase UUID (`sub` claim) or "demo-user"
    email: str | None = None  # User email when authenticated
    is_demo: bool = False  # True when operating under Demo Mode fallback


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthUser:
    """Verify Supabase JWT when provided, or allow Demo Mode when enabled."""
    if credentials and credentials.credentials:  # Check if client sent Authorization: Bearer <token>
        token = credentials.credentials  # Extract raw JWT string
        if not settings.supabase_jwt_secret:  # If server lacks JWT signing secret
            if settings.demo_mode:  # In Demo Mode, decode claims without signature enforcement
                try:
                    payload = jwt.decode(token, options={"verify_signature": False})
                    return AuthUser(
                        user_id=str(payload.get("sub", "demo-user")),
                        email=payload.get("email"),
                        is_demo=False,
                    )
                except jwt.PyJWTError:
                    return AuthUser(user_id="demo-user", is_demo=True)
            # In strict production without JWT secret, fail loudly
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="SUPABASE_JWT_SECRET is not configured on the backend.",
            )

        try:
            # Verify signature, expiration, and Supabase "authenticated" audience claim
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
            )
            return AuthUser(
                user_id=str(payload.get("sub", "unknown-user")),
                email=payload.get("email"),
                is_demo=False,
            )
        except jwt.PyJWTError as exc:
            if settings.demo_mode:  # Allow fallback to demo user if demo_mode is enabled
                return AuthUser(user_id="demo-user", is_demo=True)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid authentication token: {exc}",
            ) from exc

    if settings.demo_mode:  # Allow unauthenticated visitor access when Demo Mode is active
        return AuthUser(user_id="demo-user", email="demo@codeaudit.ai", is_demo=True)

    # Reject unauthenticated requests when Demo Mode is disabled
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
    )
