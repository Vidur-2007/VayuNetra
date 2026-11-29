"""ApiError envelope for every failure (master §7.3): {"error": {"code", "message", "detail"?}}."""
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("vayunetra")

_HTTP_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
               405: "method_not_allowed", 409: "conflict", 429: "rate_limited", 501: "not_implemented"}


class ApiException(Exception):
    def __init__(self, status: int, code: str, message: str, detail: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.detail = status, code, message, detail


def not_found(what: str, detail: Any = None) -> ApiException:
    return ApiException(404, "not_found", f"{what} not found", detail)


def bad_request(message: str, detail: Any = None) -> ApiException:
    return ApiException(400, "bad_request", message, detail)


def body(code: str, message: str, detail: Any = None) -> dict:
    e: dict[str, Any] = {"code": code, "message": message}
    if detail is not None:
        e["detail"] = detail
    return {"error": e}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiException)
    async def _api(_: Request, e: ApiException):
        return JSONResponse(body(e.code, e.message, e.detail), status_code=e.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException):
        return JSONResponse(body(_HTTP_CODES.get(e.status_code, "http_error"), str(e.detail)), status_code=e.status_code)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, e: RequestValidationError):
        detail = [{"loc": list(x.get("loc", [])), "msg": x.get("msg")} for x in e.errors()]
        return JSONResponse(body("validation_error", "Request validation failed", detail), status_code=422)

    @app.exception_handler(RateLimitExceeded)
    async def _rl(_: Request, e: RateLimitExceeded):
        return JSONResponse(body("rate_limited", "Too many requests. Please wait a minute and try again.", str(e.detail)),
                            status_code=429)

    @app.exception_handler(NotImplementedError)
    async def _ni(_: Request, e: NotImplementedError):
        return JSONResponse(body("not_implemented", str(e) or "Not implemented yet"), status_code=501)

    @app.exception_handler(Exception)
    async def _any(_: Request, e: Exception):
        log.exception("unhandled error: %s", type(e).__name__)
        return JSONResponse(body("internal_error", "Something went wrong. Please try again."), status_code=500)
