"""Prompt templates: one file per gateway task, `ai/prompts/<task>.md`.

Templates use `str.format` placeholders (`{name}`; literal braces are doubled). Every template asks for JSON only,
forbids inventing numbers (engines compute, agents explain) and enforces the honest-wording rules.
Variables are PII-masked and non-strings are JSON-encoded by `render`.
"""
import json
from functools import lru_cache
from pathlib import Path

from ..pii import mask_any

DIR = Path(__file__).parent


@lru_cache
def load(task: str) -> str:
    return (DIR / f"{task}.md").read_text(encoding="utf-8")


def available() -> list[str]:
    return sorted(p.stem for p in DIR.glob("*.md"))


def render(task: str, **variables) -> str:
    safe = {k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
            for k, v in mask_any(variables).items()}
    return load(task).format(**safe)
