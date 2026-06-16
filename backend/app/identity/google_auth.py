"""app.identity.google_auth — Google Identity token verification.

Responsibility : verify a Google ID token using the official google-auth library.
                 Returns the token payload dict on success, None on failure.

MUST NOT       : import app.engine, app.ai, or any scoring/profile logic.

Usage:
    from app.identity.google_auth import verify_google_token

    payload = verify_google_token(id_token_str)
    if payload:
        user_id = payload["sub"]   # stable Google user identifier
        email   = payload["email"]
        name    = payload["name"]
        picture = payload.get("picture")
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

GOOGLE_CLIENT_ID: str | None = os.getenv("GOOGLE_CLIENT_ID") or None


def verify_google_token(id_token_str: str) -> dict | None:
    """Verify a Google ID token and return its payload, or None on failure.

    Parameters
    ----------
    id_token_str:
        The raw JWT id_token string from the Google Sign-In response.

    Returns
    -------
    dict | None
        The verified token payload containing at minimum:
          - sub:     Google user ID (stable, opaque string)
          - email:   user's email address
          - name:    user's full display name
          - picture: profile picture URL (may be absent)
        Returns None when:
          - GOOGLE_CLIENT_ID env var is not set (graceful degradation)
          - The token is invalid, expired, or fails audience verification
          - The google-auth library is not installed
    """
    if not GOOGLE_CLIENT_ID:
        logger.debug("GOOGLE_CLIENT_ID not configured — skipping token verification")
        return None

    try:
        from google.auth.transport.requests import Request  # noqa: PLC0415
        from google.oauth2 import id_token as google_id_token  # noqa: PLC0415

        payload = google_id_token.verify_oauth2_token(
            id_token_str,
            Request(),
            audience=GOOGLE_CLIENT_ID,
        )
        return payload

    except ImportError:
        logger.warning(
            "google-auth library not installed. "
            "Install with: pip install google-auth google-auth-oauthlib"
        )
        return None

    except Exception as exc:  # noqa: BLE001
        logger.warning("Google token verification failed: %s", exc)
        return None
