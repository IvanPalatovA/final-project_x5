from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


@dataclass
class ErrorDetailItem:
    field: str
    issue: str
    message: str


class DomainError(Exception):
    """Базовое доменное исключение без привязки к HTTP-транспорту."""

    default_code = "DOMAIN_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: list[ErrorDetailItem] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code or self.default_code
        self.message = message
        self.details = details or []


class AuthenticationError(DomainError):
    default_code = "UNAUTHORIZED"


class ForbiddenError(DomainError):
    default_code = "FORBIDDEN"


class NotFoundError(DomainError):
    default_code = "NOT_FOUND"


class BadRequestError(DomainError):
    default_code = "INVALID_REQUEST"


class ValidationDomainError(DomainError):
    default_code = "VALIDATION_ERROR"


class NonWorkingDayError(ValidationDomainError):
    default_code = "NON_WORKING_DAY"


class ConflictError(DomainError):
    default_code = "CONFLICT"


class SlotTakenError(ConflictError):
    default_code = "SLOT_TAKEN"


class ResourceInactiveError(ConflictError):
    default_code = "RESOURCE_INACTIVE"


class BookingLimitReachedError(ConflictError):
    default_code = "BOOKING_LIMIT_REACHED"


class IdempotencyMismatchError(ConflictError):
    default_code = "IDEMPOTENCY_MISMATCH"


class InvalidStateError(ConflictError):
    default_code = "INVALID_STATE"


class EquipmentInUseError(ConflictError):
    default_code = "EQUIPMENT_IN_USE"


class EquipmentAlreadyAssignedError(ConflictError):
    default_code = "EQUIPMENT_ALREADY_ASSIGNED"


class EquipmentAlreadyExistsError(ConflictError):
    default_code = "EQUIPMENT_ALREADY_EXISTS"


class ResourceAlreadyExistsError(ConflictError):
    default_code = "RESOURCE_ALREADY_EXISTS"


DOMAIN_STATUS_MAP: dict[type[DomainError], int] = {
    BadRequestError: status.HTTP_400_BAD_REQUEST,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    ForbiddenError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    ValidationDomainError: status.HTTP_422_UNPROCESSABLE_ENTITY,
}


def _resolve_status_code(exc: DomainError) -> int:
    for exc_type in type(exc).__mro__:
        if exc_type in DOMAIN_STATUS_MAP:
            return DOMAIN_STATUS_MAP[exc_type]  # type: ignore[index]
    return status.HTTP_400_BAD_REQUEST


def register_exception_handlers(app: FastAPI) -> None:
    """Единый маппер доменных исключений и ошибок валидации в ErrorResponse."""
    from src.schemas.common import ErrorDetailSchema, ErrorResponse

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=_resolve_status_code(exc),
            content=ErrorResponse.from_domain_error(
                exc, request.headers.get("X-Request-ID")
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            ErrorDetailSchema(
                field=".".join(
                    str(p)
                    for p in err.get("loc", ())
                    if p not in ("body", "query", "header", "path")
                ),
                issue="required"
                if "missing" in str(err.get("type", ""))
                else str(err.get("type", "validation")),
                message=str(err.get("msg", "Некорректное значение")),
            )
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse.build(
                code="VALIDATION_ERROR",
                message="Некорректные данные запроса",
                details=details,
                request_id=request.headers.get("X-Request-ID"),
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_map = {
            400: "INVALID_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            422: "VALIDATION_ERROR",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse.build(
                code=code_map.get(exc.status_code, "HTTP_ERROR"),
                message=str(exc.detail) if exc.detail else "Ошибка запроса",
                request_id=request.headers.get("X-Request-ID"),
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error", exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse.build(
                code="INTERNAL_ERROR",
                message="Внутренняя ошибка сервера",
                request_id=request.headers.get("X-Request-ID"),
            ),
        )
