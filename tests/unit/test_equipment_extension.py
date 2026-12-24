from __future__ import annotations

import pytest

from tests.unit.conftest import booking_body, idem_headers

pytestmark = pytest.mark.asyncio


async def test_only_admin_can_create_and_assign_equipment(unit_admin, unit_alice) -> None:
    room = await unit_admin.post("/resources", json={"name": "EqRoom1", "capacity": 6})
    room_id = room.json()["id"]

    alice_create = await unit_alice.post(
        "/equipment", json={"code": "projector", "name": "Проектор"}
    )
    assert alice_create.status_code == 403
    assert alice_create.json()["error"]["code"] == "FORBIDDEN"

    admin_create = await unit_admin.post(
        "/equipment", json={"code": "projector", "name": "Проектор"}
    )
    assert admin_create.status_code == 201
    assert "Location" in admin_create.headers
    eq_id = admin_create.json()["id"]

    alice_assign = await unit_alice.post(
        f"/resources/{room_id}/equipment",
        json={"equipment_id": eq_id, "quantity": 1},
    )
    assert alice_assign.status_code == 403

    admin_assign = await unit_admin.post(
        f"/resources/{room_id}/equipment",
        json={"equipment_id": eq_id, "quantity": 2},
    )
    assert admin_assign.status_code == 201
    assert admin_assign.json()["code"] == "projector"
    assert admin_assign.json()["quantity"] == 2


async def test_duplicate_equipment_code_is_conflict_409(unit_admin) -> None:
    first = await unit_admin.post("/equipment", json={"code": "vks", "name": "ВКС"})
    assert first.status_code == 201

    second = await unit_admin.post("/equipment", json={"code": "vks", "name": "Другая ВКС"})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "EQUIPMENT_ALREADY_EXISTS"


