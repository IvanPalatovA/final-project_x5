from __future__ import annotations

from datetime import date

import httpx
import pytest

from src.clients.calendar import CalendarClient

pytestmark = pytest.mark.asyncio


async def test_calendar_caches_response_per_day() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, text="0")

    async with httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CalendarClient("http://calendar.mock", client=http_client)
        day = date(2026, 9, 1)
        first = await client.is_working_day(day)
        second = await client.is_working_day(day)

    assert calls == 1
    assert first.is_working is True and first.stale is False
    assert second.is_working is True and second.stale is False


async def test_calendar_retries_5xx_then_succeeds() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, text="unavailable")
        return httpx.Response(200, text="1")

    async with httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CalendarClient("http://calendar.mock", max_retries=2, client=http_client)
        result = await client.is_working_day(date(2026, 9, 2))

    assert attempts == 3
    assert result.is_working is False
    assert result.stale is False


async def test_calendar_does_not_retry_4xx_and_falls_back() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(404, text="not found")

    async with httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CalendarClient("http://calendar.mock", max_retries=2, client=http_client)
        # 2026-09-01 is Tuesday -> working day in fallback
        result = await client.is_working_day(date(2026, 9, 1))

    assert attempts == 1
    assert result.is_working is True
    assert result.stale is True


async def test_calendar_timeout_exhausts_retries_and_falls_back() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CalendarClient("http://calendar.mock", max_retries=2, client=http_client)
        # 2026-09-05 is Saturday -> non-working day in fallback
        result = await client.is_working_day(date(2026, 9, 5))

    assert attempts == 3
    assert result.is_working is False
    assert result.stale is True

