# Sarah: the AI receptionist for Bright Smile Dental

Build a phone receptionist that answers calls through **Vapi**, talks with **Claude**, and books real
appointments in **Google Calendar**. Callers talk to "Sarah".

## The clinic (these rules must match exactly)

- **Hours:** Mon–Fri 8:00–18:00, Sat 9:00–14:00, closed Sunday. Times are in `CLINIC_TIMEZONE` from `.env`.
- **Address:** 123 Main Street, Suite 200.
- **Appointments** start on the hour or half hour, and must end by closing time.
  New patient 60 min, returning patient 30 min, emergency 30 min.
- At most 3 bookings per call (a caller may book for their own household).

## Stack

- Python + FastAPI, managed with `uv` (`uv init`, `uv add ...`, `uv run ...`).
- Claude through the official `anthropic` SDK, model `claude-sonnet-5-5`, with tool use.
- Google Calendar through a service account (`google-api-python-client`, `google-auth`).
- Settings from `.env` with `python-dotenv`: `ANTHROPIC_API_KEY`, `GOOGLE_CALENDAR_ID`,
  `GOOGLE_SERVICE_ACCOUNT_FILE`, `CLINIC_TIMEZONE`. Never print or log their values.

## How a call works (Vapi "Custom LLM")

Vapi POSTs an OpenAI-style request to `POST /chat/completions` for every caller turn:
`{"messages": [...], "stream": true, "call": {"id": "...", "customer": {"number": "+1555..."}}}`

1. Take `call.id` and `call.customer.number` (the caller's phone).
2. From `messages`, take only what the caller said since Sarah last spoke (the `user` messages after the
   last `assistant` one). Ignore Vapi's `system` message and everything older.
3. Run Sarah's turn (Claude + tools, see below) and get the words she says.
4. Answer as an OpenAI SSE stream: one `chat.completion.chunk` with
   `choices[0].delta = {"role": "assistant", "content": text}`, then a chunk with `"delta": {}` and
   `"finish_reason": "stop"`, then `data: [DONE]`. Each line is `data: <json>\n\n`, content type
   `text/event-stream`. If `stream` is false, return one plain `chat.completion` JSON object instead.
5. If anything crashes, Sarah says: "I'm sorry, I'm having a technical issue right now. Please try calling back in a moment."

Vapi plays its own greeting: "Hi, thanks for calling Bright Smile Dental, this is Sarah. How can I help you today?"
Tell Claude in the system prompt that the call opened with it. To end a call, Sarah finishes with one goodbye
word in the caller's language, taken from a fixed list in the code: "Goodbye!", "Adiós!", "Tchau!",
"Au revoir!", "Auf Wiedersehen!", "Ciao!", "Khuda hafiz!", "Ma'a salama!", "Zàijiàn!", "Alvida!".
The Vapi assistant lists the same words as its end-call phrases, so the call ends in any language.

## The 5 lessons from our 100-caller test (requirements)

1. **Answer every tool call.** When Claude returns several `tool_use` blocks, run them all and send all the
   `tool_result`s back in ONE user message. A failed tool still gets a result (`"is_error": true`).
2. **Keep the whole call on the server**, tool results included, in memory keyed by `call.id`.
   Vapi only sends the spoken words, so never rebuild the history from Vapi's messages.
3. **Clinic rules in code, not in the prompt.** The tools refuse: past times, closed days, outside hours,
   off the half-hour grid, clashes with any calendar event, and the same patient (same phone and name)
   twice on one day. A refused booking returns the truth, e.g.
   `{"booked": false, "reason": "That time is not available.", "nearest_free": ["10:30", "11:00"]}`.
   Never a fake success.
4. **Sarah only says something happened if a tool result says so.** She replies in the caller's
   language, every word, the goodbye too.
5. **Privacy.** Look up and cancel appointments only by the caller's own phone number (compare the last
   10 digits). Never reveal anything about other patients: say a time "isn't available", never who has it.
   Hidden number: no booking and no lookup, and Sarah says why.

## Tools

| Tool | What it does |
|---|---|
| `check_availability(date, appointment_type)` | Free start times that day for that length, or why the day is closed |
| `book_appointment(date, time, patient_name, appointment_type)` | Books after every rule passes, or says why not plus nearest free times |
| `find_my_appointments()` | Upcoming appointments under the caller's own number |
| `cancel_appointment(appointment_id)` | Only if that id is in the caller's own appointments |
| `take_message(name, reason, details)` | Saves a message for the team (append to `messages.jsonl`, gitignored) |

`date` is `YYYY-MM-DD`, `time` is 24-hour `HH:MM`, `appointment_type` is `new_patient`, `returning` or
`emergency`. Calendar events look like the clinic's existing ones:
summary `"New Patient - Emma Wilson"` (or `"Returning - ..."`, `"Emergency - ..."`), description
starting `"Phone: +15551234567"`.

## Claude code hints (current SDK)

```python
client = anthropic.Anthropic()              # reads ANTHROPIC_API_KEY from the env (load_dotenv first)
response = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=4000,
    system=[{"type": "text", "text": PROMPT, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": call_context}],  # date, time, caller number: built ONCE per call
    tools=TOOLS,                            # each with "strict": True, "additionalProperties": False
    messages=session.messages,
    output_config={"effort": "low"},        # a phone call needs quick replies
)
session.messages.append({"role": "assistant", "content": response.content})  # append it unchanged
```

- Loop while `stop_reason == "tool_use"` (cap it, e.g. 8 steps). Sarah speaks only the `text` of the **final**
  response (the one that ends the turn). Text Claude writes before a tool call is a note to itself and is never
  spoken: in our test, speaking it made Sarah read her own notes to the caller.
- Keep the history append-only and the system prompt identical for the whole call (thinking blocks are
  checked against it). No `temperature`, no `thinking` setting, no forced `tool_choice`: these 400 or aren't needed.
- If `stop_reason == "refusal"`, Sarah offers to take a message.

## Code layout and testability

- `app/main.py` FastAPI routes: `POST /chat/completions`, `GET /` health check.
- `app/agent.py` sessions + the Claude loop. `app/tools.py` tool schemas + dispatch. `app/clinic.py` the rules.
- `app/gcal.py`: ALL Google Calendar access, through one function `get_service()` so tests can swap in a fake.
  Use only `events().list(calendarId, timeMin, timeMax, singleEvents=True, orderBy="startTime")`,
  `events().insert(calendarId, body)`, `events().get(calendarId, eventId)` and
  `events().delete(calendarId, eventId)`, each with `.execute()`. Filter in Python (no `q=`).
- `app/clock.py`: `now()` is the only source of "now" (timezone-aware, in `CLINIC_TIMEZONE`), so tests can freeze it.
- `app/llm.py`: `get_client()` is the only place the Anthropic client is created.

## Tests

`uv run pytest`, with a fake calendar (in-memory, same 4 calls as above) and a frozen clock. Cover every
clinic rule, privacy, several tool calls in one reply, the SSE and JSON shapes, and history kept by
`call.id` (fake the Claude client for this). No real Google or Vapi calls in tests. Tests that call the
real Claude API are marked `@pytest.mark.live` and skipped by default (`addopts = "-m 'not live'"`).

## Run

```bash
uv run uvicorn app.main:app --port 8000
curl http://localhost:8000/chat/completions -N -H "Content-Type: application/json" -d '{
  "stream": true,
  "call": {"id": "test-1", "customer": {"number": "+15551234567"}},
  "messages": [{"role": "user", "content": "Hi, what are your hours on Saturday?"}]}'
```

## Out of scope

SMS, a database (in-memory sessions are fine), deployment.
