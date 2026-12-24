from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query, Response, status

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
from src.schemas.common import BookingID, ResourceID

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("", response_model=BookingListResponse)
async def list_bookings(
    pagination: PaginationDep,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    resource_id: ResourceID | None = Query(default=None, ge=1),
    status_filter: Literal["pending", "confirmed", "cancelled"] | None = Query(
        default=None, alias="status"
    ),
    starts_from: datetime | None = Query(default=None, alias="from"),
    starts_to: datetime | None = Query(default=None, alias="to"),
    sort: str = Query(default="starts_at"),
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


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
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


@router.get("/{booking_id}", response_model=BookingResponse)
async def get_booking(
    booking_id: BookingID,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
) -> BookingResponse:
    return await service.get_booking(current_user=current_user, booking_id=booking_id)


@router.post("/{booking_id}/confirm", response_model=BookingResponse)
async def confirm_booking(
    booking_id: BookingID,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
) -> BookingResponse:
    return await service.confirm_booking(
        current_user=current_user, booking_id=booking_id
    )


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
async def cancel_booking(
    booking_id: BookingID,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
) -> BookingResponse:
    return await service.cancel_booking(
        current_user=current_user, booking_id=booking_id
    )
