from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from src.models import Booking, BookingStatus, User
from src.tasks.bookings import expire_and_finish_bookings_once
from tests.unit.conftest import MSK, booking_body, future_working_day, idem_headers

pytestmark = pytest.mark.asyncio


async def test_ends_at_not_aligned_to_15_min_rejected(unit_admin, unit_alice) -> None:
    room = await unit_admin.post("/resources", json={"name": "Alpha", "capacity": 5})
    assert room.status_code == 201
    room_id = room.json()["id"]

    payload = booking_body(room_id, hour=10, minute=0, duration_minutes=17)
    resp = await unit_alice.post("/bookings", json=payload, headers=idem_headers())
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_confirmed_booking_can_be_cancelled(unit_admin, unit_alice) -> None:
    room = await unit_admin.post("/resources", json={"name": "Beta", "capacity": 8})
    room_id = room.json()["id"]

    payload = booking_body(room_id, hour=11)
    created = await unit_alice.post("/bookings", json=payload, headers=idem_headers())
    assert created.status_code == 201
    booking_id = created.json()["id"]

    confirmed = await unit_alice.post(f"/bookings/{booking_id}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"

    cancelled = await unit_alice.post(f"/bookings/{booking_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    rebooked = await unit_alice.post("/bookings", json=payload, headers=idem_headers())
    assert rebooked.status_code == 201


async def test_expired_pending_booking_is_cancelled_and_cannot_confirm(
    unit_admin, unit_alice, db_session_factory
) -> None:
    room = await unit_admin.post("/resources", json={"name": "Gamma", "capacity": 4})
    room_id = room.json()["id"]

    created = await unit_alice.post(
        "/bookings", json=booking_body(room_id, hour=12), headers=idem_headers()
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]

    async with db_session_factory() as session:
        async with session.begin():
            booking = await session.scalar(select(Booking).where(Booking.id == booking_id))
            assert booking is not None
            booking.created_at = datetime.now(timezone.utc) - timedelta(minutes=16)

    confirm_resp = await unit_alice.post(f"/bookings/{booking_id}/confirm")
    assert confirm_resp.status_code == 409
    assert confirm_resp.json()["error"]["code"] == "INVALID_STATE"

    # Повторный проход фоновой задачи безопасен и не ломает состояние
    expired, _ = await expire_and_finish_bookings_once(db_session_factory)
    assert expired == 0

    fetched = await unit_alice.get(f"/bookings/{booking_id}")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "cancelled"


async def test_finished_bookings_free_quota_and_map_status_for_api(
    unit_admin, unit_alice, db_session_factory
) -> None:
    room = await unit_admin.post("/resources", json={"name": "Delta", "capacity": 6})
    room_id = room.json()["id"]

    past_day = datetime.now(MSK).date() - timedelta(days=3)
    async with db_session_factory() as session:
        async with session.begin():
            alice_user = await session.scalar(select(User).where(User.username == "alice"))
            assert alice_user is not None
            for h in range(9, 14):
                s = datetime.combine(past_day, datetime.min.time(), tzinfo=MSK) + timedelta(hours=h)
                session.add(
                    Booking(
                        resource_id=room_id,
                        user_id=alice_user.id,
                        starts_at=s.astimezone(timezone.utc),
                        ends_at=(s + timedelta(hours=1)).astimezone(timezone.utc),
                        status=BookingStatus.CONFIRMED.value,
                        comment="past",
                        calendar_data_stale=False,
                        created_at=datetime.now(timezone.utc) - timedelta(days=4),
                    )
                )

    _, finished_count = await expire_and_finish_bookings_once(db_session_factory)
    assert finished_count == 5

    # После завершения 5 прошлых броней квота не блокирует новую будущую бронь
    new_resp = await unit_alice.post(
        "/bookings",
        json=booking_body(room_id, day=future_working_day(), hour=14),
        headers=idem_headers(),
    )
    assert new_resp.status_code == 201

    listing = await unit_alice.get("/bookings", params={"status": "confirmed"})
    assert listing.status_code == 200
    assert listing.json()["pagination"]["total"] == 5
    assert all(item["status"] == "confirmed" for item in listing.json()["data"])


async def test_user_cannot_view_other_users_bookings(unit_admin, unit_alice, unit_bob) -> None:
    room = await unit_admin.post("/resources", json={"name": "Epsilon", "capacity": 10})
    room_id = room.json()["id"]

    created = await unit_alice.post(
        "/bookings", json=booking_body(room_id, hour=15), headers=idem_headers()
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]

    bob_get = await unit_bob.get(f"/bookings/{booking_id}")
    assert bob_get.status_code == 403
    assert bob_get.json()["error"]["code"] == "FORBIDDEN"

    bob_list = await unit_bob.get("/bookings")
    assert bob_list.status_code == 200
    assert bob_list.json()["pagination"]["total"] == 0


async def test_admin_can_view_and_cancel_any_booking(
    unit_admin, unit_alice, unit_bob
) -> None:
    room = await unit_admin.post("/resources", json={"name": "Zeta", "capacity": 6})
    room_id = room.json()["id"]

    created = await unit_alice.post(
        "/bookings", json=booking_body(room_id, hour=16), headers=idem_headers()
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]

    # Обычный пользователь bob не может ни видеть, ни отменять чужую бронь
    assert (await unit_bob.get(f"/bookings/{booking_id}")).status_code == 403
    assert (await unit_bob.post(f"/bookings/{booking_id}/cancel")).status_code == 403

    # Администратор видит все брони и может отменить чужую бронь
    admin_list = await unit_admin.get("/bookings", params={"resource_id": room_id})
    assert admin_list.status_code == 200
    assert admin_list.json()["pagination"]["total"] == 1

    admin_get = await unit_admin.get(f"/bookings/{booking_id}")
    assert admin_get.status_code == 200

    admin_cancel = await unit_admin.post(f"/bookings/{booking_id}/cancel")
    assert admin_cancel.status_code == 200
    assert admin_cancel.json()["status"] == "cancelled"


async def test_configurable_office_workday_hours(
    unit_admin, unit_alice, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.config import settings

    monkeypatch.setattr(settings, "office_workday_start", "09:00")
    monkeypatch.setattr(settings, "office_workday_end", "18:00")

    room = await unit_admin.post("/resources", json={"name": "OfficeHoursRoom", "capacity": 5})
    room_id = room.json()["id"]
    day = future_working_day()

    # До начала рабочего дня (08:00-09:00) -> 422
    early = await unit_alice.post(
        "/bookings",
        json=booking_body(room_id, day=day, hour=8, duration_minutes=60),
        headers=idem_headers(),
    )
    assert early.status_code == 422
    assert early.json()["error"]["code"] == "VALIDATION_ERROR"

    # После окончания рабочего дня (17:30-18:30) -> 422
    late = await unit_alice.post(
        "/bookings",
        json=booking_body(room_id, day=day, hour=17, minute=30, duration_minutes=60),
        headers=idem_headers(),
    )
    assert late.status_code == 422
    assert late.json()["error"]["code"] == "VALIDATION_ERROR"

    # Внутри 09:00-18:00 -> 201
    ok = await unit_alice.post(
        "/bookings",
        json=booking_body(room_id, day=day, hour=10, duration_minutes=60),
        headers=idem_headers(),
    )
    assert ok.status_code == 201

    # /availability ограничен окном 09:00-18:00
    avail = await unit_alice.get(
        f"/resources/{room_id}/availability", params={"date": day.isoformat()}
    )
    assert avail.status_code == 200
    slots = avail.json()["slots"]
    assert len(slots) == 2
    assert slots[0]["starts_at"].endswith("T09:00:00+03:00")
    assert slots[0]["ends_at"].endswith("T10:00:00+03:00")
    assert slots[1]["starts_at"].endswith("T11:00:00+03:00")
    assert slots[1]["ends_at"].endswith("T18:00:00+03:00")


async def test_pagination_params_model_and_limits(unit_alice) -> None:
    default_resp = await unit_alice.get("/bookings")
    assert default_resp.status_code == 200
    assert default_resp.json()["pagination"]["limit"] == 20
    assert default_resp.json()["pagination"]["offset"] == 0

    capped_resp = await unit_alice.get("/bookings", params={"limit": 99999})
    assert capped_resp.status_code == 200
    assert capped_resp.json()["pagination"]["limit"] == 100

    neg_offset = await unit_alice.get("/bookings", params={"offset": -1})
    assert neg_offset.status_code == 422
    assert neg_offset.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_active_booking_limit_applies_across_different_rooms(
    unit_admin, unit_alice
) -> None:
    room_ids = []
    for idx in range(6):
        r = await unit_admin.post(
            "/resources", json={"name": f"QuotaRoom-{idx}", "capacity": 4}
        )
        assert r.status_code == 201
        room_ids.append(r.json()["id"])

    for idx in range(5):
        resp = await unit_alice.post(
            "/bookings",
            json=booking_body(room_ids[idx], hour=10),
            headers=idem_headers(),
        )
        assert resp.status_code == 201

    sixth = await unit_alice.post(
        "/bookings",
        json=booking_body(room_ids[5], hour=10),
        headers=idem_headers(),
    )
    assert sixth.status_code == 409
    assert sixth.json()["error"]["code"] == "BOOKING_LIMIT_REACHED"

