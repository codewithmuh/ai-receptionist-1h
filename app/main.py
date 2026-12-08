"""FastAPI routes: Vapi's Custom LLM endpoint and a health check."""

import json
import logging
import time
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

load_dotenv()  # ANTHROPIC_API_KEY, GOOGLE_*, CLINIC_TIMEZONE; values are never logged

from app import agent, llm  # imported after load_dotenv on purpose

log = logging.getLogger("sarah")
app = FastAPI()


@app.get("/")
def health():
    return {"status": "ok"}


def caller_words(messages: list[dict]) -> str:
    """What the caller said since Sarah last spoke: the user messages after the last assistant one."""
    said = []
    for message in messages:
        if message.get("role") == "assistant":
            said = []
        elif message.get("role") == "user":
            said.append(_text(message.get("content")))
    return "\n".join(s for s in said if s).strip()


def _text(content) -> str:
    if isinstance(content, list):  # OpenAI content parts
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return content or ""


def sarah_says(body: dict) -> str:
    try:
        call = body.get("call") or {}
        session = agent.get_session(call["id"], (call.get("customer") or {}).get("number"))
        words = caller_words(body.get("messages") or [])
        return agent.run_turn(session, words) if words else agent.NOT_HEARD
    except Exception:
        log.exception("turn failed")
        return agent.TECH_ISSUE


def _completion(text: str, chunk: bool, finish: bool, cid: str) -> dict:
    choice = {"index": 0, "finish_reason": "stop" if finish else None}
    if chunk:
        choice["delta"] = {} if finish else {"role": "assistant", "content": text}
    else:
        choice["message"] = {"role": "assistant", "content": text}
    return {"id": cid, "created": int(time.time()), "model": llm.MODEL,
            "object": "chat.completion.chunk" if chunk else "chat.completion", "choices": [choice]}


def _new_id() -> str:
    return f"chatcmpl-{uuid.uuid4().hex}"


def sse(text: str):
    cid = _new_id()
    yield f"data: {json.dumps(_completion(text, chunk=True, finish=False, cid=cid))}\n\n"
    yield f"data: {json.dumps(_completion('', chunk=True, finish=True, cid=cid))}\n\n"
    yield "data: [DONE]\n\n"


@app.post("/chat/completions")
def chat_completions(body: dict):
    text = sarah_says(body)
    if body.get("stream"):
        return StreamingResponse(sse(text), media_type="text/event-stream")
    return _completion(text, chunk=False, finish=True, cid=_new_id())
