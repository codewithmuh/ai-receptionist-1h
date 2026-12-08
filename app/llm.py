"""The only place the Anthropic client is created, so tests can swap in a fake."""

import anthropic

MODEL = "claude-sonnet-5-5"

_client = None


def get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    return _client
