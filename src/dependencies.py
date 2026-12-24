from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.clients.calendar import CalendarClient
from src.db.database import SessionFactory, UnitOfWork
from src.exceptions import AuthenticationError
from src.models import User
from src.schemas.common import PaginationParams
from src.services.auth import AuthService
from src.services.booking import BookingService
from src.services.equipment import EquipmentService
from src.services.resource import ResourceService

bearer_scheme = HTTPBearer(auto_error=False)


def get_uow() -> UnitOfWork:
    return UnitOfWork(SessionFactory)


def get_calendar_client(request: Request) -> CalendarClient:
    return request.app.state.calendar_client


UoWDep = Annotated[UnitOfWork, Depends(get_uow)]
CalendarClientDep = Annotated[CalendarClient, Depends(get_calendar_client)]


def get_auth_service(uow: UoWDep) -> AuthService:
    return AuthService(uow)


def get_resource_service(uow: UoWDep) -> ResourceService:
    return ResourceService(uow)


def get_booking_service(
    uow: UoWDep,
    calendar_client: CalendarClientDep,
) -> BookingService:
    return BookingService(uow, calendar_client=calendar_client)


def get_equipment_service(uow: UoWDep) -> EquipmentService:
    return EquipmentService(uow)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
ResourceServiceDep = Annotated[ResourceService, Depends(get_resource_service)]
BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]
EquipmentServiceDep = Annotated[EquipmentService, Depends(get_equipment_service)]

BearerCredentialsDep = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]


async def get_current_user(
    credentials: BearerCredentialsDep,
    auth_service: AuthServiceDep,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Токен отсутствует или недействителен")
    return await auth_service.get_current_user(credentials.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
PaginationDep = Annotated[PaginationParams, Depends()]
IdempotencyKeyHeader = Annotated[
    UUID,
    Header(
        ...,
        alias="Idempotency-Key",
        description=(
            "Уникальный ключ одной логической попытки создания брони. "
            "Клиент генерирует его сам и переиспользует при повторе после сетевого сбоя."
        ),
    ),
]
