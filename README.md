# How to build an AI receptionist with Claude Code (Claude + Vapi + Google Calendar)

The code from the video **"How to Build an AI Receptionist with Claude Code in 1 Hour"**: https://youtu.be/aITeT24ezqo

Sarah answers the phone for a made-up dental clinic, Bright Smile Dental. She checks free times, books
and cancels appointments in a real Google Calendar, and takes messages. Claude Code built this repo on
camera from `SPEC.md`.

```
phone → Vapi (speech to text, text to speech) → this server (FastAPI) → Claude
                                                       ↓
                                               Google Calendar
```

Vapi turns the caller's voice into text and sends it to `POST /chat/completions` (Vapi's "Custom LLM").
The server asks Claude (`claude-sonnet-5-5`) what to say. Claude can call tools (check availability,
book, find, cancel, take a message), and the clinic's rules live in code, so a booking that breaks a
rule is refused, never faked. Vapi speaks the reply.

## What's in the repo

| Path | What it is |
|---|---|
| `SPEC.md` | The spec Claude Code built from |
| `CLAUDE.md` | The rules file Claude Code follows in this project |
| `.claude/settings.json` | Claude Code permissions used for the build |
| `app/main.py` | Routes: `POST /chat/completions` and `GET /` health check |
| `app/agent.py` | Call sessions, Sarah's prompt and the Claude tool loop |
| `app/tools.py` | Tool schemas and what each tool does |
| `app/clinic.py` | The clinic's rules: hours, appointment lengths, address |
| `app/gcal.py` | All Google Calendar access |
| `tests/` | Offline tests with a fake calendar and a fake Claude |

## Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- An Anthropic API key
- A Google Cloud project with the Google Calendar API enabled, a service account with a JSON key, and a
  Google Calendar shared with the service account's email ("Make changes to events")
- A Vapi account
- cloudflared (`brew install cloudflared` on macOS), so Vapi can reach the server on your laptop

## Setup

1. Install the dependencies:

   ```bash
   uv sync
   ```

2. Put your service account key at `credentials/google-service-account.json` (the folder is gitignored).

3. Copy the env file and fill it in:

   ```bash
   cp .env.example .env
   ```

   | Variable | What to put |
   |---|---|
   | `ANTHROPIC_API_KEY` | Your Anthropic API key |
   | `GOOGLE_CALENDAR_ID` | The shared calendar's ID (Google Calendar → Settings → Integrate calendar) |
   | `GOOGLE_SERVICE_ACCOUNT_FILE` | Path to the key file, e.g. `credentials/google-service-account.json` |
   | `CLINIC_TIMEZONE` | The clinic's time zone, e.g. `America/New_York` (defaults to UTC) |

4. Run the server:

   ```bash
   uv run uvicorn app.main:app --port 8000
   ```

   Try a turn without a phone (this calls Claude and your calendar for real):

   ```bash
   curl http://localhost:8000/chat/completions -N -H "Content-Type: application/json" -d '{
     "stream": true,
     "call": {"id": "test-1", "customer": {"number": "+15551234567"}},
     "messages": [{"role": "user", "content": "Hi, what are your hours on Saturday?"}]}'
   ```

5. In a second terminal, open a tunnel and copy the `https://….trycloudflare.com` address it prints:

   ```bash
   cloudflared tunnel --url http://localhost:8000
   ```

6. In Vapi, create an assistant:
   - **Model:** provider "Custom LLM", model `claude-sonnet-5-5`, and the tunnel address as the URL.
     Paste just the address: Vapi adds `/chat/completions` itself.
   - **First message:** `Hi, thanks for calling Bright Smile Dental, this is Sarah. How can I help you today?`
     It must match `GREETING` in `app/agent.py`, because Sarah's prompt says she has already said it.
   - **End call phrases** (Advanced): `Goodbye!`, `Adiós!`, `Tchau!`, `Au revoir!`, `Auf Wiedersehen!`,
     `Ciao!`, `Khuda hafiz!`, `Ma'a salama!`, `Zàijiàn!`, `Alvida!`. These are `GOODBYES` in
     `app/agent.py`; Sarah ends the call with one of them, in the caller's language.
   - Attach a phone number to the assistant and call it.

## Make it your own clinic

- **Hours, appointment types and lengths, address, booking limits:** `app/clinic.py`. `HOURS` maps a
  weekday (Monday = 0) to opening and closing hours. Keep `HOURS_TEXT` in step with it, because that's
  what Sarah says out loud. `MINUTES` sets each appointment type's length and `LABELS` its calendar title.
- **Clinic name, greeting and how Sarah talks:** `GREETING` and `PROMPT` in `app/agent.py`. The prompt
  also lists the appointment types, so update that line if you change `MINUTES`.
- **Vapi:** update the assistant's first message to match the new `GREETING`.
- **Tests:** `tests/` checks Bright Smile Dental's rules, so update them along with the rules.

Calendar events look like `New Patient - Emma Wilson`, with a description that starts `Phone: +1…`.
Sarah finds a caller's appointments by that phone number, so existing events in your calendar need the
same format if you want her to see them as patients' bookings.

## Tests

```bash
uv run pytest
```

These run offline: a fake calendar, a fake Claude client and a frozen clock, with no keys needed. Two
tests that call the real Claude API are skipped by default. To run them (needs `ANTHROPIC_API_KEY`, and
costs a few cents):

```bash
uv run pytest -m live
```

## Rebuild it yourself

Start an empty folder, copy in `SPEC.md` and `CLAUDE.md`, change the clinic in `SPEC.md`, and point
Claude Code at it:

```
Read SPEC.md and build it. Test each step.
```

## Cost

- **Vapi:** my real one-minute test call cost about $0.06 on Vapi (phone platform, speech to text and
  voice). Claude's tokens aren't in that number: they go through your server and bill to Anthropic.
- **Claude:** in the 100-caller text test, Sarah's Claude cost averaged about $0.013 per call.

## Before you use it for real

This is a one-hour build that runs on a laptop. Sessions live in memory, messages go to
`messages.jsonl` in the folder you run it from, and `/chat/completions` has no authentication, so anyone
who has your tunnel address can send it requests that you pay for. Put it on a proper server and lock
the endpoint down before a real clinic depends on it.

## License

MIT, see [LICENSE](LICENSE).
