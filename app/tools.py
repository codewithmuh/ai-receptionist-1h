"""Sarah's tools: the schemas Claude sees, and the code that runs them."""

import json
from datetime import timedelta
from pathlib import Path

from app import clinic, clock, gcal

MESSAGES_FILE = Path("messages.jsonl")
LOOKAHEAD_DAYS = 180  # how far ahead find_my_appointments looks
HIDDEN_NUMBER = (
    "The caller's phone number is hidden, so I can't book, look up or cancel appointments. "
    "Ask them to call back with caller ID turned on, or take a message."
)

TYPE = {"type": "string", "enum": list(clinic.MINUTES)}
DATE = {"type": "string", "description": "YYYY-MM-DD"}


def _tool(name: str, description: str, properties: dict) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


TOOLS = [
    _tool("check_availability", "Free start times on a date for an appointment type, or why the day is closed.",
          {"date": DATE, "appointment_type": TYPE}),
    _tool("book_appointment", "Book an appointment. Returns booked true/false; if false, the reason and nearest free times.",
          {"date": DATE, "time": {"type": "string", "description": "24-hour HH:MM"},
           "patient_name": {"type": "string"}, "appointment_type": TYPE}),
    _tool("find_my_appointments", "Upcoming appointments booked under the caller's own phone number.", {}),
    _tool("cancel_appointment", "Cancel one of the caller's own appointments by its appointment_id.",
          {"appointment_id": {"type": "string"}}),
    _tool("take_message", "Save a message for the clinic team.",
          {"name": {"type": "string"}, "reason": {"type": "string"}, "details": {"type": "string"}}),
]


def _day_events(day) -> list[dict]:
    start = clinic.start_of_day(day)
    return gcal.list_events(start, start + timedelta(days=1))


def check_availability(session, date: str, appointment_type: str) -> dict:
    day = clinic.parse_date(date)
    minutes = clinic.MINUTES[appointment_type]
    if clinic.opening_hours(day) is None:
        return {"date": date, "open": False, "reason": f"The clinic is closed that day. Our hours are {clinic.HOURS_TEXT}."}
    if day < clock.now().date():
        return {"date": date, "open": False, "reason": "That date has already passed."}
    free = clinic.free_starts(day, minutes, _day_events(day), clock.now())
    return {"date": date, "weekday": day.strftime("%A"), "open": True,
            "free_times": [clinic.hhmm(s) for s in free]}


def book_appointment(session, date: str, time: str, patient_name: str, appointment_type: str) -> dict:
    if not clinic.last10(session.phone):
        return {"booked": False, "reason": HIDDEN_NUMBER}
    if session.bookings >= clinic.MAX_BOOKINGS_PER_CALL:
        return {"booked": False, "reason": f"At most {clinic.MAX_BOOKINGS_PER_CALL} bookings per call."}
    if not patient_name.strip():
        return {"booked": False, "reason": "I need the patient's name to book."}

    day = clinic.parse_date(date)
    start = clinic.at(day, clinic.parse_time(time))
    minutes = clinic.MINUTES[appointment_type]
    events = _day_events(day)

    reason = clinic.why_not(start, minutes, events, clock.now())
    if reason is None and clinic.same_patient_that_day(events, session.phone, patient_name):
        reason = f"{patient_name} already has an appointment that day."
    if reason:
        free = clinic.free_starts(day, minutes, events, clock.now())
        return {"booked": False, "reason": reason, "nearest_free": clinic.nearest(free, start)}

    event = gcal.insert_event({
        "summary": f"{clinic.LABELS[appointment_type]} - {patient_name.strip()}",
        "description": f"Phone: {session.phone}\nBooked by Sarah (AI receptionist)",
        "start": {"dateTime": start.isoformat(), "timeZone": str(clock.tz())},
        "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat(), "timeZone": str(clock.tz())},
    })
    session.bookings += 1
    return {"booked": True, "appointment_id": event["id"], "date": date, "time": clinic.hhmm(start),
            "patient_name": patient_name.strip(), "appointment_type": appointment_type,
            "address": clinic.ADDRESS}


def _my_appointments(session) -> list[dict]:
    """Upcoming events whose phone matches the caller's (last 10 digits, lesson 5)."""
    now = clock.now()
    events = gcal.list_events(now, now + timedelta(days=LOOKAHEAD_DAYS))
    mine = []
    for event in events:
        if clinic.event_phone(event) == clinic.last10(session.phone):
            start, _ = clinic.event_span(event)
            label, name = clinic.event_patient(event)
            mine.append({"appointment_id": event["id"], "date": start.date().isoformat(),
                         "time": clinic.hhmm(start), "type": label, "patient_name": name})
    return mine


def find_my_appointments(session) -> dict:
    if not clinic.last10(session.phone):
        return {"found": False, "reason": HIDDEN_NUMBER}
    return {"appointments": _my_appointments(session)}


def cancel_appointment(session, appointment_id: str) -> dict:
    if not clinic.last10(session.phone):
        return {"cancelled": False, "reason": HIDDEN_NUMBER}
    if appointment_id not in [a["appointment_id"] for a in _my_appointments(session)]:
        return {"cancelled": False, "reason": "No upcoming appointment with that id under the caller's number."}
    gcal.delete_event(appointment_id)
    return {"cancelled": True, "appointment_id": appointment_id}


def take_message(session, name: str, reason: str, details: str) -> dict:
    entry = {"time": clock.now().isoformat(), "call_id": session.call_id, "phone": session.phone,
             "name": name, "reason": reason, "details": details}
    with MESSAGES_FILE.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return {"saved": True}


HANDLERS = {
    "check_availability": check_availability,
    "book_appointment": book_appointment,
    "find_my_appointments": find_my_appointments,
    "cancel_appointment": cancel_appointment,
    "take_message": take_message,
}


def run_tool(session, block) -> dict:
    """Run one tool_use block. Always returns a tool_result, even on failure (lesson 1)."""
    try:
        result = HANDLERS[block.name](session, **block.input)
        return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}
    except Exception as error:  # any failure still gets a result (lesson 1)
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": f"{type(error).__name__}: {error}"}
