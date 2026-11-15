"""Common error format: every failure is `{"error": {"code": str, "message": str}}`."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

_CODES_BY_STATUS = {
    400: "bad_request",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
}


class AppError(Exception):
    """An expected failure that maps to an HTTP status and a stable error code."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class NotFoundError(AppError):
    """The requested record does not exist."""

    def __init__(self, message: str) -> None:
        super().__init__("not_found", message, status_code=404)


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Build a response in the common error shape."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


async def _handle_app_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(exc.status_code, exc.code, exc.message)


async def _handle_http_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = _CODES_BY_STATUS.get(exc.status_code, "http_error")
    return error_response(exc.status_code, code, str(exc.detail))


async def _handle_validation_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    first = exc.errors()[0]
    location = ".".join(str(part) for part in first["loc"])
    return error_response(422, "validation_error", f"{location}: {first['msg']}")


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # The detail goes to the log only, so internals never leak to clients.
    logger.error("unhandled error", exc_info=exc, extra={"path": request.url.path})
    return error_response(500, "internal_error", "Unexpected server error. Check the backend log.")


def register_error_handlers(app: FastAPI) -> None:
    """Attach the handlers that convert every failure to the common shape."""
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
