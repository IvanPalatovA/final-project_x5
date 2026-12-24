from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from src.config import settings
from src.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("my-secret-pass")
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("my-secret-pass", hashed) is True
    assert verify_password("wrong-pass", hashed) is False
    assert verify_password("my-secret-pass", "broken-format") is False
    assert verify_password("my-secret-pass", "bcrypt$salt$digest") is False


def test_jwt_create_and_decode_edge_cases() -> None:
    token = create_access_token(user_id=42, username="alice", role="user")
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["username"] == "alice"
    assert payload["role"] == "user"

    assert decode_access_token("not.a.jwt") is None

    expired_token = jwt.encode(
        {
            "sub": "42",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(expired_token) is None

    no_sub_token = jwt.encode(
        {"username": "alice"},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(no_sub_token) is None


async def test_auth_token_endpoint_cases(unit_anon) -> None:
    ok = await unit_anon.post(
        "/auth/token", json={"username": "alice", "password": "alice-secret"}
    )
    assert ok.status_code == 200
    assert ok.json()["token_type"] == "bearer"
    assert ok.json()["access_token"]

    bad_pass = await unit_anon.post(
        "/auth/token", json={"username": "alice", "password": "wrong"}
    )
    assert bad_pass.status_code == 401
    assert bad_pass.json()["error"]["code"] == "UNAUTHORIZED"

    unknown_user = await unit_anon.post(
        "/auth/token", json={"username": "ghost", "password": "secret"}
    )
    assert unknown_user.status_code == 401
    assert unknown_user.json()["error"]["code"] == "UNAUTHORIZED"

    empty_fields = await unit_anon.post(
        "/auth/token", json={"username": "", "password": ""}
    )
    assert empty_fields.status_code == 422
    assert empty_fields.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_bearer_scheme_and_deleted_user_rejected(unit_anon) -> None:
    no_header = await unit_anon.get("/resources")
    assert no_header.status_code == 401
    assert no_header.json()["error"]["code"] == "UNAUTHORIZED"

    wrong_scheme = await unit_anon.get(
        "/resources", headers={"Authorization": "Basic YWxpY2U6c2VjcmV0"}
    )
    assert wrong_scheme.status_code == 401

    ghost_token = create_access_token(user_id=999999, username="ghost", role="user")
    ghost_resp = await unit_anon.get(
        "/resources", headers={"Authorization": f"Bearer {ghost_token}"}
    )
    assert ghost_resp.status_code == 401
    assert ghost_resp.json()["error"]["code"] == "UNAUTHORIZED"
