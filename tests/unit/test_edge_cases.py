from __future__ import annotations

from datetime import date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from src.clients.calendar import CalendarClient
from src.services.time_utils import parse_hhmm_to_minutes, parse_workday_bounds
from tests.unit.conftest import MSK, booking_body, future_working_day, idem_headers


def test_time_utils_parsing_and_validation() -> None:
    assert parse_hhmm_to_minutes("00:00") == 0
    assert parse_hhmm_to_minutes("09:30") == 570
    assert parse_hhmm_to_minutes("24:00") == 1440

    start_td, end_td = parse_workday_bounds("09:00", "18:30")
    assert start_td == timedelta(hours=9)
    assert end_td == timedelta(hours=18, minutes=30)

    for bad in ("24:01", "25:00", "12:60", "abc"):
        with pytest.raises(ValueError):
            parse_hhmm_to_minutes(bad)

    with pytest.raises(ValueError):
        parse_workday_bounds("18:00", "09:00")


async def test_calendar_client_short_day_and_invalid_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/20260901":
            return httpx.Response(200, text="2")  # предпраздничный рабочий день
        if request.url.path == "/20260902":
            return httpx.Response(200, text="4")  # рабочий день
        return httpx.Response(200, text="100")  # некорректная дата -> fallback

    async with httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CalendarClient("http://calendar.mock", client=http_client)
        r1 = await client.is_working_day(date(2026, 9, 1))
        r2 = await client.is_working_day(date(2026, 9, 2))
        # 2026-09-03 четверг -> fallback True, stale=True
        r3 = await client.is_working_day(date(2026, 9, 3))

    assert r1.is_working is True and r1.stale is False
    assert r2.is_working is True and r2.stale is False
    assert r3.is_working is True and r3.stale is True


async def test_overnight_booking_checks_both_days_for_weekend(
    unit_admin, unit_alice
) -> None:
    room = (await unit_admin.post("/resources", json={"name": "WeekendCheck", "capacity": 4})).json()
    friday = future_working_day(offset_days=7)
    while friday.weekday() != 4:
        friday += timedelta(days=1)

    # Пятница 22:00 - суббота 02:00 затрагивает субботу -> 422 NON_WORKING_DAY
    crosses_weekend = await unit_alice.post(
        "/bookings",
        json=booking_body(room["id"], day=friday, hour=22, duration_minutes=240),
        headers=idem_headers(),
    )
    assert crosses_weekend.status_code == 422
    assert crosses_weekend.json()["error"]["code"] == "NON_WORKING_DAY"

    # Пятница 22:00 - суббота 00:00 (ровно до полуночи) не заходит в субботу -> 201
    ends_at_midnight = await unit_alice.post(
        "/bookings",
        json=booking_body(room["id"], day=friday, hour=22, duration_minutes=120),
        headers=idem_headers(),
    )
    assert ends_at_midnight.status_code == 201


async def test_idempotency_isolated_per_user_and_errors_not_cached(
    unit_admin, unit_alice, unit_bob
) -> None:
    r1 = (await unit_admin.post("/resources", json={"name": "IdemR1", "capacity": 4})).json()
    r2 = (await unit_admin.post("/resources", json={"name": "IdemR2", "capacity": 4})).json()

    shared_key = {"Idempotency-Key": str(uuid4())}

    # 1. Ошибка 422 не запоминает ключ — повтор с исправленным телом проходит
    bad = await unit_alice.post(
        "/bookings",
        json=booking_body(r1["id"], duration_minutes=5),
        headers=shared_key,
    )
    assert bad.status_code == 422

    ok_alice = await unit_alice.post(
        "/bookings",
        json=booking_body(r1["id"], hour=10),
        headers=shared_key,
    )
    assert ok_alice.status_code == 201

    # 2. Тот же ключ у другого пользователя (bob) работает независимо
    ok_bob = await unit_bob.post(
        "/bookings",
        json=booking_body(r2["id"], hour=10),
        headers=shared_key,
    )
    assert ok_bob.status_code == 201
    assert ok_bob.json()["id"] != ok_alice.json()["id"]


