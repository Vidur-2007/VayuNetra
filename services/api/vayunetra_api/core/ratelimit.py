"""slowapi limiter applied to every route through SlowAPIMiddleware (limit from settings.rate_limit).
429s use the ApiError envelope (core/errors.py).

Serverless (Vercel): the connection comes from the platform's proxy, so the visitor is identified by the address
Vercel puts in X-Real-IP / X-Forwarded-For (Vercel overwrites these, so clients cannot spoof them). Elsewhere the
socket address is used, as before."""
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from .config import get_settings


def client_key(request: Request) -> str:
    if get_settings().serverless:
        ip = request.headers.get("x-real-ip") or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if ip:
            return ip
    return get_remote_address(request)


limiter = Limiter(key_func=client_key, default_limits=[get_settings().rate_limit])
