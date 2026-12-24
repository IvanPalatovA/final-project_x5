from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Path, Query, Response, status

from src.dependencies import (
    BookingServiceDep,
    CurrentUserDep,
    IdempotencyKeyHeader,
    PaginationDep,
)
from src.schemas.booking import (
    BookingListResponse,
    BookingResponse,
    CreateBookingRequest,
)
from src.schemas.common import BookingID, ResourceID, api_responses

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get(
    "",
    response_model=BookingListResponse,
    operation_id="listBookings",
    summary="Список броней",
    response_description="Страница списка броней",
    responses=api_responses(400, 401, 422),
)
async def list_bookings(
    pagination: PaginationDep,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    resource_id: ResourceID | None = Query(
        default=None, ge=1, description="Фильтр по идентификатору переговорки."
    ),
    status_filter: Literal["pending", "confirmed", "cancelled"] | None = Query(
        default=None, alias="status", description="Фильтр по статусу брони."
    ),
    starts_from: datetime | None = Query(
        default=None,
        alias="from",
        description="Нижняя граница по времени начала брони, включительно.",
    ),
    starts_to: datetime | None = Query(
        default=None,
        alias="to",
        description="Верхняя граница по времени начала брони, исключительно.",
    ),
    sort: str = Query(
        default="starts_at",
        description="Поле сортировки. Минус — по убыванию. Допустимые поля: starts_at, created_at.",
    ),
) -> BookingListResponse:
    return await service.list_bookings(
        current_user=current_user,
        limit=pagination.limit,
        offset=pagination.offset,
        resource_id=resource_id,
        status=status_filter,
        starts_from=starts_from,
        starts_to=starts_to,
        sort=sort,
    )


@router.post(
    "",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createBooking",
    summary="Создать бронь",
    description=(
        "Создаёт бронь в статусе pending.\n\n"
        "Заголовок Idempotency-Key обязателен. Повтор запроса с тем же ключом "
        "и тем же телом возвращает исходный результат и не создаёт вторую бронь.\n"
        "Повтор с тем же ключом и другим телом — 409 IDEMPOTENCY_MISMATCH."
    ),
    response_description="Бронь создана",
    responses=api_responses(400, 401, 404, 409, 422),
)
async def create_booking(
    payload: CreateBookingRequest,
    response: Response,
    idempotency_key: IdempotencyKeyHeader,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
) -> BookingResponse:
    created = await service.create_booking(
        current_user=current_user,
        data=payload,
        idempotency_key=str(idempotency_key),
    )
    response.headers["Location"] = f"/api/v1/bookings/{created.id}"
    return created


@router.get(
    "/{booking_id}",
    response_model=BookingResponse,
    operation_id="getBooking",
    summary="Получить бронь",
    response_description="Бронь найдена",
    responses=api_responses(401, 403, 404, 422),
)
async def get_booking(
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    booking_id: BookingID = Path(..., ge=1, description="Идентификатор брони"),
) -> BookingResponse:
    return await service.get_booking(current_user=current_user, booking_id=booking_id)


@router.post(
    "/{booking_id}/confirm",
    response_model=BookingResponse,
    operation_id="confirmBooking",
    summary="Подтвердить бронь",
    response_description="Бронь подтверждена",
    responses=api_responses(401, 403, 404, 409, 422),
)
async def confirm_booking(
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    booking_id: BookingID = Path(..., ge=1, description="Идентификатор брони"),
) -> BookingResponse:
    return await service.confirm_booking(
        current_user=current_user, booking_id=booking_id
    )


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    operation_id="cancelBooking",
    summary="Отменить бронь",
    response_description="Бронь отменена",
    responses=api_responses(401, 403, 404, 409, 422),
)
async def cancel_booking(
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    booking_id: BookingID = Path(..., ge=1, description="Идентификатор брони"),
) -> BookingResponse:
    return await service.cancel_booking(
        current_user=current_user, booking_id=booking_id
    )
