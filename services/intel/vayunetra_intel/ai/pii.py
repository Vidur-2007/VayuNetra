"""PII masking before any LLM call (Part B rules): phone numbers, emails, Aadhaar, PAN, vehicle plates.

Deterministic and fast; the gateway also applies it to every rendered prompt as a last line of defence.
"""
import re
from typing import Any

_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[EMAIL]"),
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[AADHAAR]"),
    # Indian mobiles: +91 / 0 prefix optional, "98480 22338", "98480-22338", "9848022338"
    (re.compile(r"(?:(?:\+|00)91[\s-]?|\b0)?\b[6-9]\d{4}[\s-]?\d{5}\b"), "[PHONE]"),
    # landlines like 040-23456789 / 040 2345 6789
    (re.compile(r"\b0\d{2,4}[\s-]\d{3,4}[\s-]?\d{4}\b"), "[PHONE]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN]"),
    (re.compile(r"\b[A-Z]{2}[\s-]?\d{1,2}[\s-]?[A-Z]{1,3}[\s-]?\d{4}\b"), "[PLATE]"),
]


def mask_pii(text: str | None) -> str:
    out = text or ""
    for rx, token in _PATTERNS:
        out = rx.sub(token, out)
    return out


def mask_any(value: Any) -> Any:
    """Recursively mask every string inside dicts/lists (used on prompt variables)."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {k: mask_any(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_any(v) for v in value]
    return value