async def test_assign_same_equipment_twice_is_conflict_409(unit_admin) -> None:
    room = await unit_admin.post("/resources", json={"name": "EqRoom2", "capacity": 4})
    room_id = room.json()["id"]
    eq = await unit_admin.post("/equipment", json={"code": "board", "name": "Маркерная доска"})
    eq_id = eq.json()["id"]

    first = await unit_admin.post(
        f"/resources/{room_id}/equipment", json={"equipment_id": eq_id}
    )
    assert first.status_code == 201

    second = await unit_admin.post(
        f"/resources/{room_id}/equipment", json={"equipment_id": eq_id}
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "EQUIPMENT_ALREADY_ASSIGNED"


async def test_filter_resources_by_multiple_equipment_codes(unit_admin, unit_alice) -> None:
    r1 = (await unit_admin.post("/resources", json={"name": "FullRoom", "capacity": 12})).json()
    r2 = (await unit_admin.post("/resources", json={"name": "BasicRoom", "capacity": 4})).json()

    proj = (await unit_admin.post("/equipment", json={"code": "projector", "name": "Проектор"})).json()
    vks = (await unit_admin.post("/equipment", json={"code": "vks", "name": "ВКС"})).json()

    await unit_admin.post(f"/resources/{r1['id']}/equipment", json={"equipment_id": proj["id"]})
    await unit_admin.post(f"/resources/{r1['id']}/equipment", json={"equipment_id": vks["id"]})
    await unit_admin.post(f"/resources/{r2['id']}/equipment", json={"equipment_id": proj["id"]})

    both = await unit_alice.get(
        "/equipment/resources", params=[("code", "projector"), ("code", "vks")]
    )
    assert both.status_code == 200
    assert both.json()["pagination"]["total"] == 1
    assert both.json()["data"][0]["resource"]["id"] == r1["id"]
    assert {e["code"] for e in both.json()["data"][0]["equipment"]} == {"projector", "vks"}

    proj_only = await unit_alice.get("/equipment/resources", params={"code": "projector"})
    assert proj_only.status_code == 200
    assert proj_only.json()["pagination"]["total"] == 2


async def test_cannot_detach_equipment_when_resource_has_active_booking_409(
    unit_admin, unit_alice
) -> None:
    room = (await unit_admin.post("/resources", json={"name": "BookedEqRoom", "capacity": 6})).json()
    eq = (await unit_admin.post("/equipment", json={"code": "mic", "name": "Спикерфон"})).json()
    await unit_admin.post(f"/resources/{room['id']}/equipment", json={"equipment_id": eq["id"]})

    booking = await unit_alice.post(
        "/bookings", json=booking_body(room["id"], hour=10), headers=idem_headers()
    )
    assert booking.status_code == 201
    booking_id = booking.json()["id"]

    detach_conflict = await unit_admin.delete(
        f"/resources/{room['id']}/equipment/{eq['id']}"
    )
    assert detach_conflict.status_code == 409
    assert detach_conflict.json()["error"]["code"] == "EQUIPMENT_IN_USE"

    cancel = await unit_alice.post(f"/bookings/{booking_id}/cancel")
    assert cancel.status_code == 200

    detach_ok = await unit_admin.delete(f"/resources/{room['id']}/equipment/{eq['id']}")
    assert detach_ok.status_code == 204


async def test_cannot_delete_equipment_when_used_by_booked_resource_409(
    unit_admin, unit_alice
) -> None:
    room = (await unit_admin.post("/resources", json={"name": "DelEqRoom", "capacity": 6})).json()
    eq = (await unit_admin.post("/equipment", json={"code": "tv", "name": "ТВ-панель"})).json()
    await unit_admin.post(f"/resources/{room['id']}/equipment", json={"equipment_id": eq["id"]})

    booking = await unit_alice.post(
        "/bookings", json=booking_body(room["id"], hour=13), headers=idem_headers()
    )
    assert booking.status_code == 201
    booking_id = booking.json()["id"]

    del_conflict = await unit_admin.delete(f"/equipment/{eq['id']}")
    assert del_conflict.status_code == 409
    assert del_conflict.json()["error"]["code"] == "EQUIPMENT_IN_USE"

    await unit_alice.post(f"/bookings/{booking_id}/cancel")

    del_ok = await unit_admin.delete(f"/equipment/{eq['id']}")
    assert del_ok.status_code == 204


async def test_partial_remove_equipment_quantity_from_resource(
    unit_admin, unit_alice
) -> None:
    room = (await unit_admin.post("/resources", json={"name": "QtyRoom", "capacity": 8})).json()
    eq = (await unit_admin.post("/equipment", json={"code": "chair", "name": "Кресло"})).json()
    await unit_admin.post(
        f"/resources/{room['id']}/equipment",
        json={"equipment_id": eq["id"], "quantity": 3},
    )

    # Нельзя удалить больше, чем есть (4 > 3) -> 409 INVALID_STATE
    too_many = await unit_admin.delete(
        f"/resources/{room['id']}/equipment/{eq['id']}",
        params={"quantity": 4},
    )
    assert too_many.status_code == 409
    assert too_many.json()["error"]["code"] == "INVALID_STATE"

    # Бронь на переговорку: частичное снятие (3 -> 2) разрешено, т.к. оборудование остаётся
    booking = await unit_alice.post(
        "/bookings", json=booking_body(room["id"], hour=11), headers=idem_headers()
    )
    assert booking.status_code == 201
    booking_id = booking.json()["id"]

    partial = await unit_admin.delete(
        f"/resources/{room['id']}/equipment/{eq['id']}",
        params={"quantity": 1},
    )
    assert partial.status_code == 204

    items = (await unit_alice.get(f"/resources/{room['id']}/equipment")).json()
    assert len(items) == 1 and items[0]["quantity"] == 2

    # Полное снятие оставшихся 2 при активной брони запрещено (409 EQUIPMENT_IN_USE)
    remove_last_blocked = await unit_admin.delete(
        f"/resources/{room['id']}/equipment/{eq['id']}",
        params={"quantity": 2},
    )
    assert remove_last_blocked.status_code == 409
    assert remove_last_blocked.json()["error"]["code"] == "EQUIPMENT_IN_USE"

    # После отмены брони оставшиеся 2 удаляются полностью
    await unit_alice.post(f"/bookings/{booking_id}/cancel")
    remove_last_ok = await unit_admin.delete(
        f"/resources/{room['id']}/equipment/{eq['id']}",
        params={"quantity": 2},
    )
    assert remove_last_ok.status_code == 204
    assert (await unit_alice.get(f"/resources/{room['id']}/equipment")).json() == []

