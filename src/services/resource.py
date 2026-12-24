from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from src.config import settings
from src.db.database import UnitOfWork
from src.exceptions import ForbiddenError, NotFoundError
from src.models import User, UserRole
from src.repositories.booking import BookingRepository
from src.repositories.resource import ResourceRepository
from src.schemas.common import PaginationSchema
from src.schemas.resource import (
    AvailabilityResponse,
    AvailabilitySlotResponse,
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)
from src.services.time_utils import ensure_utc, parse_workday_bounds

OFFICE_TZ = ZoneInfo(settings.office_timezone)


class ResourceService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list_resources(
        self,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
    ) -> ResourceListResponse:
        effective_limit = min(limit, 100)
        async with self._uow:
            repo = ResourceRepository(self._uow.session)
            rows, total = await repo.list_resources(
                limit=effective_limit,
                offset=offset,
                is_active=is_active,
            )
            data = [ResourceResponse.model_validate(r) for r in rows]
        return ResourceListResponse(
            data=data,
            pagination=PaginationSchema(
                total=total,
                limit=effective_limit,
                offset=offset,
                has_more=(offset + len(data)) < total,
            ),
        )

    async def create_resource(
        self, *, current_user: User, data: CreateResourceRequest
    ) -> ResourceResponse:
        if current_user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Создавать переговорки может только администратор")

        async with self._uow:
            repo = ResourceRepository(self._uow.session)
            resource = await repo.create(
                name=data.name,
                capacity=data.capacity,
                is_active=data.is_active,
            )
            return ResourceResponse.model_validate(resource)

    async def get_resource(self, resource_id: int) -> ResourceResponse:
        async with self._uow:
            repo = ResourceRepository(self._uow.session)
            resource = await repo.get_by_id(resource_id)
            if resource is None:
                raise NotFoundError("Переговорка не найдена")
            return ResourceResponse.model_validate(resource)

    async def get_availability(
        self, *, resource_id: int, target_date: date
    ) -> AvailabilityResponse:
        work_start_td, work_end_td = parse_workday_bounds(
            settings.office_workday_start,
            settings.office_workday_end,
        )
        midnight_local = datetime.combine(target_date, time.min, tzinfo=OFFICE_TZ)
        day_start_local = midnight_local + work_start_td
        day_end_local = midnight_local + work_end_td
        day_start_utc = day_start_local.astimezone(timezone.utc)
        day_end_utc = day_end_local.astimezone(timezone.utc)

        async with self._uow:
            res_repo = ResourceRepository(self._uow.session)
            resource = await res_repo.get_by_id(resource_id)
            if resource is None:
                raise NotFoundError("Переговорка не найдена")

            booking_repo = BookingRepository(self._uow.session)
            bookings = await booking_repo.list_active_in_range(
                resource_id=resource_id,
                range_start=day_start_utc,
                range_end=day_end_utc,
            )

        slots: list[AvailabilitySlotResponse] = []
        cursor = day_start_utc
        for booking in bookings:
            b_start = max(ensure_utc(booking.starts_at), day_start_utc)
            b_end = min(ensure_utc(booking.ends_at), day_end_utc)
            if b_start > cursor:
                slots.append(
                    AvailabilitySlotResponse(
                        starts_at=cursor.astimezone(OFFICE_TZ),
                        ends_at=b_start.astimezone(OFFICE_TZ),
                    )
                )
            if b_end > cursor:
                cursor = b_end

        if cursor < day_end_utc:
            slots.append(
                AvailabilitySlotResponse(
                    starts_at=cursor.astimezone(OFFICE_TZ),
                    ends_at=day_end_utc.astimezone(OFFICE_TZ),
                )
            )

        return AvailabilityResponse(
            resource_id=resource_id,
            date=target_date,
            slots=slots,
        )

