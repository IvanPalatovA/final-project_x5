from __future__ import annotations

import datetime as dt
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from src.schemas.common import PaginationSchema, ResourceID, format_office_dt


class CreateResourceRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: str = Field(
        min_length=1,
        max_length=120,
        description="Название переговорной комнаты",
        examples=["Переговорка 1"],
    )
    capacity: int = Field(
        ge=1,
        le=500,
        description="Вместимость переговорки (количество мест)",
        examples=[8],
    )
    is_active: bool = Field(
        default=True,
        description="Признак активности переговорки (доступна ли для бронирования)",
    )


class ResourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: ResourceID = Field(ge=1, description="Идентификатор переговорки")
    name: str = Field(min_length=1, max_length=120, description="Название переговорки")
    capacity: int = Field(ge=1, le=500, description="Вместимость переговорки")
    is_active: bool = Field(description="Признак активности переговорки")
    created_at: datetime = Field(description="Дата и время создания переговорки")

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return format_office_dt(value)


class ResourceListResponse(BaseModel):
    data: list[ResourceResponse] = Field(description="Страница списка переговорок")
    pagination: PaginationSchema = Field(description="Метаданные пагинации")


class AvailabilitySlotResponse(BaseModel):
    starts_at: datetime = Field(description="Начало свободного интервала")
    ends_at: datetime = Field(description="Окончание свободного интервала")

    @field_serializer("starts_at", "ends_at")
    def serialize_dt(self, value: datetime) -> str:
        return format_office_dt(value)


class AvailabilityResponse(BaseModel):
    resource_id: ResourceID = Field(ge=1, description="Идентификатор переговорки")
    date: dt.date = Field(description="Дата, на которую рассчитана доступность")
    slots: list[AvailabilitySlotResponse] = Field(
        default_factory=list,
        description="Список свободных интервалов в пределах даты",
    )
