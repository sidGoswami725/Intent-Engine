import datetime
import os.path
import httpx
import json

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# If modifying these scopes, delete the file token.json.
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
CONTEXT_ENGINE_URL = "http://localhost:8001/extract/calendar"

def main():
    """Shows basic usage of the Google Calendar API.
    Prints the start and name of the next 10 events on the user's calendar,
    then sends them to the Context Engine for intent extraction.
    """
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first
    # time.
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                "credentials.json", SCOPES
            )
            # This opens the browser for the user to log in
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open("token.json", "w") as token:
            token.write(creds.to_json())

    try:
        service = build("calendar", "v3", credentials=creds)

        # Call the Calendar API to get upcoming events for the next 7 days
        now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        time_max = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7)).isoformat().replace("+00:00", "Z")
        
        print(f"Fetching upcoming events from {now} to {time_max}...")
        events_result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=now,
                timeMax=time_max,
                maxResults=10,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        events = events_result.get("items", [])

        if not events:
            print("No upcoming events found in the next 7 days.")
            return

        print(f"Found {len(events)} events. Syncing with Context Engine...\n")

        with httpx.Client(timeout=60.0) as client:
            for event in events:
                # Get event details
                title = event.get("summary", "No Title")
                description = event.get("description", "No Description")
                start = event["start"].get("dateTime", event["start"].get("date"))
                
                print(f"📅 Event: {title} (Starts: {start})")
                print("Processing via Context Engine...")
                
                payload = {
                    "event_title": title,
                    "event_description": description
                }
                
                try:
                    response = client.post(CONTEXT_ENGINE_URL, json=payload)
                    response.raise_for_status()
                    intent_data = response.json()
                    
                    print(f"✅ Intent Extracted:")
                    print(json.dumps(intent_data, indent=2))
                    print("-" * 50)
                except httpx.HTTPError as e:
                    print(f"❌ Failed to extract intent: {e}")
                    print("-" * 50)

    except HttpError as error:
        print(f"An error occurred with Google API: {error}")

if __name__ == "__main__":
    main()
