from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app import agent, clock, gcal, tools
from tests.fake_calendar import FakeCalendar

TZ = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=TZ)  # a Monday, 9:00
CALLER = "+15551234567"


@pytest.fixture(autouse=True)
def clinic_env(monkeypatch, tmp_path):
    """Frozen clock, fake calendar, temp messages file, fresh sessions."""
    monkeypatch.setenv("CLINIC_TIMEZONE", "America/New_York")
    monkeypatch.setenv("GOOGLE_CALENDAR_ID", "test-calendar")
    monkeypatch.setattr(clock, "now", lambda: NOW)
    fake = FakeCalendar(TZ)
    monkeypatch.setattr(gcal, "get_service", lambda: fake)
    monkeypatch.setattr(tools, "MESSAGES_FILE", tmp_path / "messages.jsonl")
    agent.SESSIONS.clear()
    return fake


@pytest.fixture
def calendar(clinic_env):
    return clinic_env


def add_event(calendar, day, start, end, summary, phone="+15559998888"):
    """Put an existing clinic appointment in the fake calendar."""
    return calendar.add({
        "summary": summary,
        "description": f"Phone: {phone}",
        "start": {"dateTime": f"{day}T{start}:00-05:00"},
        "end": {"dateTime": f"{day}T{end}:00-05:00"},
    })
