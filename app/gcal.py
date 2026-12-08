"""ALL Google Calendar access goes through this file."""

import os
from datetime import datetime

SCOPES = ["https://www.googleapis.com/auth/calendar"]

_service = None


def get_service():
    """The Calendar API client. Tests replace this with a fake."""
    global _service
    if _service is None:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            os.environ["GOOGLE_SERVICE_ACCOUNT_FILE"], scopes=SCOPES
        )
        _service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    return _service


def _calendar_id() -> str:
    return os.environ["GOOGLE_CALENDAR_ID"]


def list_events(start: datetime, end: datetime) -> list[dict]:
    result = get_service().events().list(
        calendarId=_calendar_id(),
        timeMin=start.isoformat(),
        timeMax=end.isoformat(),
        singleEvents=True,
        orderBy="startTime",
    ).execute()
    return result.get("items", [])


def insert_event(body: dict) -> dict:
    return get_service().events().insert(calendarId=_calendar_id(), body=body).execute()


def delete_event(event_id: str) -> None:
    get_service().events().delete(calendarId=_calendar_id(), eventId=event_id).execute()
