"""Additive dev endpoint for Part B's PORTS_MODE=http (logged in docs/contract-notes/A.md):

  GET  /api/ports            -> [{name, params, live}]   which §9.2 functions are implemented
  POST /api/ports/{name}     body = keyword arguments    -> the function's return value as JSON

It calls engines/ports_impl.py directly, so http mode returns exactly what inproc mode will after integration.
Errors: unknown function or id -> 404 not_found; bad arguments -> 422 validation_error; not built -> 501.
"""
import inspect
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body

from ..core import clock
from ..core.errors import ApiException, not_found
from ..engines import ports_impl
from .stream import jsonable

router = APIRouter(prefix="/api/ports", tags=["ports (dev)"])
FUNCS = {f.__name__: f for f in ports_impl.PORT_FUNCTIONS}
PENDING = {"weather_normalised"}


@router.get("")
def list_ports() -> list[dict]:
    return [{"name": n, "params": list(inspect.signature(f).parameters), "live": n not in PENDING} for n, f in FUNCS.items()]


@router.post("/{name}")
def call_port(name: str, kwargs: dict[str, Any] = Body(default_factory=dict)) -> Any:
    fn = FUNCS.get(name)
    if fn is None:
        raise not_found(f"port function {name!r}", {"available": sorted(FUNCS)})
    params = inspect.signature(fn).parameters
    missing = [p for p in params if p not in kwargs]
    extra = [k for k in kwargs if k not in params]
    if missing or extra:
        raise ApiException(422, "validation_error", f"{name} takes {list(params)}", {"missing": missing, "unexpected": extra})
    if "at" in kwargs and isinstance(kwargs["at"], str):
        try:
            kwargs["at"] = clock.parse(kwargs["at"])
        except ValueError as e:
            raise ApiException(422, "validation_error", "at must be an ISO 8601 datetime") from e
    try:
        out = fn(**kwargs)
    except LookupError as e:
        raise not_found(str(e).strip("'\"")) from e
    except (TypeError, ValueError) as e:
        raise ApiException(422, "validation_error", str(e)) from e
    if isinstance(out, datetime):
        return {"now": clock.iso(out)}
    return jsonable(out)
