from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.exceptions import ResourceAlreadyExistsError
from src.models import Resource


class ResourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, resource_id: int) -> Resource | None:
        return await self._session.scalar(
            select(Resource).where(Resource.id == resource_id)
        )

    async def create(self, *, name: str, capacity: int, is_active: bool) -> Resource:
        resource = Resource(name=name, capacity=capacity, is_active=is_active)
        self._session.add(resource)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ResourceAlreadyExistsError(
                f"Переговорка с названием '{name}' уже существует"
            ) from exc
        return resource

    async def list_resources(
        self,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
    ) -> tuple[list[Resource], int]:
        filters = []
        if is_active is not None:
            filters.append(Resource.is_active == is_active)

        count_stmt = select(func.count(Resource.id)).where(*filters)
        total = int(await self._session.scalar(count_stmt) or 0)

        stmt = (
            select(Resource)
            .where(*filters)
            .order_by(Resource.id.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = list((await self._session.scalars(stmt)).all())
        return rows, total

