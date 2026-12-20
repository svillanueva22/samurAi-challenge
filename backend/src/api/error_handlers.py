import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.shared.exceptions import (
    AppError,
    ConflictError,
    ExternalAPIError,
    InvalidExternalResponseError,
    NotFoundError,
)

logger = logging.getLogger(__name__)

_STATUS_BY_ERROR: dict[type[AppError], int] = {
    NotFoundError: 404,
    ConflictError: 409,
    ExternalAPIError: 502,
    InvalidExternalResponseError: 502,
}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        status_code = next(
            (status for error, status in _STATUS_BY_ERROR.items() if isinstance(exc, error)),
            500,
        )
        if status_code >= 500:
            logger.error("%s %s -> %s: %s", request.method, request.url.path, status_code, exc)
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})
