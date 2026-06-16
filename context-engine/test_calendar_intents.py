from api.services.calendar_service import fetch_upcoming_events
from api.services.context_service import extract_from_calendar
from api.schemas.request import CalendarContextRequest

events = fetch_upcoming_events(days_ahead=7, max_results=10)
for e in events:
    req = CalendarContextRequest(event_title=e["event_title"], event_description=e["event_description"])
    result = extract_from_calendar(req)
    print("-----")
    print("EVENT:", e["event_title"])
    print("INTENT:", result.model_dump_json(indent=2))
