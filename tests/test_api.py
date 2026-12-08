import json

import pytest
from fastapi.testclient import TestClient

from app import agent, llm
from app.main import app, caller_words
from tests.fake_claude import FakeClaude, reply, text

client = TestClient(app)


def body(stream=True, call_id="call-1", messages=None):
    return {
        "stream": stream,
        "call": {"id": call_id, "customer": {"number": "+15551234567"}},
        "messages": messages or [{"role": "user", "content": "What are your hours on Saturday?"}],
    }


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude(reply("end_turn", text("We're open nine to two on Saturday.")))
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    return fake


def sse_events(response):
    return [line.removeprefix("data: ") for line in response.text.split("\n\n") if line]


def test_health():
    assert client.get("/").json() == {"status": "ok"}


def test_streaming_answer_is_openai_sse(claude):
    response = client.post("/chat/completions", json=body())
    assert response.headers["content-type"].startswith("text/event-stream")
    first, last, done = sse_events(response)
    first, last = json.loads(first), json.loads(last)
    assert first["object"] == "chat.completion.chunk"
    assert first["choices"][0]["delta"] == {"role": "assistant", "content": "We're open nine to two on Saturday."}
    assert last["choices"][0] == {"index": 0, "delta": {}, "finish_reason": "stop"}
    assert first["id"] == last["id"]
    assert done == "[DONE]"


def test_non_streaming_answer_is_one_json_object(claude):
    data = client.post("/chat/completions", json=body(stream=False)).json()
    assert data["object"] == "chat.completion"
    assert data["choices"][0]["message"] == {"role": "assistant", "content": "We're open nine to two on Saturday."}
    assert data["choices"][0]["finish_reason"] == "stop"


def test_crash_makes_sarah_apologise(monkeypatch):
    def broken():
        raise RuntimeError("boom")
    monkeypatch.setattr(llm, "get_client", broken)
    data = client.post("/chat/completions", json=body(stream=False)).json()
    assert data["choices"][0]["message"]["content"] == agent.TECH_ISSUE


def test_only_new_caller_words_reach_claude(claude):
    messages = [
        {"role": "system", "content": "Vapi's own system prompt"},
        {"role": "assistant", "content": "Hi, thanks for calling..."},
        {"role": "user", "content": "Old words"},
        {"role": "assistant", "content": "Earlier reply"},
        {"role": "user", "content": "I'd like to book"},
        {"role": "user", "content": [{"type": "text", "text": "for Tuesday"}]},
    ]
    client.post("/chat/completions", json=body(messages=messages))
    assert claude.requests[0]["messages"] == [{"role": "user", "content": "I'd like to book\nfor Tuesday"}]


def test_caller_words_empty_when_sarah_spoke_last():
    assert caller_words([{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]) == ""
