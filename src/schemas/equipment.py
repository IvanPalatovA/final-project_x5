from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from src.schemas.common import (
    EquipmentID,
    PaginationSchema,
    ResourceID,
    format_office_dt,
)
from src.schemas.resource import ResourceResponse


class CreateEquipmentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    code: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9_-]+$",
        description="Уникальный машинный код оборудования",
        examples=["projector"],
    )
    name: str = Field(
        min_length=1,
        max_length=120,
        description="Человекочитаемое название оборудования",
        examples=["Проектор 4K"],
    )


class EquipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: EquipmentID = Field(ge=1, description="Идентификатор типа оборудования")
    code: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9_-]+$",
        description="Машинный код оборудования",
    )
    name: str = Field(
        min_length=1,
        max_length=120,
        description="Название оборудования",
    )
    created_at: datetime = Field(description="Дата и время создания записи")

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return format_office_dt(value)


class EquipmentListResponse(BaseModel):
    data: list[EquipmentResponse] = Field(description="Страница справочника оборудования")
    pagination: PaginationSchema = Field(description="Метаданные пагинации")


class AssignEquipmentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    equipment_id: EquipmentID = Field(
        ge=1,
        description="Идентификатор типа оборудования",
        examples=[1],
    )
    quantity: int = Field(
        default=1,
        ge=1,
        le=100,
        description="Количество единиц оборудования в переговорке",
        examples=[1],
    )


class ResourceEquipmentResponse(BaseModel):
    id: int = Field(ge=1, description="Идентификатор привязки оборудования")
    resource_id: ResourceID = Field(ge=1, description="Идентификатор переговорки")
    equipment_id: EquipmentID = Field(ge=1, description="Идентификатор типа оборудования")
    code: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9_-]+$",
        description="Машинный код оборудования",
    )
    name: str = Field(
        min_length=1,
        max_length=120,
        description="Название оборудования",
    )
    quantity: int = Field(ge=1, le=100, description="Количество единиц оборудования")
    created_at: datetime = Field(description="Дата и время привязки оборудования")

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return format_office_dt(value)


class ResourceWithEquipmentResponse(BaseModel):
    resource: ResourceResponse = Field(description="Данные переговорки")
    equipment: list[ResourceEquipmentResponse] = Field(
        default_factory=list,
        description="Список установленного в переговорке оборудования",
    )


class ResourceWithEquipmentListResponse(BaseModel):
    data: list[ResourceWithEquipmentResponse] = Field(
        description="Страница переговорок с привязанным оборудованием",
    )
    pagination: PaginationSchema = Field(description="Метаданные пагинации")
