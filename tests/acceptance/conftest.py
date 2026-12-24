import httpx
import pytest_asyncio

from ..conftest import (
    BASE_URL,
    CALENDAR_STUB_URL,
    MSK,
    USERS,
    admin,
    alice,
    anon,
    assert_error_shape,
    bob,
    booking_payload,
    calendar,
    idem,
    inactive_resource,
    next_working_day,
    resource,
    slot,
)


async def _cancel_all_active_bookings() -> None:
    """Отменяет все активные (pending/confirmed) брони от имени admin для изоляции тестов."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=20.0) as client:
        token_resp = await client.post(
            "/auth/token",
            json={"username": "admin", "password": USERS["admin"]},
        )
        if token_resp.status_code != 200:
            return
        headers = {"Authorization": f"Bearer {token_resp.json()['access_token']}"}

        for status_name in ("pending", "confirmed"):
            while True:
                listing = await client.get(
                    "/bookings",
                    params={"status": status_name, "limit": 100, "offset": 0},
                    headers=headers,
                )
                if listing.status_code != 200:
                    break
                items = listing.json().get("data", [])
                if not items:
                    break
                for item in items:
                    await client.post(f"/bookings/{item['id']}/cancel", headers=headers)
                if len(items) < 100:
                    break


@pytest_asyncio.fixture(autouse=True)
async def _isolate_booking_state():
    """Сбрасывает активные брони до и после каждого приёмочного теста."""
    await _cancel_all_active_bookings()
    try:
        yield
    finally:
        await _cancel_all_active_bookings()


__all__ = [
    "BASE_URL",
    "CALENDAR_STUB_URL",
    "MSK",
    "USERS",
    "admin",
    "alice",
    "anon",
    "assert_error_shape",
    "bob",
    "booking_payload",
    "calendar",
    "idem",
    "inactive_resource",
    "next_working_day",
    "resource",
    "slot",
]
