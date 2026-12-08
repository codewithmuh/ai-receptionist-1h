# Project instructions

This project is built live on camera. Viewers read the code and the terminal on screen.

- **Never read, print, cat, grep or echo `.env`**, and never put a key or secret in any file or command.
  The app loads `.env` itself with python-dotenv. Files in `credentials/` are secret too.
- **Use `uv`** for everything: `uv add <pkg>`, `uv run pytest`, `uv run uvicorn app.main:app --port 8000`.
  No pip, no manual virtualenvs.
- **Keep the code small and readable**: short files, short functions, plain names, a one-line comment
  where a rule comes from. No clever abstractions.
- **Run the tests before saying something works** (`uv run pytest`). Say what passed.
- The spec is `SPEC.md`. Build what it says; if something in it is unclear, pick the simplest option and say so.
- Don't call real Google Calendar or Vapi from tests. Don't deploy anything.
