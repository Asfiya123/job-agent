# from dotenv import load_dotenv
# from google import genai

# load_dotenv()

# MODEL = "gemini-3.5-flash-lite"
# client = genai.Client()

import os
from contextvars import ContextVar
from functools import lru_cache

from dotenv import load_dotenv
from google import genai

load_dotenv()

MODEL = "gemini-3.5-flash-lite"

# The API key of the current visitor's session (set by app.py on every run)
current_key = ContextVar("current_key", default=None)


@lru_cache(maxsize=32)
def _make_client(key: str):
    return genai.Client(api_key=key)


def _get_client():
    key = current_key.get() or os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("No Gemini API key provided.")
    return _make_client(key)


class _ClientProxy:
    """Behaves like a Gemini client, but uses the key of whoever is using the app."""

    @property
    def models(self):
        return _get_client().models


client = _ClientProxy()