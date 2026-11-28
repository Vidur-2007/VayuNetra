"""slowapi limiter applied to every route through SlowAPIMiddleware (limit from settings.rate_limit).
429s use the ApiError envelope (core/errors.py)."""
from slowapi import Limiter
from slowapi.util import get_remote_address

from .config import get_settings

limiter = Limiter(key_func=get_remote_address, default_limits=[get_settings().rate_limit])
