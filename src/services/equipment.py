from __future__ import annotations

from datetime import datetime, timezone

from src.db.database import UnitOfWork
from src.exceptions import (
    EquipmentAlreadyAssignedError,
    EquipmentAlreadyExistsError,
    EquipmentInUseError,
    ForbiddenError,
    InvalidStateError,
    NotFoundError,
)
from src.models import ResourceEquipment, User, UserRole
from src.repositories.booking import BookingRepository
from src.repositories.equipment import EquipmentRepository
from src.repositories.resource import ResourceRepository
from src.schemas.common import PaginationSchema
from src.schemas.equipment import (
    AssignEquipmentRequest,
    CreateEquipmentRequest,
    EquipmentListResponse,
    EquipmentResponse,
    ResourceEquipmentResponse,
    ResourceWithEquipmentListResponse,
    ResourceWithEquipmentResponse,
)
from src.schemas.resource import ResourceResponse


def _to_resource_equipment_response(link: ResourceEquipment) -> ResourceEquipmentResponse:
    return ResourceEquipmentResponse(
        id=link.id,
        resource_id=link.resource_id,
        equipment_id=link.equipment_id,
        code=link.equipment.code,
        name=link.equipment.name,
        quantity=link.quantity,
        created_at=link.created_at,
    )


class EquipmentService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def list_equipment(self, *, limit: int, offset: int) -> EquipmentListResponse:
        effective_limit = min(limit, 100)
        async with self._uow:
            repo = EquipmentRepository(self._uow.session)
            rows, total = await repo.list_equipment(limit=effective_limit, offset=offset)
            data = [EquipmentResponse.model_validate(item) for item in rows]
        return EquipmentListResponse(
            data=data,
            pagination=PaginationSchema(
                total=total,
                limit=effective_limit,
                offset=offset,
                has_more=(offset + len(data)) < total,
            ),
        )

    async def create_equipment(
        self, *, current_user: User, data: CreateEquipmentRequest
    ) -> EquipmentResponse:
        if current_user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Управлять оборудованием может только администратор")

        async with self._uow:
            repo = EquipmentRepository(self._uow.session)
            if await repo.get_by_code(data.code) is not None:
                raise EquipmentAlreadyExistsError(
                    f"Оборудование с кодом '{data.code}' уже существует"
                )
            item = await repo.create(code=data.code, name=data.name)
            return EquipmentResponse.model_validate(item)

    async def delete_equipment(
        self, *, current_user: User, equipment_id: int
    ) -> None:
        if current_user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Управлять оборудованием может только администратор")

        now_utc = datetime.now(timezone.utc)
        async with self._uow:
            repo = EquipmentRepository(self._uow.session)
            item = await repo.get_by_id(equipment_id)
            if item is None:
                raise NotFoundError("Оборудование не найдено")

            if await repo.has_active_future_bookings_using_equipment(
                equipment_id=equipment_id,
                now=now_utc,
            ):
                raise EquipmentInUseError(
                    "Нельзя удалить оборудование, закреплённое за переговоркой с активными бронями"
                )

            await repo.delete_equipment(item)

    async def list_resource_equipment(
        self, *, resource_id: int
    ) -> list[ResourceEquipmentResponse]:
        async with self._uow:
            res_repo = ResourceRepository(self._uow.session)
            if await res_repo.get_by_id(resource_id) is None:
                raise NotFoundError("Переговорка не найдена")

            eq_repo = EquipmentRepository(self._uow.session)
            links = await eq_repo.list_for_resource(resource_id)
            return [_to_resource_equipment_response(link) for link in links]

    async def assign_to_resource(
        self,
        *,
        current_user: User,
        resource_id: int,
        data: AssignEquipmentRequest,
    ) -> ResourceEquipmentResponse:
        if current_user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Управлять оборудованием может только администратор")

        async with self._uow:
            res_repo = ResourceRepository(self._uow.session)
            if await res_repo.get_by_id(resource_id) is None:
                raise NotFoundError("Переговорка не найдена")

            eq_repo = EquipmentRepository(self._uow.session)
            if await eq_repo.get_by_id(data.equipment_id) is None:
                raise NotFoundError("Оборудование не найдено")

            if (
                await eq_repo.get_link(
                    resource_id=resource_id, equipment_id=data.equipment_id
                )
                is not None
            ):
                raise EquipmentAlreadyAssignedError(
                    "Это оборудование уже привязано к данной переговорке"
                )

            link = await eq_repo.assign_to_resource(
                resource_id=resource_id,
                equipment_id=data.equipment_id,
                quantity=data.quantity,
            )
            return _to_resource_equipment_response(link)

    async def remove_from_resource(
        self,
        *,
        current_user: User,
        resource_id: int,
        equipment_id: int,
        quantity: int | None = None,
    ) -> None:
        if current_user.role != UserRole.ADMIN.value:
            raise ForbiddenError("Управлять оборудованием может только администратор")

        now_utc = datetime.now(timezone.utc)
        async with self._uow:
            res_repo = ResourceRepository(self._uow.session)
            if await res_repo.get_by_id(resource_id) is None:
                raise NotFoundError("Переговорка не найдена")

            eq_repo = EquipmentRepository(self._uow.session)
            link = await eq_repo.get_link(
                resource_id=resource_id,
                equipment_id=equipment_id,
            )
            if link is None:
                raise NotFoundError("Связь переговорки с оборудованием не найдена")

            if quantity is not None and quantity > link.quantity:
                raise InvalidStateError(
                    f"В переговорке установлено только {link.quantity} ед. этого оборудования, нельзя удалить {quantity}"
                )

            removing_all = quantity is None or quantity == link.quantity
            if removing_all:
                booking_repo = BookingRepository(self._uow.session)
                if await booking_repo.has_active_future_for_resource(
                    resource_id=resource_id,
                    now=now_utc,
                ):
                    raise EquipmentInUseError(
                        "Нельзя отвязать оборудование от переговорки, пока на неё есть активные будущие брони"
                    )
                await eq_repo.remove_link(link)
            else:
                assert quantity is not None
                link.quantity -= quantity

    async def filter_resources(
        self,
        *,
        codes: list[str],
        is_active: bool | None,
        min_capacity: int | None,
        limit: int,
        offset: int,
    ) -> ResourceWithEquipmentListResponse:
        effective_limit = min(limit, 100)
        async with self._uow:
            repo = EquipmentRepository(self._uow.session)
            resources, total = await repo.filter_resources_by_equipment(
                codes=codes,
                is_active=is_active,
                min_capacity=min_capacity,
                limit=effective_limit,
                offset=offset,
            )
            data = [
                ResourceWithEquipmentResponse(
                    resource=ResourceResponse.model_validate(res),
                    equipment=[
                        _to_resource_equipment_response(link)
                        for link in res.equipment_links
                    ],
                )
                for res in resources
            ]
        return ResourceWithEquipmentListResponse(
            data=data,
            pagination=PaginationSchema(
                total=total,
                limit=effective_limit,
                offset=offset,
                has_more=(offset + len(data)) < total,
            ),
        )

