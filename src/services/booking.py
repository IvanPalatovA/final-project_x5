from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError

from src.clients.calendar import CalendarClient
from src.config import settings
from src.db.database import UnitOfWork
from src.exceptions import (
    BadRequestError,
    BookingLimitReachedError,
    ErrorDetailItem,
    ForbiddenError,
    IdempotencyMismatchError,
    InvalidStateError,
    NonWorkingDayError,
    NotFoundError,
    ResourceInactiveError,
    SlotTakenError,
    ValidationDomainError,
)
from src.models import BookingStatus, User, UserRole
from src.repositories.booking import BookingRepository
from src.repositories.idempotency import IdempotencyRepository
from src.repositories.resource import ResourceRepository
from src.schemas.booking import (
    BookingListResponse,
    BookingResponse,
    CreateBookingRequest,
)
from src.schemas.common import PaginationSchema
from src.services.time_utils import ensure_utc, parse_workday_bounds

OFFICE_TZ = ZoneInfo(settings.office_timezone)
ALLOWED_SORTS = {"starts_at", "-starts_at", "created_at", "-created_at"}


def _compute_request_hash(
    *,
    resource_id: int,
    starts_utc: datetime,
    ends_utc: datetime,
    comment: str | None,
) -> str:
    payload = {
        "resource_id": resource_id,
        "starts_at": starts_utc.isoformat(),
        "ends_at": ends_utc.isoformat(),
        "comment": comment,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class BookingService:
    def __init__(
        self,
        uow: UnitOfWork,
        calendar_client: CalendarClient | None = None,
    ) -> None:
        self._uow = uow
        self._calendar_client = calendar_client

    @staticmethod
    def validate_time_window(
        *,
        starts_utc: datetime,
        ends_utc: datetime,
        now_utc: datetime,
    ) -> None:
        details: list[ErrorDetailItem] = []

        starts_local = starts_utc.astimezone(OFFICE_TZ)
        ends_local = ends_utc.astimezone(OFFICE_TZ)

        if ends_utc <= starts_utc:
            details.append(
                ErrorDetailItem(
                    field="ends_at",
                    issue="business_rule",
                    message="Время окончания должно быть строго позже времени начала",
                )
            )
        else:
            duration = ends_utc - starts_utc
            if duration < timedelta(minutes=15):
                details.append(
                    ErrorDetailItem(
                        field="ends_at",
                        issue="business_rule",
                        message="Минимальная длительность брони — 15 минут",
                    )
                )
            if duration > timedelta(hours=8):
                details.append(
                    ErrorDetailItem(
                        field="ends_at",
                        issue="business_rule",
                        message="Максимальная длительность брони — 8 часов",
                    )
                )

        if starts_utc <= now_utc:
            details.append(
                ErrorDetailItem(
                    field="starts_at",
                    issue="business_rule",
                    message="Бронировать можно только будущее время",
                )
            )

        if (
            starts_local.second != 0
            or starts_local.microsecond != 0
            or starts_local.minute % 15 != 0
        ):
            details.append(
                ErrorDetailItem(
                    field="starts_at",
                    issue="business_rule",
                    message="Начало брони должно быть кратно 15 минутам",
                )
            )

        if (
            ends_local.second != 0
            or ends_local.microsecond != 0
            or ends_local.minute % 15 != 0
        ):
            details.append(
                ErrorDetailItem(
                    field="ends_at",
                    issue="business_rule",
                    message="Окончание брони должно быть кратно 15 минутам",
                )
            )

        work_start_td, work_end_td = parse_workday_bounds(
            settings.office_workday_start,
            settings.office_workday_end,
        )
        if not (work_start_td == timedelta(0) and work_end_td == timedelta(hours=24)):
            day_midnight = datetime.combine(
                starts_local.date(),
                datetime.min.time(),
                tzinfo=OFFICE_TZ,
            )
            window_start = day_midnight + work_start_td
            window_end = day_midnight + work_end_td
            if starts_local < window_start:
                details.append(
                    ErrorDetailItem(
                        field="starts_at",
                        issue="business_rule",
                        message=f"Бронирование доступно не ранее {settings.office_workday_start}",
                    )
                )
            if ends_local > window_end:
                details.append(
                    ErrorDetailItem(
                        field="ends_at",
                        issue="business_rule",
                        message=f"Бронирование должно заканчиваться не позднее {settings.office_workday_end}",
                    )
                )

        if details:
            raise ValidationDomainError("Некорректные данные запроса", details=details)

    async def _check_working_days(
        self, *, starts_utc: datetime, ends_utc: datetime
    ) -> bool:
        if self._calendar_client is None:
            raise RuntimeError("CalendarClient is required for create_booking")

        starts_local = starts_utc.astimezone(OFFICE_TZ)
        ends_local = ends_utc.astimezone(OFFICE_TZ)
        first_day = starts_local.date()
        last_day = (ends_local - timedelta(microseconds=1)).date()

        calendar_data_stale = False
        current_day = first_day
        while current_day <= last_day:
            result = await self._calendar_client.is_working_day(current_day)
            if not result.is_working:
                raise NonWorkingDayError(
                    "Бронировать можно только в рабочий день",
                    details=[
                        ErrorDetailItem(
                            field="starts_at",
                            issue="business_rule",
                            message=f"Дата {current_day.isoformat()} является выходным или праздничным днём",
                        )
                    ],
                )
            calendar_data_stale = calendar_data_stale or result.stale
            current_day += timedelta(days=1)

        return calendar_data_stale

    async def create_booking(
        self,
        *,
        current_user: User,
        data: CreateBookingRequest,
        idempotency_key: str,
    ) -> BookingResponse:
        starts_utc = ensure_utc(data.starts_at, OFFICE_TZ)
        ends_utc = ensure_utc(data.ends_at, OFFICE_TZ)
        request_hash = _compute_request_hash(
            resource_id=data.resource_id,
            starts_utc=starts_utc,
            ends_utc=ends_utc,
            comment=data.comment,
        )

        # Предварительная проверка идемпотентности до сетевого вызова календаря
        async with self._uow:
            idem_repo = IdempotencyRepository(self._uow.session)
            existing = await idem_repo.get_by_user_and_key(
                user_id=current_user.id,
                key=idempotency_key,
            )
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise IdempotencyMismatchError(
                        "Ключ идемпотентности уже использован с другими параметрами"
                    )
                return BookingResponse.model_validate(existing.response_body)

        now_utc = datetime.now(timezone.utc)
        self.validate_time_window(
            starts_utc=starts_utc,
            ends_utc=ends_utc,
            now_utc=now_utc,
        )

        # Внешний HTTP-вызов к календарю выполняется вне транзакции БД
        calendar_data_stale = await self._check_working_days(
            starts_utc=starts_utc,
            ends_utc=ends_utc,
        )

        try:
            async with self._uow:
                idem_repo = IdempotencyRepository(self._uow.session)
                existing = await idem_repo.get_by_user_and_key(
                    user_id=current_user.id,
                    key=idempotency_key,
                )
                if existing is not None:
                    if existing.request_hash != request_hash:
                        raise IdempotencyMismatchError(
                            "Ключ идемпотентности уже использован с другими параметрами"
                        )
                    return BookingResponse.model_validate(existing.response_body)

                res_repo = ResourceRepository(self._uow.session)
                resource = await res_repo.get_by_id(data.resource_id)
                if resource is None:
                    raise NotFoundError("Переговорка не найдена")
                if not resource.is_active:
                    raise ResourceInactiveError("Переговорка неактивна")

                booking_repo = BookingRepository(self._uow.session)
                active_count = await booking_repo.count_active_by_user(
                    current_user.id, data.resource_id, now_utc
                )
                if active_count >= settings.max_active_bookings_per_user:
                    raise BookingLimitReachedError(
                        f"У сотрудника не может быть больше {settings.max_active_bookings_per_user} активных броней"
                    )

                if await booking_repo.has_overlapping(
                    resource_id=data.resource_id,
                    starts_at=starts_utc,
                    ends_at=ends_utc,
                ):
                    raise SlotTakenError("Это время уже занято")

                booking = await booking_repo.create(
                    resource_id=data.resource_id,
                    user_id=current_user.id,
                    starts_at=starts_utc,
                    ends_at=ends_utc,
                    comment=data.comment,
                    calendar_data_stale=calendar_data_stale,
                )
                response = BookingResponse.model_validate(booking)
                await idem_repo.create(
                    user_id=current_user.id,
                    key=idempotency_key,
                    request_hash=request_hash,
                    booking_id=booking.id,
                    response_status=201,
                    response_body=response.model_dump(mode="json"),
                )
                return response
        except IntegrityError as exc:
            # Гонка двух параллельных запросов с одинаковым Idempotency-Key
            async with self._uow:
                idem_repo = IdempotencyRepository(self._uow.session)
                existing = await idem_repo.get_by_user_and_key(
                    user_id=current_user.id,
                    key=idempotency_key,
                )
                if existing is not None:
                    if existing.request_hash != request_hash:
                        raise IdempotencyMismatchError(
                            "Ключ идемпотентности уже использован с другими параметрами"
                        ) from exc
                    return BookingResponse.model_validate(existing.response_body)
            raise

    async def list_bookings(
        self,
        *,
        current_user: User,
        limit: int,
        offset: int,
        resource_id: int | None = None,
        status: str | None = None,
        starts_from: datetime | None = None,
        starts_to: datetime | None = None,
        sort: str = "starts_at",
    ) -> BookingListResponse:
        if sort not in ALLOWED_SORTS:
            raise BadRequestError(f"Недопустимое значение параметра sort: {sort}")

        effective_limit = min(limit, 100)
        from_utc = ensure_utc(starts_from, OFFICE_TZ) if starts_from is not None else None
        to_utc = ensure_utc(starts_to, OFFICE_TZ) if starts_to is not None else None

        visible_user_id = (
            None if current_user.role == UserRole.ADMIN.value else current_user.id
        )
        async with self._uow:
            repo = BookingRepository(self._uow.session)
            rows, total = await repo.list_bookings(
                user_id=visible_user_id,
                limit=effective_limit,
                offset=offset,
                resource_id=resource_id,
                status=status,
                starts_from=from_utc,
                starts_to=to_utc,
                sort=sort,
            )
            data = [BookingResponse.model_validate(b) for b in rows]

        return BookingListResponse(
            data=data,
            pagination=PaginationSchema(
                total=total,
                limit=effective_limit,
                offset=offset,
                has_more=(offset + len(data)) < total,
            ),
        )

    async def get_booking(
        self, *, current_user: User, booking_id: int
    ) -> BookingResponse:
        async with self._uow:
            repo = BookingRepository(self._uow.session)
            booking = await repo.get_by_id(booking_id)
            if booking is None:
                raise NotFoundError("Бронь не найдена")
            if (
                current_user.role != UserRole.ADMIN.value
                and booking.user_id != current_user.id
            ):
                raise ForbiddenError("Операция доступна только владельцу брони")
            return BookingResponse.model_validate(booking)

    async def confirm_booking(
        self, *, current_user: User, booking_id: int
    ) -> BookingResponse:
        expired_pending = False
        now_utc = datetime.now(timezone.utc)

        async with self._uow:
            repo = BookingRepository(self._uow.session)
            booking = await repo.get_by_id(booking_id)
            if booking is None:
                raise NotFoundError("Бронь не найдена")
            if booking.user_id != current_user.id:
                raise ForbiddenError("Операция доступна только владельцу брони")
            if booking.status != BookingStatus.PENDING.value:
                raise InvalidStateError(
                    f"Нельзя подтвердить бронь в статусе '{booking.status}'"
                )

            expires_at = ensure_utc(booking.created_at) + timedelta(
                minutes=settings.pending_expiration_minutes
            )
            if expires_at <= now_utc:
                booking.status = BookingStatus.CANCELLED.value
                expired_pending = True
            else:
                booking.status = BookingStatus.CONFIRMED.value
                result = BookingResponse.model_validate(booking)

        if expired_pending:
            raise InvalidStateError("Время подтверждения брони истекло")
        return result

    async def cancel_booking(
        self, *, current_user: User, booking_id: int
    ) -> BookingResponse:
        async with self._uow:
            repo = BookingRepository(self._uow.session)
            booking = await repo.get_by_id(booking_id)
            if booking is None:
                raise NotFoundError("Бронь не найдена")
            if (
                current_user.role != UserRole.ADMIN.value
                and booking.user_id != current_user.id
            ):
                raise ForbiddenError("Операция доступна только владельцу брони")
            if booking.status not in (
                BookingStatus.PENDING.value,
                BookingStatus.CONFIRMED.value,
            ):
                raise InvalidStateError(
                    f"Нельзя отменить бронь в статусе '{booking.status}'"
                )
            booking.status = BookingStatus.CANCELLED.value
            return BookingResponse.model_validate(booking)

