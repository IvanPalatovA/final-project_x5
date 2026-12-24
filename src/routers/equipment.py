from __future__ import annotations

from fastapi import APIRouter, Path, Query, Response, status

from src.dependencies import CurrentUserDep, EquipmentServiceDep, PaginationDep
from src.schemas.common import EquipmentID, ResourceID, api_responses
from src.schemas.equipment import (
    AssignEquipmentRequest,
    CreateEquipmentRequest,
    EquipmentListResponse,
    EquipmentResponse,
    ResourceEquipmentResponse,
    ResourceWithEquipmentListResponse,
)

router = APIRouter(tags=["equipment"])


@router.get(
    "/equipment",
    response_model=EquipmentListResponse,
    operation_id="listEquipment",
    summary="Список типов оборудования",
    response_description="Страница справочника оборудования",
    responses=api_responses(401, 422),
)
async def list_equipment(
    pagination: PaginationDep,
    _current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> EquipmentListResponse:
    return await service.list_equipment(
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "/equipment",
    response_model=EquipmentResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createEquipment",
    summary="Создать тип оборудования",
    description="Доступно только пользователю с ролью admin.",
    response_description="Оборудование создано",
    responses=api_responses(401, 403, 409, 422),
)
async def create_equipment(
    payload: CreateEquipmentRequest,
    response: Response,
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> EquipmentResponse:
    created = await service.create_equipment(current_user=current_user, data=payload)
    response.headers["Location"] = f"/api/v1/equipment/{created.id}"
    return created


@router.delete(
    "/equipment/{equipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteEquipment",
    summary="Удалить тип оборудования",
    description=(
        "Доступно только пользователю с ролью admin.\n"
        "Возвращает 409 EQUIPMENT_IN_USE, если оборудование привязано к переговорке "
        "с активными будущими бронями."
    ),
    response_description="Оборудование удалено",
    responses=api_responses(401, 403, 404, 409, 422),
)
async def delete_equipment(
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    equipment_id: EquipmentID = Path(..., ge=1, description="Идентификатор оборудования"),
) -> Response:
    await service.delete_equipment(current_user=current_user, equipment_id=equipment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/equipment/resources",
    response_model=ResourceWithEquipmentListResponse,
    operation_id="filterResourcesByEquipment",
    summary="Фильтр переговорок по оборудованию",
    description=(
        "Возвращает переговорки, оснащённые всеми указанными кодами оборудования, "
        "вместе со списком их оборудования."
    ),
    response_description="Страница переговорок с оборудованием",
    responses=api_responses(401, 422),
)
async def filter_resources_by_equipment(
    pagination: PaginationDep,
    _current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    code: list[str] = Query(
        default=[],
        description="Коды оборудования (требуется наличие всех указанных).",
    ),
    is_active: bool | None = Query(
        default=None, description="Фильтр по признаку активности переговорки."
    ),
    min_capacity: int | None = Query(
        default=None, ge=1, description="Минимальная вместимость переговорки."
    ),
) -> ResourceWithEquipmentListResponse:
    return await service.filter_resources(
        codes=code,
        is_active=is_active,
        min_capacity=min_capacity,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/resources/{resource_id}/equipment",
    response_model=list[ResourceEquipmentResponse],
    operation_id="listResourceEquipment",
    summary="Список оборудования переговорки",
    response_description="Оборудование переговорки",
    responses=api_responses(401, 404, 422),
)
async def list_resource_equipment(
    _current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    resource_id: ResourceID = Path(..., ge=1, description="Идентификатор переговорки"),
) -> list[ResourceEquipmentResponse]:
    return await service.list_resource_equipment(resource_id=resource_id)


@router.post(
    "/resources/{resource_id}/equipment",
    response_model=ResourceEquipmentResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="assignEquipmentToResource",
    summary="Привязать оборудование к переговорке",
    description=(
        "Доступно только пользователю с ролью admin.\n"
        "Возвращает 409 EQUIPMENT_ALREADY_ASSIGNED при повторной привязке."
    ),
    response_description="Оборудование привязано к переговорке",
    responses=api_responses(401, 403, 404, 409, 422),
)
async def assign_equipment_to_resource(
    payload: AssignEquipmentRequest,
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    resource_id: ResourceID = Path(..., ge=1, description="Идентификатор переговорки"),
) -> ResourceEquipmentResponse:
    return await service.assign_to_resource(
        current_user=current_user,
        resource_id=resource_id,
        data=payload,
    )


@router.delete(
    "/resources/{resource_id}/equipment/{equipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="removeEquipmentFromResource",
    summary="Отвязать оборудование от переговорки",
    description=(
        "Доступно только пользователю с ролью admin.\n"
        "Возвращает 409 EQUIPMENT_IN_USE, если на переговорку есть активные будущие брони."
    ),
    response_description="Оборудование отвязано от переговорки",
    responses=api_responses(401, 403, 404, 409, 422),
)
async def remove_equipment_from_resource(
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    resource_id: ResourceID = Path(..., ge=1, description="Идентификатор переговорки"),
    equipment_id: EquipmentID = Path(..., ge=1, description="Идентификатор оборудования"),
) -> Response:
    await service.remove_from_resource(
        current_user=current_user,
        resource_id=resource_id,
        equipment_id=equipment_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
