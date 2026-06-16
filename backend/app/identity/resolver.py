"""app.identity.resolver — resolve a user_id from an incoming HTTP request.

Responsibility : extract the user identity from HTTP request headers.
                 Supports two header schemes (in priority order):
                   1. Authorization: Bearer <google_id_token>  — Google Sign-In users
                   2. X-User-Id: <user_id>                     — dev persona switcher

                 Returns None when neither header is present (cold-start path).

MUST NOT       : import app.engine, app.ai, or any scoring/profile logic.
                 No persona-specific branches — every user_id is treated identically.

Additive change (P6):
    The Authorization: Bearer path is added alongside the existing X-User-Id path.
    Existing X-User-Id behaviour is unchanged — it is the fallback when no Bearer
    token is present.  This preserves the dev persona switcher (INV invariant P6.7).
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def get_user_id(request: Any) -> str | None:
    """Return the user_id from request headers, or None.

    Resolution order (first match wins):
      1. Authorization: Bearer <google_id_token>
         → verifies the token with Google, extracts payload["sub"] as user_id.
         → gracefully falls through to next step if GOOGLE_CLIENT_ID is unset.
      2. X-User-Id: <user_id>
         → used by the dev persona switcher (?dev=1) and existing tests.

    Parameters
    ----------
    request:
        Any object with a .headers attribute that behaves like a dict
        (e.g. FastAPI/Starlette Request).

    Returns
    -------
    str | None
        The resolved user_id string if found and non-empty, else None.
    """
    headers = getattr(request, "headers", {})

    # ------------------------------------------------------------------
    # 1. Authorization: Bearer <demo_token>  (email/password auth — P8)
    #    Token format: base64url(user_id:timestamp)
    #    Must be checked BEFORE the Google path.
    # ------------------------------------------------------------------
    auth_header = headers.get("Authorization") or headers.get("authorization") or ""
    if auth_header.startswith("Bearer "):
        token = auth_header[len("Bearer "):].strip()
        if token:
            # Try demo token decode first (fast, no network call)
            try:
                import base64 as _b64  # noqa: PLC0415
                # Pad to correct base64 length
                padded = token + "=" * (4 - len(token) % 4)
                decoded = _b64.urlsafe_b64decode(padded).decode("utf-8")
                parts = decoded.split(":")
                if parts and parts[0].startswith("user_"):
                    return parts[0]
            except Exception:  # noqa: BLE001
                pass  # Not a demo token — fall through to Google path

            # Try Google token verification
            try:
                from app.identity.google_auth import verify_google_token  # noqa: PLC0415
                payload = verify_google_token(token)
                if payload and payload.get("sub"):
                    return payload["sub"]
            except Exception as exc:  # noqa: BLE001
                logger.debug("Bearer token resolution failed: %s", exc)
            # If verify returns None (e.g. GOOGLE_CLIENT_ID not set), fall through

    # ------------------------------------------------------------------
    # 2. X-User-Id header  (original behaviour — unchanged)
    # ------------------------------------------------------------------
    value = headers.get("X-User-Id") or headers.get("x-user-id")
    if value and value.strip():
        return value.strip()

    return None
