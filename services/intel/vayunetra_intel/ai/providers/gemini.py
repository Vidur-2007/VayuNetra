"""Gemini free tier (REST generateContent, JSON mime type, inline images for vision)."""
import base64

import httpx

from ...config import get_settings
from .errors import ProviderError, raise_for

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def call(model: str, prompt: str, images: list[tuple[bytes, str]] | None, timeout: float) -> str:
    s = get_settings()
    parts = [{"text": prompt}] + [
        {"inline_data": {"mime_type": mt, "data": base64.b64encode(b).decode()}} for b, mt in (images or [])
    ]
    r = httpx.post(URL.format(model=model), timeout=timeout,
                   headers={"x-goog-api-key": s.gemini_api_key},   # header, never the URL: URLs get logged
                   json={"contents": [{"role": "user", "parts": parts}],
                         "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
    raise_for(r)
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        raise ProviderError("empty_response", False)
