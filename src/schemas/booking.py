from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from src.schemas.common import (
    BookingID,
    PaginationSchema,
    ResourceID,
    UserID,
    format_office_dt,
)


class CreateBookingRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    resource_id: ResourceID = Field(
        ge=1,
        description="Идентификатор переговорки",
        examples=[1],
    )
    starts_at: datetime = Field(
        description="Время начала брони (включительно, кратно 15 минутам)",
    )
    ends_at: datetime = Field(
        description="Время окончания брони (исключительно, кратно 15 минутам)",
    )
    comment: str | None = Field(
        default=None,
        max_length=500,
        description="Необязательный комментарий к брони",
        examples=["Ретро спринта"],
    )


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: BookingID = Field(ge=1, description="Идентификатор брони")
    resource_id: ResourceID = Field(ge=1, description="Идентификатор переговорки")
    user_id: UserID = Field(ge=1, description="Идентификатор владельца брони")
    starts_at: datetime = Field(description="Время начала брони")
    ends_at: datetime = Field(description="Время окончания брони")
    status: Literal["pending", "confirmed", "cancelled"] = Field(
        description="Статус брони",
    )
    comment: str | None = Field(
        default=None,
        max_length=500,
        description="Комментарий к брони",
    )
    created_at: datetime = Field(description="Дата и время создания брони")
    calendar_data_stale: bool = Field(
        default=False,
        description="True, если производственный календарь был недоступен при создании",
    )

    @field_validator("status", mode="before")
    @classmethod
    def map_internal_status(cls, value: str) -> str:
        # Внутри БД завершённые брони хранятся как finished, а внешний контракт ядра знает pending/confirmed/cancelled.
        if value == "finished":
            return "confirmed"
        return value

    @field_serializer("starts_at", "ends_at", "created_at")
    def serialize_dt(self, value: datetime) -> str:
        return format_office_dt(value)


class BookingListResponse(BaseModel):
    data: list[BookingResponse] = Field(description="Страница списка броней")
    pagination: PaginationSchema = Field(description="Метаданные пагинации")
