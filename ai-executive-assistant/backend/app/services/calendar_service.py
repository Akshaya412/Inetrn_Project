from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from app.core.config import settings, get_google_oauth_credentials
from app.core.security import decrypt_google_tokens
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import logging
import pytz

logger = logging.getLogger(__name__)


def get_calendar_service(google_tokens_json: str):
    tokens = decrypt_google_tokens(google_tokens_json)
    client_id, client_secret = get_google_oauth_credentials()
    creds = Credentials(
        token=tokens.get("access_token"),
        refresh_token=tokens.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=settings.GOOGLE_SCOPES,
    )
    return build("calendar", "v3", credentials=creds)


async def fetch_events(
    google_tokens_json: str,
    time_min: Optional[datetime] = None,
    time_max: Optional[datetime] = None,
    max_results: int = 50,
) -> List[Dict[str, Any]]:
    """Fetch calendar events."""
    try:
        service = get_calendar_service(google_tokens_json)
        if not time_min:
            time_min = datetime.utcnow()
        if not time_max:
            time_max = time_min + timedelta(days=7)

        events_result = service.events().list(
            calendarId="primary",
            timeMin=time_min.isoformat() + "Z",
            timeMax=time_max.isoformat() + "Z",
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
        ).execute()

        events = []
        for event in events_result.get("items", []):
            events.append(parse_event(event))
        return events
    except Exception as e:
        logger.error(f"Calendar fetch error: {e}")
        return []


def parse_event(event: dict) -> Dict[str, Any]:
    start = event.get("start", {})
    end = event.get("end", {})
    
    attendees = []
    for a in event.get("attendees", []):
        attendees.append({
            "email": a.get("email"),
            "name": a.get("displayName", a.get("email", "")),
            "response_status": a.get("responseStatus", "needsAction"),
        })

    # Detect meeting platform from conference data or location
    conf = event.get("conferenceData", {})
    meeting_link = ""
    platform = "other"
    for entry in conf.get("entryPoints", []):
        if entry.get("entryPointType") == "video":
            meeting_link = entry.get("uri", "")
    
    if "meet.google.com" in meeting_link:
        platform = "google_meet"
    elif "zoom.us" in (meeting_link + event.get("location", "")):
        platform = "zoom"
    elif "teams.microsoft.com" in (meeting_link + event.get("location", "")):
        platform = "teams"

    return {
        "google_event_id": event["id"],
        "calendar_id": event.get("organizer", {}).get("email", "primary"),
        "title": event.get("summary", "Untitled Meeting"),
        "description": event.get("description", ""),
        "location": event.get("location", ""),
        "meeting_link": meeting_link,
        "platform": platform,
        "start_time": start.get("dateTime", start.get("date")),
        "end_time": end.get("dateTime", end.get("date")),
        "attendees": attendees,
        "organizer_email": event.get("organizer", {}).get("email", ""),
        "status": event.get("status", "confirmed"),
        "recurrence": event.get("recurrence"),
    }


async def create_event(
    google_tokens_json: str,
    title: str,
    start_time: datetime,
    end_time: datetime,
    description: str = "",
    attendees: Optional[List[str]] = None,
    location: str = "",
    add_meet_link: bool = True,
) -> Dict[str, Any]:
    """Create a Google Calendar event."""
    service = get_calendar_service(google_tokens_json)
    
    event_body = {
        "summary": title,
        "description": description,
        "location": location,
        "start": {"dateTime": start_time.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end_time.isoformat(), "timeZone": "UTC"},
        "attendees": [{"email": a} for a in (attendees or [])],
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "email", "minutes": 24 * 60},
                {"method": "popup", "minutes": 30},
            ],
        },
    }
    
    if add_meet_link:
        event_body["conferenceData"] = {
            "createRequest": {"requestId": f"ai-assistant-{start_time.timestamp()}"}
        }

    created = service.events().insert(
        calendarId="primary",
        body=event_body,
        conferenceDataVersion=1 if add_meet_link else 0,
        sendUpdates="all",
    ).execute()
    
    return parse_event(created)


async def find_free_slots(
    google_tokens_json: str,
    duration_minutes: int = 60,
    days_ahead: int = 5,
    working_hours_start: int = 9,
    working_hours_end: int = 18,
) -> List[Dict[str, Any]]:
    """Find available time slots in the calendar."""
    events = await fetch_events(
        google_tokens_json,
        time_min=datetime.utcnow(),
        time_max=datetime.utcnow() + timedelta(days=days_ahead),
        max_results=100,
    )

    # Build busy intervals
    busy = []
    for e in events:
        try:
            start = datetime.fromisoformat(str(e["start_time"]).replace("Z", ""))
            end = datetime.fromisoformat(str(e["end_time"]).replace("Z", ""))
            busy.append((start, end))
        except Exception:
            continue

    # Find free slots
    free_slots = []
    check_time = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    end_search = check_time + timedelta(days=days_ahead)

    while check_time < end_search and len(free_slots) < 10:
        slot_end = check_time + timedelta(minutes=duration_minutes)
        
        # Only within working hours
        if working_hours_start <= check_time.hour < working_hours_end:
            # Check if slot overlaps with any busy period
            is_free = not any(b[0] < slot_end and b[1] > check_time for b in busy)
            
            if is_free:
                free_slots.append({
                    "start": check_time.isoformat(),
                    "end": slot_end.isoformat(),
                    "display": check_time.strftime("%A, %B %d at %I:%M %p"),
                })

        check_time += timedelta(minutes=30)

    return free_slots


async def delete_event(google_tokens_json: str, event_id: str) -> bool:
    """Delete a calendar event."""
    try:
        service = get_calendar_service(google_tokens_json)
        service.events().delete(calendarId="primary", eventId=event_id).execute()
        return True
    except Exception as e:
        logger.error(f"Delete event error: {e}")
        return False
