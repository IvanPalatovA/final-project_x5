from __future__ import annotations

from datetime import timedelta

import httpx
import pytest

from tests.unit.conftest import booking_body, future_working_day, idem_headers

pytestmark = pytest.mark.asyncio


async def test_resources_crud_filters_and_validation(unit_admin, unit_alice) -> None:
    r1 = await unit_admin.post(
        "/resources", json={"name": "  Active Room  ", "capacity": 10, "is_active": True}
    )
    assert r1.status_code == 201
    assert r1.json()["name"] == "Active Room"
    assert str(r1.json()["id"]) in r1.headers["Location"]

    r2 = await unit_admin.post(
        "/resources", json={"name": "Off Room", "capacity": 4, "is_active": False}
    )
    assert r2.status_code == 201

    # Пробелы схлопываются до "" -> 422 VALIDATION_ERROR
    blank_name = await unit_admin.post(
        "/resources", json={"name": "   ", "capacity": 4}
    )
    assert blank_name.status_code == 422
    assert blank_name.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_cap = await unit_admin.post(
        "/resources", json={"name": "TooBig", "capacity": 501}
    )
    assert bad_cap.status_code == 422

    active_only = await unit_alice.get("/resources", params={"is_active": True})
    assert active_only.status_code == 200
    assert [r["id"] for r in active_only.json()["data"]] == [r1.json()["id"]]

    inactive_only = await unit_alice.get("/resources", params={"is_active": False})
    assert [r["id"] for r in inactive_only.json()["data"]] == [r2.json()["id"]]

    fetched = await unit_alice.get(f"/resources/{r1.json()['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Active Room"

    missing = await unit_alice.get("/resources/999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


async def test_availability_across_midnight_and_missing_resource(
    unit_admin, unit_alice
) -> None:
    assert (await unit_alice.get("/resources/999999/availability", params={"date": "2026-12-28"})).status_code == 404

    room = (await unit_admin.post("/resources", json={"name": "NightRoom", "capacity": 6})).json()
    # Находим четверг, чтобы четверг и пятница оба были рабочими днями
    day = future_working_day(offset_days=7)
    while day.weekday() != 3:
        day += timedelta(days=1)
    next_day = day + timedelta(days=1)

    # Бронь через полночь: четверг 22:00 - пятница 02:00 (4 часа)
    created = await unit_alice.post(
        "/bookings",
        json=booking_body(room["id"], day=day, hour=22, duration_minutes=240),
        headers=idem_headers(),
    )
    assert created.status_code == 201

    avail_d1 = await unit_alice.get(
        f"/resources/{room['id']}/availability", params={"date": day.isoformat()}
    )
    assert avail_d1.status_code == 200
    slots_d1 = avail_d1.json()["slots"]
    assert len(slots_d1) == 1
    assert slots_d1[0]["starts_at"].endswith("T00:00:00+03:00")
    assert slots_d1[0]["ends_at"].endswith("T22:00:00+03:00")

    avail_d2 = await unit_alice.get(
        f"/resources/{room['id']}/availability", params={"date": next_day.isoformat()}
    )
    assert avail_d2.status_code == 200
    slots_d2 = avail_d2.json()["slots"]
    assert len(slots_d2) == 1
    assert slots_d2[0]["starts_at"].endswith("T02:00:00+03:00")
    assert slots_d2[0]["ends_at"].endswith("T00:00:00+03:00")


async def test_http_and_unhandled_error_handlers_shape(unit_app, unit_alice) -> None:
    not_found_route = await unit_alice.get(
        "/no-such-endpoint", headers={"X-Request-ID": "req_custom_404"}
    )
    assert not_found_route.status_code == 404
    assert not_found_route.json()["error"]["code"] == "NOT_FOUND"
    assert not_found_route.json()["error"]["request_id"] == "req_custom_404"

    wrong_method = await unit_alice.put("/bookings")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "METHOD_NOT_ALLOWED"

    @unit_app.get("/api/v1/_test_boom")
    async def _boom() -> None:
        raise RuntimeError("secret-db-password-leak")

    try:
        transport = httpx.ASGITransport(app=unit_app, raise_app_exceptions=False)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver/api/v1"
        ) as client:
            boom_resp = await client.get(
                "/_test_boom", headers={"X-Request-ID": "req_boom_500"}
            )
        assert boom_resp.status_code == 500
        body = boom_resp.json()
        assert body["error"]["code"] == "INTERNAL_ERROR"
        assert body["error"]["request_id"] == "req_boom_500"
        assert "secret-db-password-leak" not in boom_resp.text
    finally:
        unit_app.router.routes = [
            r for r in unit_app.router.routes if getattr(r, "path", None) != "/api/v1/_test_boom"
        ]

