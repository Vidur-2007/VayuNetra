"""Parse the master spec so tests compare the code with the source of truth, not with a copy of it."""
import re
from functools import lru_cache

from vayunetra_api.core.config import REPO_DIR

SPEC = REPO_DIR / "docs" / "specs" / "00-MASTER-SPEC.md"


@lru_cache(maxsize=1)
def text() -> str:
    return SPEC.read_text(encoding="utf-8")


def _section(start: str, end: str) -> str:
    t = text()
    i = t.index(start)
    return t[i:t.index(end, i + len(start))]


def _split_top_level(body: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch in "{<(":
            depth += 1
        elif ch in "}>)":
            depth -= 1
        if ch == ";" and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


@lru_cache(maxsize=1)
def interfaces() -> dict[str, dict[str, bool]]:
    """{interface: {field: optional}} from every ```ts block in §7."""
    out: dict[str, dict[str, bool]] = {}
    for block in re.findall(r"```ts\n(.*?)```", _section("## 7. Shared contract", "## 8. API"), re.S):
        for m in re.finditer(r"interface (\w+) \{", block):
            i, depth = m.end(), 1
            j = i
            while depth:
                depth += {"{": 1, "}": -1}.get(block[j], 0)
                j += 1
            body = block[i:j - 1]
            body = re.sub(r"//[^\n]*", "", body)
            fields = {}
            for part in _split_top_level(body):
                fm = re.match(r"(\w+)(\?)?\s*:", part)
                if fm:
                    fields[fm.group(1)] = bool(fm.group(2))
            out[m.group(1)] = fields
    return out


@lru_cache(maxsize=1)
def data_api_routes() -> set[tuple[str, str]]:
    """{(METHOD, path)} from the §8.1 table, query strings removed."""
    sec = _section("### 8.1 A", "### 8.2 B")
    routes = set()
    for method, path in re.findall(r"^\| (GET|POST|PUT|PATCH|DELETE) \| `([^`]+)`", sec, re.M):
        routes.add((method, path.split("?")[0].strip()))
    return routes


@lru_cache(maxsize=1)
def port_signatures() -> dict[str, list[str]]:
    """{function: [param names]} from the §9.2 python block."""
    sec = _section("### 9.2 Port functions", "## 10.")
    block = re.search(r"```python\n(.*?)```", sec, re.S).group(1)
    out = {}
    for name, params in re.findall(r"^(\w+)\((.*?)\)\s*->", block, re.M):
        out[name] = [p.split(":")[0].strip() for p in params.split(",") if p.strip()]
    return out
