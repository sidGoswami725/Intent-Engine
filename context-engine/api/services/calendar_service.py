"""
api/services/calendar_service.py

Google Calendar integration — fetches upcoming events and returns them
as CalendarEvent dicts for predictive intent extraction.

Uses OAuth 2.0 with credentials.json + token.json (desktop app flow).
Tokens are auto-refreshed when expired.
"""

import datetime
from pathlib import Path
from typing import List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from api.utils.logger import get_logger

log = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CREDENTIALS_FILE = _PROJECT_ROOT / "credentials.json"
_TOKEN_FILE = _PROJECT_ROOT / "token.json"


def _get_credentials() -> Optional[Credentials]:
    """Load or refresh Google OAuth credentials."""
    creds = None

    if _TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _TOKEN_FILE.write_text(creds.to_json())
            log.info("google_token_refreshed")
        except Exception as exc:
            log.warning("google_token_refresh_failed", error=str(exc))
            creds = None

    if not creds or not creds.valid:
        if not _CREDENTIALS_FILE.exists():
            log.error("google_credentials_missing", path=str(_CREDENTIALS_FILE))
            return None
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(_CREDENTIALS_FILE), SCOPES
            )
            creds = flow.run_local_server(port=0)
            _TOKEN_FILE.write_text(creds.to_json())
            log.info("google_oauth_completed")
        except Exception as exc:
            log.error("google_oauth_failed", error=str(exc))
            return None

    return creds


def fetch_upcoming_events(days_ahead: int = 7, max_results: int = 10) -> List[dict]:
    """
    Fetch upcoming calendar events from the user's primary Google Calendar.

    Args:
        days_ahead: How many days ahead to look (default 7).
        max_results: Maximum events to return (default 10).

    Returns:
        List of dicts with keys: event_title, event_description, start, end, attendees_count.
        Returns empty list if credentials are unavailable or API fails.
    """
    creds = _get_credentials()
    if not creds:
        log.warning("calendar_fetch_skipped", reason="no valid credentials")
        return []

    try:
        service = build("calendar", "v3", credentials=creds)

        now = datetime.datetime.utcnow()
        time_min = now.isoformat() + "Z"
        time_max = (now + datetime.timedelta(days=days_ahead)).isoformat() + "Z"

        result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=time_min,
                timeMax=time_max,
                maxResults=max_results,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )

        events = result.get("items", [])
        log.info("calendar_events_fetched", count=len(events), days_ahead=days_ahead)

        parsed = []
        for event in events:
            summary = event.get("summary", "").strip()
            if not summary:
                continue

            description = event.get("description", "")
            start = event.get("start", {}).get("dateTime") or event.get("start", {}).get("date", "")
            end = event.get("end", {}).get("dateTime") or event.get("end", {}).get("date", "")

            attendees = event.get("attendees", [])
            attendees_count = len(attendees) if attendees else None

            parsed.append({
                "event_title": summary,
                "event_description": description.strip() if description else None,
                "start": start,
                "end": end,
                "attendees_count": attendees_count,
            })

        return parsed

    except Exception as exc:
        log.error("calendar_fetch_failed", error=str(exc))
        return []
