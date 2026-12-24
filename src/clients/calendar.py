from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass
from datetime import date

import httpx

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkingDayResult:
    is_working: bool
    stale: bool


class CalendarClient:
    """Асинхронный клиент производственного календаря (контракт isdayoff.ru)."""

    def __init__(
        self,
        base_url: str,
        *,
        connect_timeout: float = 1.5,
        read_timeout: float = 2.0,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(
                connect=connect_timeout,
                read=read_timeout,
                write=read_timeout,
                pool=connect_timeout,
            ),
        )
        self._cache: dict[date, bool] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def clear_cache(self) -> None:
        self._cache.clear()

    @staticmethod
    def _fallback_is_working(day: date) -> WorkingDayResult:
        return WorkingDayResult(is_working=day.weekday() < 5, stale=True)

    async def is_working_day(self, day: date) -> WorkingDayResult:
        """Проверяет, является ли дата рабочим днём, с кэшем, ретраями и fallback."""
        if day in self._cache:
            return WorkingDayResult(is_working=self._cache[day], stale=False)

        day_path = f"/{day.strftime('%Y%m%d')}"
        total_attempts = 1 + self._max_retries

        for attempt in range(total_attempts):
            try:
                response = await self._client.get(day_path)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                logger.warning(
                    "Calendar request error for %s (attempt %d/%d): %s",
                    day,
                    attempt + 1,
                    total_attempts,
                    exc,
                )
                if attempt < total_attempts - 1:
                    delay = 0.2 * (2**attempt) + random.uniform(0.0, 0.15)
                    await asyncio.sleep(delay)
                    continue
                return self._fallback_is_working(day)

            status_code = response.status_code
            if 400 <= status_code < 500:
                logger.warning(
                    "Calendar returned client error %d for %s; no retries",
                    status_code,
                    day,
                )
                return self._fallback_is_working(day)

            if status_code >= 500:
                logger.warning(
                    "Calendar returned server error %d for %s (attempt %d/%d)",
                    status_code,
                    day,
                    attempt + 1,
                    total_attempts,
                )
                if attempt < total_attempts - 1:
                    delay = 0.2 * (2**attempt) + random.uniform(0.0, 0.15)
                    await asyncio.sleep(delay)
                    continue
                return self._fallback_is_working(day)

            body = response.text.strip()
            if body in ("0", "2", "4"):
                self._cache[day] = True
                return WorkingDayResult(is_working=True, stale=False)
            if body == "1":
                self._cache[day] = False
                return WorkingDayResult(is_working=False, stale=False)

            logger.warning("Unexpected calendar payload %r for %s", body, day)
            return self._fallback_is_working(day)

        return self._fallback_is_working(day)

