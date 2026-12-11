from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str = "app_error",
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}


class NotFoundError(AppError):
    def __init__(self, message: str = "Not found.", *, error_code: str = "not_found", **kw) -> None:
        super().__init__(message, status_code=404, error_code=error_code, **kw)


class ConflictError(AppError):
    def __init__(self, message: str = "Conflict.", *, error_code: str = "conflict", **kw) -> None:
        super().__init__(message, status_code=409, error_code=error_code, **kw)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Forbidden.", *, error_code: str = "forbidden", **kw) -> None:
        super().__init__(message, status_code=403, error_code=error_code, **kw)


class UnauthorizedError(AppError):
    def __init__(
        self, message: str = "Unauthorized.", *, error_code: str = "unauthorized", **kw
    ) -> None:
        super().__init__(message, status_code=401, error_code=error_code, **kw)


class ValidationError(AppError):
    def __init__(
        self, message: str = "Validation failed.", *, error_code: str = "validation", **kw
    ) -> None:
        super().__init__(message, status_code=422, error_code=error_code, **kw)


class RejectedReportError(AppError):
    """Duplicate, late, or dead-worker status report."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "report_rejected",
        details: dict | None = None,
    ) -> None:
        super().__init__(message, status_code=409, error_code=error_code, details=details)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )
