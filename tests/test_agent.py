import json

import pytest

from app import agent, llm
from tests.conftest import CALLER
from tests.fake_claude import FakeClaude, reply, text, tool_use


@pytest.fixture
def claude(monkeypatch):
    def install(*replies):
        fake = FakeClaude(*replies)
        monkeypatch.setattr(llm, "get_client", lambda: fake)
        return fake
    return install


def session(call_id="call-1", phone=CALLER):
    return agent.get_session(call_id, phone)


def test_several_tool_calls_all_answered_in_one_message(claude, calendar):
    fake = claude(
        reply("tool_use",
              text("Let me check both days."),  # a note to itself, never spoken
              tool_use("tu_1", "check_availability", date="2026-12-08", appointment_type="returning"),
              tool_use("tu_2", "check_availability", date="2026-12-13", appointment_type="returning"),
              tool_use("tu_3", "cancel_appointment", appointment_id="nope")),
        reply("end_turn", text("Tuesday works, we're closed Sunday.")),
    )
    said = agent.run_turn(session(), "Tuesday or Sunday?")
    assert said == "Tuesday works, we're closed Sunday."

    results = fake.requests[1]["messages"][-1]
    assert results["role"] == "user"
    assert [r["tool_use_id"] for r in results["content"]] == ["tu_1", "tu_2", "tu_3"]
    assert json.loads(results["content"][1]["content"])["open"] is False


def test_failing_tool_returns_is_error_and_the_loop_continues(claude, calendar):
    fake = claude(
        reply("tool_use", tool_use("tu_1", "book_appointment", date="tomorrow", time="10:00",
                                   patient_name="Emma Wilson", appointment_type="returning")),
        reply("end_turn", text("Which date did you mean?")),
    )
    assert agent.run_turn(session(), "Book me tomorrow") == "Which date did you mean?"
    assert fake.requests[1]["messages"][-1]["content"][0]["is_error"] is True


def test_history_is_kept_on_the_server_by_call_id(claude, calendar):
    fake = claude(
        reply("tool_use", tool_use("tu_1", "check_availability", date="2026-12-08", appointment_type="returning")),
        reply("end_turn", text("I have 8 in the morning.")),
        reply("end_turn", text("Great.")),
        reply("end_turn", text("Hello, other caller.")),
    )
    agent.run_turn(session("call-1"), "Anything Tuesday?")
    agent.run_turn(session("call-1"), "Perfect")
    agent.run_turn(session("call-2"), "Hi")

    second_turn = fake.requests[2]["messages"]
    assert [m["role"] for m in second_turn] == ["user", "assistant", "user", "assistant", "user"]
    assert second_turn[2]["content"][0]["type"] == "tool_result"  # tool results kept
    assert second_turn[-1] == {"role": "user", "content": "Perfect"}
    assert fake.requests[3]["messages"] == [{"role": "user", "content": "Hi"}]  # other call, own history


def test_request_shape_and_stable_system_prompt(claude):
    fake = claude(reply("end_turn", text("Hi!")), reply("end_turn", text("Sure.")))
    agent.run_turn(session(), "Hi")
    agent.run_turn(session(), "Thanks")
    first, second = fake.requests
    assert first["model"] == "claude-sonnet-5-5"
    assert first["output_config"] == {"effort": "low"}
    assert first["system"] == second["system"]  # identical for the whole call
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert CALLER in first["system"][1]["text"]
    assert not {"temperature", "thinking", "tool_choice"} & set(first)


def test_refusal_offers_to_take_a_message(claude):
    claude(reply("refusal"))
    assert agent.run_turn(session(), "...") == agent.REFUSAL


def test_tool_loop_is_capped(claude, calendar):
    looping = [reply("tool_use", tool_use(f"tu_{i}", "find_my_appointments")) for i in range(agent.MAX_STEPS)]
    claude(*looping)
    assert agent.run_turn(session(), "Loop forever") == agent.TECH_ISSUE


def test_prompt_mentions_greeting_and_goodbye_words():
    assert agent.GREETING in agent.PROMPT
    for word in agent.GOODBYES:
        assert word in agent.PROMPT


def test_hidden_number_is_in_the_call_context():
    assert "hidden" in agent.get_session("call-x", None).context
