from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, AsyncIterator
from uuid import uuid4

# Значения по умолчанию для изолированных unit-тестов (если локальный .env отсутствует)
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("CALENDAR_BASE_URL", "http://calendar.mock")
os.environ.setdefault("CALENDAR_CONNECT_TIMEOUT", "1.5")
os.environ.setdefault("CALENDAR_READ_TIMEOUT", "2.0")
os.environ.setdefault("CALENDAR_MAX_RETRIES", "2")
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-secret-key-min-16-chars")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_EXPIRE_MINUTES", "120")
os.environ.setdefault("OFFICE_TIMEZONE", "Europe/Moscow")
os.environ.setdefault("OFFICE_WORKDAY_START", "00:00")
os.environ.setdefault("OFFICE_WORKDAY_END", "24:00")
os.environ.setdefault("PENDING_EXPIRATION_MINUTES", "15")
os.environ.setdefault("EXPIRATION_CHECK_INTERVAL_SECONDS", "30")
os.environ.setdefault("MAX_ACTIVE_BOOKINGS_PER_USER", "5")

import httpx
import pytest_asyncio
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from src.clients.calendar import CalendarClient
from src.db.base import Base
from src.db.database import UnitOfWork
from src.dependencies import get_calendar_client, get_uow
from src.main import app
from src.models import User, UserRole
from src.security import hash_password

MSK = timezone(timedelta(hours=3))


@compiles(ExcludeConstraint, "sqlite")
def _compile_exclude_constraint_sqlite(_element: Any, _compiler: Any, **_kw: Any) -> str:
    return "CHECK (1 = 1)"


def make_mock_calendar_client() -> CalendarClient:
    def handler(request: httpx.Request) -> httpx.Response:
        day_str = request.url.path.strip("/")
        parsed = datetime.strptime(day_str, "%Y%m%d").date()
        is_weekend = parsed.weekday() >= 5
        return httpx.Response(200, text="1" if is_weekend else "0")

    http_client = httpx.AsyncClient(
        base_url="http://calendar.mock",
        transport=httpx.MockTransport(handler),
    )
    return CalendarClient(
        "http://calendar.mock",
        max_retries=1,
        client=http_client,
    )


def future_working_day(offset_days: int = 5) -> date:
    day = date.today() + timedelta(days=offset_days)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def booking_body(
    resource_id: int,
    *,
    hour: int = 10,
    minute: int = 0,
    duration_minutes: int = 60,
    day: date | None = None,
) -> dict[str, Any]:
    target_day = day or future_working_day()
    starts = datetime.combine(target_day, time(hour, minute), tzinfo=MSK)
    ends = starts + timedelta(minutes=duration_minutes)
    return {
        "resource_id": resource_id,
        "starts_at": starts.isoformat(),
        "ends_at": ends.isoformat(),
        "comment": "unit-test",
    }


def idem_headers() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


@pytest_asyncio.fixture
async def db_session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        async with session.begin():
            session.add_all(
                [
                    User(
                        username="alice",
                        password_hash=hash_password("alice-secret"),
                        role=UserRole.USER.value,
                    ),
                    User(
                        username="bob",
                        password_hash=hash_password("bob-secret"),
                        role=UserRole.USER.value,
                    ),
                    User(
                        username="admin",
                        password_hash=hash_password("admin-secret"),
                        role=UserRole.ADMIN.value,
                    ),
                ]
            )

    try:
        yield session_factory
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def unit_app(db_session_factory: async_sessionmaker[AsyncSession]):
    cal_client = make_mock_calendar_client()
    app.dependency_overrides[get_uow] = lambda: UnitOfWork(db_session_factory)
    app.dependency_overrides[get_calendar_client] = lambda: cal_client
    try:
        yield app
    finally:
        app.dependency_overrides.clear()
        await cal_client._client.aclose()


@pytest_asyncio.fixture
async def unit_anon(unit_app) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=unit_app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver/api/v1",
    ) as client:
        yield client


async def _auth_headers(client: httpx.AsyncClient, username: str, password: str) -> dict[str, str]:
    resp = await client.post("/auth/token", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest_asyncio.fixture
async def unit_alice(unit_app, unit_anon: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    headers = await _auth_headers(unit_anon, "alice", "alice-secret")
    transport = httpx.ASGITransport(app=unit_app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver/api/v1",
        headers=headers,
    ) as client:
        yield client


@pytest_asyncio.fixture
async def unit_bob(unit_app, unit_anon: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    headers = await _auth_headers(unit_anon, "bob", "bob-secret")
    transport = httpx.ASGITransport(app=unit_app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver/api/v1",
        headers=headers,
    ) as client:
        yield client


@pytest_asyncio.fixture
async def unit_admin(unit_app, unit_anon: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    headers = await _auth_headers(unit_anon, "admin", "admin-secret")
    transport = httpx.ASGITransport(app=unit_app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver/api/v1",
        headers=headers,
    ) as client:
        yield client

