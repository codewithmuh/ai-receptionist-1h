"""Call sessions and Sarah's Claude loop."""

import threading
from dataclasses import dataclass, field

from app import clinic, clock, llm, tools

MAX_STEPS = 8  # Claude calls per caller turn
GREETING = "Hi, thanks for calling Bright Smile Dental, this is Sarah. How can I help you today?"
TECH_ISSUE = "I'm sorry, I'm having a technical issue right now. Please try calling back in a moment."
REFUSAL = "I'm sorry, I can't help with that. I can take a message for the team if you'd like."
NOT_HEARD = "Sorry, could you say that again?"
# Vapi lists the same words as end-call phrases, so the call ends in any language
GOODBYES = ["Goodbye!", "Adiós!", "Tchau!", "Au revoir!", "Auf Wiedersehen!",
            "Ciao!", "Khuda hafiz!", "Ma'a salama!", "Zàijiàn!", "Alvida!"]

PROMPT = f"""You are Sarah, the receptionist at Bright Smile Dental, talking with a caller on the phone.

The call opened with this greeting, already spoken by you: "{GREETING}"

Clinic facts:
- Address: {clinic.ADDRESS}.
- Hours: {clinic.HOURS_TEXT}.
- Appointment types: new_patient (60 minutes), returning (30 minutes), emergency (30 minutes).
- A caller may book up to {clinic.MAX_BOOKINGS_PER_CALL} appointments per call, for themselves or their household.

How to work:
- Use the tools for availability, bookings, cancellations and messages. Never guess a free time.
- Say something happened (booked, cancelled, message saved) only if a tool result says so. If a booking \
is refused, tell the caller the reason from the result and offer the nearest free times it gives.
- To book you need the patient's full name, the appointment type, the date and the time. Ask for what is missing.
- You can only look up and cancel appointments booked under the number the caller is calling from. \
Never share anything about other patients: a taken time simply "isn't available".
- If the caller's number is hidden, explain that you can't book or look up appointments without caller ID, \
and offer to take a message instead.
- If you can't help with something, offer to take a message for the team.

How to speak:
- This is a phone call: short, warm, natural sentences and one question at a time. No lists, markdown, \
emojis or symbols. Say times the way people say them, like "ten thirty".
- Reply in the caller's language, every word.
- When the conversation is over, end your reply with exactly one goodbye word from this list, in the caller's \
language, with nothing after it: {", ".join(GOODBYES)}. If their language is not in the list, use "Goodbye!". \
Never use these words at any other time, because saying one hangs up the call."""


@dataclass
class Session:
    call_id: str
    phone: str | None
    context: str  # built once per call, so the system prompt never changes mid-call
    messages: list = field(default_factory=list)  # append-only, tool results included (lesson 2)
    bookings: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)


SESSIONS: dict[str, Session] = {}
_sessions_lock = threading.Lock()


def call_context(phone: str | None) -> str:
    now = clock.now()
    number = phone if clinic.last10(phone) else "hidden (no booking, lookup or cancelling possible)"
    return f"Call started {now:%A %Y-%m-%d %H:%M} (clinic time zone {clock.tz()}). Caller's phone number: {number}."


def get_session(call_id: str, phone: str | None) -> Session:
    with _sessions_lock:
        if call_id not in SESSIONS:
            SESSIONS[call_id] = Session(call_id, phone, call_context(phone))
        return SESSIONS[call_id]


def ask_claude(session: Session):
    return llm.get_client().messages.create(
        model=llm.MODEL,
        max_tokens=4000,
        system=[{"type": "text", "text": PROMPT, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": session.context}],
        tools=tools.TOOLS,
        messages=session.messages,
        output_config={"effort": "low"},  # a phone call needs quick replies
    )


def spoken_text(response) -> str:
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    return text or NOT_HEARD


def run_turn(session: Session, caller_text: str) -> str:
    """One caller turn: Claude + tools until Sarah has something to say."""
    with session.lock:
        session.messages.append({"role": "user", "content": caller_text})
        for _ in range(MAX_STEPS):
            response = ask_claude(session)
            session.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "refusal":
                return REFUSAL
            if response.stop_reason != "tool_use":
                return spoken_text(response)  # only the final response is spoken
            # answer every tool call, all results in ONE user message (lesson 1)
            results = [tools.run_tool(session, b) for b in response.content if b.type == "tool_use"]
            session.messages.append({"role": "user", "content": results})
        return TECH_ISSUE
