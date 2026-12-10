"""One error format for every endpoint (see WORKSPLIT.md, "API conventions").

    HTTP status + {"error": {"code": "INSUFFICIENT_BALANCE", "message": "Insufficient balance", "details": {}}}

`message` is plain English the frontend can show as is; `code` is for program logic.
"""

from typing import Any, ClassVar

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    """Raise this (or a subclass) for any expected failure; the handler turns it into the shared format."""

    status: ClassVar[int] = 400
    code: ClassVar[str] = "BAD_REQUEST"
    default_message: ClassVar[str] = "Bad request"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.error_code = code or self.code
        self.status_code = status or self.status
        self.details = details or {}
        super().__init__(self.message)


class Unauthorized(AppError):
    status, code, default_message = 401, "UNAUTHORIZED", "Please log in"


class Forbidden(AppError):
    status, code, default_message = 403, "FORBIDDEN", "You do not have permission to do this"


class NotFound(AppError):
    status, code, default_message = 404, "NOT_FOUND", "Not found"


class Conflict(AppError):
    status, code, default_message = 409, "CONFLICT", "This action conflicts with the current state"


class RateLimited(AppError):
    status, code, default_message = 429, "RATE_LIMITED", "Too many requests, please slow down"


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


_HTTP_CODES = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 429: "RATE_LIMITED",
}


def _first_error_message(errors: list[dict[str, Any]], skip: tuple[str, ...] = ()) -> str:
    first = errors[0] if errors else {}
    field = ".".join(str(p) for p in first.get("loc", ()) if p not in skip)
    msg = first.get("msg", "Invalid request")
    return f"{field}: {msg}" if field else msg


def invalid(exc: ValidationError) -> AppError:
    """Turn a Pydantic error raised inside a service into the same 422 a bad request body gets."""
    errors = jsonable_encoder(exc.errors(include_url=False, include_context=False))
    return AppError(_first_error_message(errors), code="VALIDATION_ERROR", status=422, details={"errors": errors})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(error_body(exc.error_code, exc.message, exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = jsonable_encoder(exc.errors())
        message = _first_error_message(errors, skip=("body", "query", "path", "header"))
        return JSONResponse(error_body("VALIDATION_ERROR", message, {"errors": errors}), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(
            error_body(_HTTP_CODES.get(exc.status_code, "HTTP_ERROR"), message),
            status_code=exc.status_code,
            headers=exc.headers,
        )
