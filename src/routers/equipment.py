from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from src.dependencies import CurrentUserDep, EquipmentServiceDep, PaginationDep
from src.schemas.common import EquipmentID, ResourceID
from src.schemas.equipment import (
    AssignEquipmentRequest,
    CreateEquipmentRequest,
    EquipmentListResponse,
    EquipmentResponse,
    ResourceEquipmentResponse,
    ResourceWithEquipmentListResponse,
)

router = APIRouter(tags=["equipment"])


@router.get("/equipment", response_model=EquipmentListResponse)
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


@router.delete("/equipment/{equipment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_equipment(
    equipment_id: EquipmentID,
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> Response:
    await service.delete_equipment(current_user=current_user, equipment_id=equipment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/equipment/resources", response_model=ResourceWithEquipmentListResponse)
async def filter_resources_by_equipment(
    pagination: PaginationDep,
    _current_user: CurrentUserDep,
    service: EquipmentServiceDep,
    code: list[str] = Query(default=[]),
    is_active: bool | None = Query(default=None),
    min_capacity: int | None = Query(default=None, ge=1),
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
)
async def list_resource_equipment(
    resource_id: ResourceID,
    _current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> list[ResourceEquipmentResponse]:
    return await service.list_resource_equipment(resource_id=resource_id)


@router.post(
    "/resources/{resource_id}/equipment",
    response_model=ResourceEquipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def assign_equipment_to_resource(
    resource_id: ResourceID,
    payload: AssignEquipmentRequest,
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> ResourceEquipmentResponse:
    return await service.assign_to_resource(
        current_user=current_user,
        resource_id=resource_id,
        data=payload,
    )


@router.delete(
    "/resources/{resource_id}/equipment/{equipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_equipment_from_resource(
    resource_id: ResourceID,
    equipment_id: EquipmentID,
    current_user: CurrentUserDep,
    service: EquipmentServiceDep,
) -> Response:
    await service.remove_from_resource(
        current_user=current_user,
        resource_id=resource_id,
        equipment_id=equipment_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
