"""The error shape every non-2xx response uses:

{ "error": { "code": "...", "message": "English text for logs", "retryable": false } }
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("gymbro")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable


def invalid_request(message: str) -> ApiError:
    return ApiError(400, "invalid_request", message)


def unauthorized(message: str = "Token missing or unknown") -> ApiError:
    return ApiError(401, "unauthorized", message)


def not_found(message: str = "Not found") -> ApiError:
    return ApiError(404, "not_found", message)


def wrong_state_error(message: str) -> ApiError:
    return ApiError(409, "wrong_state", message)


def daily_limit(message: str = "AI limit for the day is reached") -> ApiError:
    return ApiError(429, "daily_limit", message)


class AiUnavailable(ApiError):
    """Sarvam failed or timed out, after the one retry."""

    def __init__(self, message: str = "Sarvam failed or timed out") -> None:
        super().__init__(503, "ai_unavailable", message, retryable=True)


def error_response(
    status: int,
    code: str,
    message: str,
    retryable: bool = False,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "retryable": retryable}},
        headers=headers,
    )


def _describe_validation(exc: RequestValidationError) -> str:
    parts = []
    for err in exc.errors()[:3]:
        loc = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
        parts.append(f"{loc or 'body'}: {err.get('msg', 'invalid')}")
    return "; ".join(parts) or "Invalid request"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.retryable)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(400, "invalid_request", _describe_validation(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(404, "not_found", "Not found")
        if exc.status_code == 401:
            return error_response(401, "unauthorized", "Token missing or unknown")
        return error_response(exc.status_code, "invalid_request", str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled error")
        return error_response(500, "internal_error", "Unexpected server error", retryable=True)
