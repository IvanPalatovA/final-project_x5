from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query, Response, status

from src.dependencies import CurrentUserDep, PaginationDep, ResourceServiceDep
from src.schemas.common import ResourceID
from src.schemas.resource import (
    AvailabilityResponse,
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("", response_model=ResourceListResponse)
async def list_resources(
    pagination: PaginationDep,
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
    is_active: bool | None = Query(default=None),
) -> ResourceListResponse:
    return await service.list_resources(
        limit=pagination.limit,
        offset=pagination.offset,
        is_active=is_active,
    )


@router.post("", response_model=ResourceResponse, status_code=status.HTTP_201_CREATED)
async def create_resource(
    payload: CreateResourceRequest,
    response: Response,
    current_user: CurrentUserDep,
    service: ResourceServiceDep,
) -> ResourceResponse:
    created = await service.create_resource(current_user=current_user, data=payload)
    response.headers["Location"] = f"/api/v1/resources/{created.id}"
    return created


@router.get("/{resource_id}", response_model=ResourceResponse)
async def get_resource(
    resource_id: ResourceID,
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
) -> ResourceResponse:
    return await service.get_resource(resource_id)


@router.get("/{resource_id}/availability", response_model=AvailabilityResponse)
async def get_resource_availability(
    resource_id: ResourceID,
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
    date: date = Query(...),
) -> AvailabilityResponse:
    return await service.get_availability(resource_id=resource_id, target_date=date)
