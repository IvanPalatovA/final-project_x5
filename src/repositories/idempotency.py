from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import IdempotencyKey


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_and_key(
        self, *, user_id: int, key: str
    ) -> IdempotencyKey | None:
        stmt = select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
        return await self._session.scalar(stmt)

    async def create(
        self,
        *,
        user_id: int,
        key: str,
        request_hash: str,
        booking_id: int,
        response_status: int,
        response_body: dict[str, Any],
    ) -> IdempotencyKey:
        record = IdempotencyKey(
            user_id=user_id,
            key=key,
            request_hash=request_hash,
            booking_id=booking_id,
            response_status=response_status,
            response_body=response_body,
        )
        self._session.add(record)
        await self._session.flush()
        return record

