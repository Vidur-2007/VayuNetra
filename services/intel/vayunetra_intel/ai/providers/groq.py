"""Groq free tier (OpenAI-compatible chat completions, json_object mode, open-weight models). Text only."""
import httpx

from ...config import get_settings
from .errors import ProviderError, raise_for

URL = "https://api.groq.com/openai/v1/chat/completions"


def call(model: str, prompt: str, timeout: float) -> str:
    s = get_settings()
    r = httpx.post(URL, timeout=timeout, headers={"Authorization": f"Bearer {s.groq_api_key}"},
                   json={"model": model, "temperature": 0.2, "response_format": {"type": "json_object"},
                         "messages": [{"role": "system", "content": "Respond with JSON only."},
                                      {"role": "user", "content": prompt}]})
    raise_for(r)
    try:
        return r.json()["choices"][0]["message"]["content"]
    except Exception:
        raise ProviderError("empty_response", False)