async def test_booking_filters_sort_and_confirm_ownership(
    unit_admin, unit_alice, unit_bob
) -> None:
    room = (await unit_admin.post("/resources", json={"name": "SortRoom", "capacity": 5})).json()
    day = future_working_day(offset_days=8)

    b1 = (
        await unit_alice.post(
            "/bookings", json=booking_body(room["id"], day=day, hour=9), headers=idem_headers()
        )
    ).json()
    b2 = (
        await unit_alice.post(
            "/bookings", json=booking_body(room["id"], day=day, hour=14), headers=idem_headers()
        )
    ).json()

    # Неизвестный sort -> 400 INVALID_REQUEST
    bad_sort = await unit_alice.get("/bookings", params={"sort": "unknown"})
    assert bad_sort.status_code == 400
    assert bad_sort.json()["error"]["code"] == "INVALID_REQUEST"

    # Сортировка по убыванию starts_at и фильтр from/to
    desc = await unit_alice.get(
        "/bookings", params={"resource_id": room["id"], "sort": "-starts_at"}
    )
    assert desc.status_code == 200
    assert [x["id"] for x in desc.json()["data"]] == [b2["id"], b1["id"]]

    from_dt = datetime.combine(day, datetime.min.time(), tzinfo=MSK) + timedelta(hours=12)
    filtered = await unit_alice.get(
        "/bookings",
        params={"resource_id": room["id"], "from": from_dt.isoformat()},
    )
    assert [x["id"] for x in filtered.json()["data"]] == [b2["id"]]

    # Подтвердить чужую бронь не может ни bob, ни admin
    assert (await unit_bob.post(f"/bookings/{b1['id']}/confirm")).status_code == 403
    assert (await unit_admin.post(f"/bookings/{b1['id']}/confirm")).status_code == 403

    # Повторное подтверждение -> 409 INVALID_STATE
    assert (await unit_alice.post(f"/bookings/{b1['id']}/confirm")).status_code == 200
    second_confirm = await unit_alice.post(f"/bookings/{b1['id']}/confirm")
    assert second_confirm.status_code == 409
    assert second_confirm.json()["error"]["code"] == "INVALID_STATE"


async def test_equipment_edge_cases_and_capacity_filter(
    unit_admin, unit_alice
) -> None:
    small_room = (await unit_admin.post("/resources", json={"name": "SmallEq", "capacity": 3})).json()
    big_room = (await unit_admin.post("/resources", json={"name": "BigEq", "capacity": 12})).json()

    # Невалидный формат code -> 422
    bad_code = await unit_admin.post(
        "/equipment", json={"code": "Bad Code!", "name": "Invalid"}
    )
    assert bad_code.status_code == 422

    eq = (await unit_admin.post("/equipment", json={"code": "hdmi", "name": "HDMI"})).json()
    await unit_admin.post(f"/resources/{small_room['id']}/equipment", json={"equipment_id": eq["id"]})
    await unit_admin.post(f"/resources/{big_room['id']}/equipment", json={"equipment_id": eq["id"]})

    # Список оборудования и список для переговорки
    eq_list = await unit_alice.get("/equipment")
    assert eq_list.status_code == 200
    assert eq_list.json()["pagination"]["total"] == 1

    room_eq = await unit_alice.get(f"/resources/{big_room['id']}/equipment")
    assert room_eq.status_code == 200
    assert len(room_eq.json()) == 1

    # Фильтр по оборудованию + min_capacity
    filtered = await unit_alice.get(
        "/equipment/resources", params={"code": "hdmi", "min_capacity": 10}
    )
    assert filtered.status_code == 200
    assert [item["resource"]["id"] for item in filtered.json()["data"]] == [big_room["id"]]

    # 404 для отсутствующих сущностей и не-admin на DELETE
    assert (await unit_alice.get("/resources/999999/equipment")).status_code == 404
    assert (await unit_admin.post("/resources/999999/equipment", json={"equipment_id": eq["id"]})).status_code == 404
    assert (await unit_admin.post(f"/resources/{big_room['id']}/equipment", json={"equipment_id": 999999})).status_code == 404
    assert (await unit_alice.delete(f"/equipment/{eq['id']}")).status_code == 403
    assert (await unit_admin.delete(f"/resources/{big_room['id']}/equipment/999999")).status_code == 404
