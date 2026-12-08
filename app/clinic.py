"""Bright Smile Dental's rules, enforced in code (lesson 3: rules in code, not in the prompt)."""

import re
from datetime import date, datetime, time, timedelta

from app import clock

ADDRESS = "123 Main Street, Suite 200"
# date.weekday() -> (opening hour, closing hour). Sunday (6) is closed.
HOURS = {0: (8, 18), 1: (8, 18), 2: (8, 18), 3: (8, 18), 4: (8, 18), 5: (9, 14)}
HOURS_TEXT = "Mon-Fri 8:00-18:00, Sat 9:00-14:00, closed Sunday"
MINUTES = {"new_patient": 60, "returning": 30, "emergency": 30}
LABELS = {"new_patient": "New Patient", "returning": "Returning", "emergency": "Emergency"}
SLOT_MINUTES = 30  # appointments start on the hour or half hour
MAX_BOOKINGS_PER_CALL = 3


def parse_date(text: str) -> date:
    return datetime.strptime(text, "%Y-%m-%d").date()


def parse_time(text: str) -> time:
    return datetime.strptime(text, "%H:%M").time()


def hhmm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def at(day: date, t: time) -> datetime:
    return datetime.combine(day, t, tzinfo=clock.tz())


def start_of_day(day: date) -> datetime:
    return at(day, time(0))


def opening_hours(day: date) -> tuple[datetime, datetime] | None:
    """Opening and closing time that day, or None if closed."""
    if day.weekday() not in HOURS:
        return None
    open_hour, close_hour = HOURS[day.weekday()]
    return at(day, time(open_hour)), at(day, time(close_hour))


def grid_starts(day: date, minutes: int) -> list[datetime]:
    """Every on-grid start that ends by closing time."""
    hours = opening_hours(day)
    if hours is None:
        return []
    start, close = hours
    starts = []
    while start + timedelta(minutes=minutes) <= close:
        starts.append(start)
        start += timedelta(minutes=SLOT_MINUTES)
    return starts


def event_span(event: dict) -> tuple[datetime, datetime]:
    """Start and end of a calendar event. All-day events cover whole days."""
    def parse(edge: dict) -> datetime:
        if "dateTime" in edge:
            return datetime.fromisoformat(edge["dateTime"]).astimezone(clock.tz())
        return start_of_day(date.fromisoformat(edge["date"]))
    return parse(event["start"]), parse(event["end"])


def clashes(start: datetime, end: datetime, events: list[dict]) -> bool:
    for event in events:
        ev_start, ev_end = event_span(event)
        if ev_start < end and ev_end > start:
            return True
    return False


def free_starts(day: date, minutes: int, events: list[dict], now: datetime) -> list[datetime]:
    """Start times that are in the future, on the grid, in hours and clash with nothing."""
    return [
        s for s in grid_starts(day, minutes)
        if s > now and not clashes(s, s + timedelta(minutes=minutes), events)
    ]


def why_not(start: datetime, minutes: int, events: list[dict], now: datetime) -> str | None:
    """The reason a booking at `start` is refused, or None if every rule passes."""
    end = start + timedelta(minutes=minutes)
    hours = opening_hours(start.date())
    if start <= now:
        return "That time has already passed."
    if hours is None:
        return f"The clinic is closed that day. Our hours are {HOURS_TEXT}."
    if start < hours[0] or end > hours[1]:
        return f"That time is outside our opening hours ({HOURS_TEXT}); appointments must end by closing time."
    if start.minute % SLOT_MINUTES or start.second:
        return "Appointments start on the hour or half hour."
    if clashes(start, end, events):
        return "That time is not available."  # never say who has it (lesson 5)
    return None


def nearest(free: list[datetime], target: datetime, count: int = 3) -> list[str]:
    """The `count` free times closest to the one asked for, in time order."""
    closest = sorted(free, key=lambda s: abs(s - target))[:count]
    return [hhmm(s) for s in sorted(closest)]


def last10(number: str | None) -> str:
    """Last 10 digits of a phone number, or "" if it is hidden or too short."""
    digits = re.sub(r"\D", "", number or "")
    return digits[-10:] if len(digits) >= 10 else ""


def event_phone(event: dict) -> str:
    """The patient phone from a description starting "Phone: +15551234567"."""
    match = re.match(r"\s*Phone:\s*([+(\d][\d\s().-]*)", event.get("description") or "")
    return last10(match.group(1)) if match else ""


def event_patient(event: dict) -> tuple[str, str]:
    """("New Patient", "Emma Wilson") from the summary "New Patient - Emma Wilson"."""
    label, _, name = (event.get("summary") or "").partition(" - ")
    return label.strip(), name.strip()


def same_patient_that_day(events: list[dict], phone: str, name: str) -> bool:
    """True if this phone + name already has an appointment in `events`."""
    for event in events:
        if event_phone(event) == last10(phone) and event_patient(event)[1].lower() == name.strip().lower():
            return True
    return False
