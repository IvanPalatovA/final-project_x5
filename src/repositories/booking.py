from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import and_, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.exceptions import SlotTakenError
from src.models import Booking, BookingStatus


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, booking_id: int) -> Booking | None:
        return await self._session.scalar(
            select(Booking).where(Booking.id == booking_id)
        )

    async def count_active_by_user(
        self, user_id: int, resource_id: int, now: datetime
    ) -> int:
        stmt = select(func.count(Booking.id)).where(
            Booking.user_id == user_id,
            Booking.resource_id == resource_id,
            Booking.status.in_([BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]),
            Booking.ends_at > now,
        )
        return int(await self._session.scalar(stmt) or 0)

    async def has_overlapping(
        self,
        *,
        resource_id: int,
        starts_at: datetime,
        ends_at: datetime,
    ) -> bool:
        stmt = select(Booking.id).where(
            Booking.resource_id == resource_id,
            Booking.status.in_([BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]),
            Booking.starts_at < ends_at,
            Booking.ends_at > starts_at,
        ).limit(1)
        return (await self._session.scalar(stmt)) is not None

    async def has_active_future_for_resource(
        self,
        *,
        resource_id: int,
        now: datetime,
    ) -> bool:
        stmt = select(Booking.id).where(
            Booking.resource_id == resource_id,
            Booking.status.in_([BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]),
            Booking.ends_at > now,
        ).limit(1)
        return (await self._session.scalar(stmt)) is not None

    async def list_active_in_range(
        self,
        *,
        resource_id: int,
        range_start: datetime,
        range_end: datetime,
    ) -> list[Booking]:
        stmt = (
            select(Booking)
            .where(
                Booking.resource_id == resource_id,
                Booking.status.in_(
                    [BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]
                ),
                Booking.starts_at < range_end,
                Booking.ends_at > range_start,
            )
            .order_by(Booking.starts_at.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def create(
        self,
        *,
        resource_id: int,
        user_id: int,
        starts_at: datetime,
        ends_at: datetime,
        comment: str | None,
        calendar_data_stale: bool,
    ) -> Booking:
        booking = Booking(
            resource_id=resource_id,
            user_id=user_id,
            starts_at=starts_at,
            ends_at=ends_at,
            status=BookingStatus.PENDING.value,
            comment=comment,
            calendar_data_stale=calendar_data_stale,
            created_at=datetime.now(timezone.utc),
        )
        self._session.add(booking)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            sqlstate = getattr(exc.orig, "sqlstate", None)
            if sqlstate == "23P01" or "uq_bookings_no_overlap" in str(exc):
                raise SlotTakenError("Это время уже занято") from exc
            raise
        return booking

    async def list_bookings(
        self,
        *,
        user_id: int | None,
        limit: int,
        offset: int,
        resource_id: int | None = None,
        status: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        sort: str = "starts_at",
    ) -> tuple[list[Booking], int]:
        filters = []
        if user_id is not None:
            filters.append(Booking.user_id == user_id)
        if resource_id is not None:
            filters.append(Booking.resource_id == resource_id)
        if status is not None:
            if status == BookingStatus.CONFIRMED.value:
                filters.append(
                    Booking.status.in_(
                        [BookingStatus.CONFIRMED.value, BookingStatus.FINISHED.value]
                    )
                )
            else:
                filters.append(Booking.status == status)
        if starts_from is not None:
            filters.append(Booking.starts_at >= starts_from)
        if starts_to is not None:
            filters.append(Booking.starts_at < starts_to)

        count_stmt = select(func.count(Booking.id)).where(*filters)
        total = int(await self._session.scalar(count_stmt) or 0)

        order_map = {
            "starts_at": Booking.starts_at.asc(),
            "-starts_at": Booking.starts_at.desc(),
            "created_at": Booking.created_at.asc(),
            "-created_at": Booking.created_at.desc(),
        }
        order_col = order_map[sort]

        stmt = (
            select(Booking)
            .where(*filters)
            .order_by(order_col, Booking.id.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = list((await self._session.scalars(stmt)).all())
        return rows, total

    async def expire_pending(self, cutoff: datetime) -> int:
        stmt = (
            update(Booking)
            .where(
                Booking.status == BookingStatus.PENDING.value,
                Booking.created_at <= cutoff,
            )
            .values(status=BookingStatus.CANCELLED.value)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

    async def finish_completed(self, now: datetime) -> int:
        stmt = (
            update(Booking)
            .where(
                Booking.status == BookingStatus.CONFIRMED.value,
                Booking.ends_at <= now,
            )
            .values(status=BookingStatus.FINISHED.value)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

