from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.exceptions import (
    EquipmentAlreadyAssignedError,
    EquipmentAlreadyExistsError,
)
from src.models import Booking, BookingStatus, Equipment, Resource, ResourceEquipment


class EquipmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, equipment_id: int) -> Equipment | None:
        return await self._session.scalar(
            select(Equipment).where(Equipment.id == equipment_id)
        )

    async def get_by_code(self, code: str) -> Equipment | None:
        return await self._session.scalar(
            select(Equipment).where(Equipment.code == code)
        )

    async def create(self, *, code: str, name: str) -> Equipment:
        item = Equipment(code=code, name=name)
        self._session.add(item)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise EquipmentAlreadyExistsError(
                f"Оборудование с кодом '{code}' уже существует"
            ) from exc
        return item

    async def list_equipment(
        self, *, limit: int, offset: int
    ) -> tuple[list[Equipment], int]:
        total = int(await self._session.scalar(select(func.count(Equipment.id))) or 0)
        stmt = select(Equipment).order_by(Equipment.id.asc()).limit(limit).offset(offset)
        rows = list((await self._session.scalars(stmt)).all())
        return rows, total

    async def delete_equipment(self, equipment: Equipment) -> None:
        await self._session.delete(equipment)
        await self._session.flush()

    async def get_link(
        self, *, resource_id: int, equipment_id: int
    ) -> ResourceEquipment | None:
        stmt = (
            select(ResourceEquipment)
            .options(selectinload(ResourceEquipment.equipment))
            .where(
                ResourceEquipment.resource_id == resource_id,
                ResourceEquipment.equipment_id == equipment_id,
            )
        )
        return await self._session.scalar(stmt)

    async def list_for_resource(self, resource_id: int) -> list[ResourceEquipment]:
        stmt = (
            select(ResourceEquipment)
            .options(selectinload(ResourceEquipment.equipment))
            .where(ResourceEquipment.resource_id == resource_id)
            .order_by(ResourceEquipment.id.asc())
        )
        return list((await self._session.scalars(stmt)).all())

    async def assign_to_resource(
        self,
        *,
        resource_id: int,
        equipment_id: int,
        quantity: int,
    ) -> ResourceEquipment:
        link = ResourceEquipment(
            resource_id=resource_id,
            equipment_id=equipment_id,
            quantity=quantity,
        )
        self._session.add(link)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise EquipmentAlreadyAssignedError(
                "Это оборудование уже привязано к данной переговорке"
            ) from exc
        await self._session.refresh(link, attribute_names=["equipment"])
        return link

    async def remove_link(self, link: ResourceEquipment) -> None:
        await self._session.delete(link)
        await self._session.flush()

    async def has_active_future_bookings_using_equipment(
        self, *, equipment_id: int, now: datetime
    ) -> bool:
        stmt = (
            select(Booking.id)
            .join(
                ResourceEquipment,
                ResourceEquipment.resource_id == Booking.resource_id,
            )
            .where(
                ResourceEquipment.equipment_id == equipment_id,
                Booking.status.in_(
                    [BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]
                ),
                Booking.ends_at > now,
            )
            .limit(1)
        )
        return (await self._session.scalar(stmt)) is not None

    async def filter_resources_by_equipment(
        self,
        *,
        codes: list[str],
        is_active: bool | None,
        min_capacity: int | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Resource], int]:
        filters = []
        if is_active is not None:
            filters.append(Resource.is_active == is_active)
        if min_capacity is not None:
            filters.append(Resource.capacity >= min_capacity)

        unique_codes = list(dict.fromkeys(codes))
        if unique_codes:
            matching_resource_ids = (
                select(ResourceEquipment.resource_id)
                .join(Equipment, Equipment.id == ResourceEquipment.equipment_id)
                .where(Equipment.code.in_(unique_codes))
                .group_by(ResourceEquipment.resource_id)
                .having(func.count(func.distinct(Equipment.code)) == len(unique_codes))
            )
            filters.append(Resource.id.in_(matching_resource_ids))

        count_stmt = select(func.count(Resource.id)).where(*filters)
        total = int(await self._session.scalar(count_stmt) or 0)

        stmt = (
            select(Resource)
            .options(
                selectinload(Resource.equipment_links).selectinload(
                    ResourceEquipment.equipment
                )
            )
            .where(*filters)
            .order_by(Resource.id.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = list((await self._session.scalars(stmt)).all())
        return rows, total

