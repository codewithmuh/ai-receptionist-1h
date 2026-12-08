"""Real Claude API calls (fake calendar). Skipped by default; run with: uv run pytest -m live"""

import pytest

import app.main  # noqa: F401  (loads .env so the Anthropic client finds its key)
from app import agent
from tests.conftest import CALLER

pytestmark = pytest.mark.live


def test_answers_hours_from_the_prompt():
    said = agent.run_turn(agent.get_session("live-1", CALLER), "Hi, what are your hours on Saturday?")
    assert "9" in said or "nine" in said.lower()


def test_books_a_real_appointment_in_the_fake_calendar(calendar):
    s = agent.get_session("live-2", CALLER)
    agent.run_turn(s, "Hi, I'm a returning patient, Emma Wilson. Please book me Tuesday December 8th at 10am.")
    summaries = [e["summary"] for e in calendar.stored.values()]
    assert summaries == ["Returning - Emma Wilson"]
