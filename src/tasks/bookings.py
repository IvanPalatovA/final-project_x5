from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.config import settings
from src.db.database import UnitOfWork
from src.repositories.booking import BookingRepository

logger = logging.getLogger(__name__)


async def expire_and_finish_bookings_once(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    now: datetime | None = None,
) -> tuple[int, int]:
    """Один цикл фоновой обработки: отменяет просроченные pending и завершает прошедшие confirmed."""
    current_time = now or datetime.now(timezone.utc)
    cutoff = current_time - timedelta(minutes=settings.pending_expiration_minutes)

    uow = UnitOfWork(session_factory)
    async with uow:
        repo = BookingRepository(uow.session)
        expired_count = await repo.expire_pending(cutoff)
        finished_count = await repo.finish_completed(current_time)
    return expired_count, finished_count


async def run_booking_expiration_loop(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    interval_seconds: float,
) -> None:
    """Фоновый цикл автоотмены неподтверждённых и завершения прошедших броней."""
    logger.info("Starting booking expiration background task (interval=%.1fs)", interval_seconds)
    try:
        while True:
            try:
                expired, finished = await expire_and_finish_bookings_once(session_factory)
                if expired or finished:
                    logger.info(
                        "Background booking maintenance: expired=%d, finished=%d",
                        expired,
                        finished,
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Error in booking expiration task: %s", exc)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("Booking expiration background task stopped")
        raise

