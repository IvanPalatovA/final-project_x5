from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Path, Query, Response, status

from src.dependencies import CurrentUserDep, PaginationDep, ResourceServiceDep
from src.schemas.common import ResourceID, api_responses
from src.schemas.resource import (
    AvailabilityResponse,
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get(
    "",
    response_model=ResourceListResponse,
    operation_id="listResources",
    summary="Список переговорок",
    response_description="Страница списка переговорок",
    responses=api_responses(401, 422),
)
async def list_resources(
    pagination: PaginationDep,
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
    is_active: bool | None = Query(
        default=None,
        description="Фильтр по признаку активности. Без параметра возвращаются все.",
    ),
) -> ResourceListResponse:
    return await service.list_resources(
        limit=pagination.limit,
        offset=pagination.offset,
        is_active=is_active,
    )


@router.post(
    "",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createResource",
    summary="Создать переговорку",
    description="Доступно только пользователю с ролью admin.",
    response_description="Переговорка создана",
    responses=api_responses(401, 403, 422),
)
async def create_resource(
    payload: CreateResourceRequest,
    response: Response,
    current_user: CurrentUserDep,
    service: ResourceServiceDep,
) -> ResourceResponse:
    created = await service.create_resource(current_user=current_user, data=payload)
    response.headers["Location"] = f"/api/v1/resources/{created.id}"
    return created


@router.get(
    "/{resource_id}",
    response_model=ResourceResponse,
    operation_id="getResource",
    summary="Получить переговорку",
    response_description="Переговорка найдена",
    responses=api_responses(401, 404, 422),
)
async def get_resource(
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
    resource_id: ResourceID = Path(..., ge=1, description="Идентификатор переговорки"),
) -> ResourceResponse:
    return await service.get_resource(resource_id)


@router.get(
    "/{resource_id}/availability",
    response_model=AvailabilityResponse,
    operation_id="getResourceAvailability",
    summary="Свободные интервалы переговорки на дату",
    description=(
        "Возвращает интервалы, не занятые активными бронями, в пределах суток "
        "указанной даты."
    ),
    response_description="Список свободных интервалов",
    responses=api_responses(401, 404, 422),
)
async def get_resource_availability(
    _current_user: CurrentUserDep,
    service: ResourceServiceDep,
    resource_id: ResourceID = Path(..., ge=1, description="Идентификатор переговорки"),
    date: date = Query(..., description="Дата в формате ГГГГ-ММ-ДД"),
) -> AvailabilityResponse:
    return await service.get_availability(resource_id=resource_id, target_date=date)
