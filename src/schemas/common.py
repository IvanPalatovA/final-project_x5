from __future__ import annotations

from datetime import datetime
from typing import Literal, TypeAlias
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from src.config import settings
from src.exceptions import DomainError

UserID: TypeAlias = int
ResourceID: TypeAlias = int
BookingID: TypeAlias = int
EquipmentID: TypeAlias = int


def format_office_dt(value: datetime) -> str:
    """Сериализует дату и время в часовой пояс офиса из настроек."""
    office_tz = ZoneInfo(settings.office_timezone)
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("UTC"))
    return value.astimezone(office_tz).isoformat()


class PaginationParams(BaseModel):
    """Параметры пагинации для query-запросов."""

    limit: int = Field(
        default=20,
        ge=1,
        description="Размер страницы (значения больше 100 ограничиваются на уровне сервиса)",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Количество пропускаемых записей",
    )


class PaginationSchema(BaseModel):
    total: int = Field(ge=0, description="Общее число записей, подходящих под фильтр")
    limit: int = Field(ge=1, le=100, description="Размер страницы (ограничен максимумом 100)")
    offset: int = Field(ge=0, description="Количество пропущенных записей")
    has_more: bool = Field(description="Есть ли следующая страница выборки")


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(
        default="ok",
        description="Статус работоспособности сервиса",
    )


class ErrorDetailSchema(BaseModel):
    field: str = Field(
        min_length=0,
        max_length=256,
        description="Путь к проблемному полю запроса (или пустая строка для ошибки уровня ресурса)",
    )
    issue: str = Field(
        min_length=1,
        max_length=64,
        description="Машинный код правила валидации",
        examples=["required", "minimum", "maximum", "format", "enum", "business_rule"],
    )
    message: str = Field(
        min_length=1,
        max_length=500,
        description="Человекочитаемое пояснение ошибки для поля",
    )


class ErrorBodySchema(BaseModel):
    code: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Z0-9_]+$",
        description="Стабильный машинный код ошибки",
    )
    message: str = Field(
        min_length=1,
        max_length=1000,
        description="Общее описание ошибки",
    )
    details: list[ErrorDetailSchema] = Field(
        default_factory=list,
        description="Детализация ошибок по полям",
    )
    request_id: str = Field(
        min_length=1,
        max_length=128,
        description="Идентификатор HTTP-запроса для трассировки",
    )


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ErrorBodySchema = Field(description="Структурированная информация об ошибке")

    @classmethod
    def build(
        cls,
        code: str,
        message: str,
        details: list[ErrorDetailSchema] | None = None,
        request_id: str | None = None,
    ) -> dict[str, object]:
        return cls(
            error=ErrorBodySchema(
                code=code,
                message=message,
                details=details or [],
                request_id=request_id or f"req_{uuid4().hex[:12]}",
            )
        ).model_dump()

    @classmethod
    def from_domain_error(
        cls,
        exc: DomainError,
        request_id: str | None = None,
    ) -> dict[str, object]:
        details = [
            ErrorDetailSchema(field=d.field, issue=d.issue, message=d.message)
            for d in exc.details
        ]
        return cls.build(
            code=exc.code,
            message=exc.message,
            details=details,
            request_id=request_id,
        )


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    400: {
        "model": ErrorResponse,
        "description": "Запрос не разобрать или параметр недопустим",
    },
    401: {
        "model": ErrorResponse,
        "description": "Токен отсутствует или недействителен",
    },
    403: {
        "model": ErrorResponse,
        "description": "Аутентификация пройдена, прав на операцию нет",
    },
    404: {
        "model": ErrorResponse,
        "description": "Ресурс по идентификатору не найден",
    },
    409: {
        "model": ErrorResponse,
        "description": "Запрос понятен, но текущее состояние системы не позволяет его выполнить.",
    },
    422: {
        "model": ErrorResponse,
        "description": "Тело запроса синтаксически корректно, но значения не проходят правила.",
    },
}


def api_responses(*codes: int) -> dict[int | str, dict[str, object]]:
    """Возвращает словарь ответов об ошибках для декораторов FastAPI."""
    return {code: ERROR_RESPONSES[code] for code in codes}
