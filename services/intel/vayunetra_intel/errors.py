"""ApiError envelope (master §7.3): {"error": {"code", "message", "detail?"}} for every failure.

`install(app)` is used by dev_app; after integration A's app installs its own handlers, and `ApiException`
still carries the right status/code because it subclasses HTTPException.
"""
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("vayunetra.intel")

_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
          405: "method_not_allowed", 409: "conflict", 422: "validation_error", 429: "rate_limited",
          501: "not_implemented", 503: "unavailable"}


class ApiException(HTTPException):
    def __init__(self, status: int, code: str, message: str, detail=None):
        super().__init__(status_code=status, detail=message)
        self.code, self.message, self.extra = code, message, detail


def err(status: int, code: str, message: str, detail=None) -> ApiException:
    return ApiException(status, code, message, detail)


def not_found(what: str, id_: str) -> ApiException:
    return ApiException(404, "not_found", f"{what} {id_} not found")


def body(code: str, message: str, detail=None) -> dict:
    e = {"code": code, "message": message}
    if detail is not None:
        e["detail"] = detail
    return {"error": e}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiException)
    async def _api(_: Request, e: ApiException):
        return JSONResponse(body(e.code, e.message, e.extra), status_code=e.status_code)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException):
        return JSONResponse(body(_CODES.get(e.status_code, "http_error"), str(e.detail)), status_code=e.status_code)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, e: RequestValidationError):
        detail = [{"loc": list(x.get("loc", [])), "msg": x.get("msg")} for x in e.errors()]
        return JSONResponse(body("validation_error", "Request validation failed", detail), status_code=422)

    @app.exception_handler(Exception)
    async def _any(_: Request, e: Exception):
        log.exception("unhandled error: %s", type(e).__name__)
        return JSONResponse(body("internal_error", "Something went wrong. Please try again."), status_code=500)
