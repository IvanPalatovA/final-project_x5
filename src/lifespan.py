from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from src.clients.calendar import CalendarClient
from src.config import settings
from src.db.database import SessionFactory, engine
from src.tasks.bookings import run_booking_expiration_loop


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Управляет жизненным циклом ресурсов приложения (БД, календарь, фоновая задача)."""
    calendar_client = CalendarClient(
        settings.calendar_base_url,
        connect_timeout=settings.calendar_connect_timeout,
        read_timeout=settings.calendar_read_timeout,
        max_retries=settings.calendar_max_retries,
    )
    app.state.calendar_client = calendar_client

    expiration_task = asyncio.create_task(
        run_booking_expiration_loop(
            SessionFactory,
            interval_seconds=settings.expiration_check_interval_seconds,
        )
    )
    try:
        yield
    finally:
        expiration_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await expiration_task
        await calendar_client.close()
        await engine.dispose()

