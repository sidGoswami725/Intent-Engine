import httpx
import json

def test_calendar_event(title, description):
    print(f"\n📅 Incoming Event: {title}")
    print(f"📝 Description: {description}")
    
    payload = {
        "event_title": title,
        "event_description": description
    }
    
    try:
        with httpx.Client(timeout=30) as client:
            response = client.post("http://localhost:8001/extract/calendar", json=payload)
            response.raise_for_status()
            
            result = response.json()
            print("\n✅ Extracted Intent (JSON):")
            print(json.dumps(result, indent=2))
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    # Test 1: A Party
    test_calendar_event(
        title="Rohan's Birthday Bash 🎂",
        description="Location: My house. Expecting about 12 people. We need to organize the cake and snacks."
    )
    
    # Test 2: A Trip
    test_calendar_event(
        title="Manali Trek 🏔️",
        description="Leaving Friday night. Bringing the new tent and trekking poles."
    )
    
    # Test 3: Unknown / Non-shopping event
    test_calendar_event(
        title="1:1 Sync with Manager",
        description="Quarterly performance review discussion."
    )
