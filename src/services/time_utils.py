from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def parse_hhmm_to_minutes(value: str) -> int:
    """Преобразует строку времени 'HH:MM' (включая '24:00') в минуты от начала суток."""
    parts = value.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError(f"Ожидается формат времени HH:MM, получено: {value!r}")
    hours, minutes = int(parts[0]), int(parts[1])
    if hours == 24 and minutes == 0:
        return 24 * 60
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"Некорректное время суток: {value!r}")
    return hours * 60 + minutes


def parse_workday_bounds(start_hhmm: str, end_hhmm: str) -> tuple[timedelta, timedelta]:
    """Возвращает смещения начала и конца рабочего дня офиса от 00:00."""
    start_m = parse_hhmm_to_minutes(start_hhmm)
    end_m = parse_hhmm_to_minutes(end_hhmm)
    if start_m >= end_m:
        raise ValueError("office_workday_start должно быть строго меньше office_workday_end")
    return timedelta(minutes=start_m), timedelta(minutes=end_m)


def ensure_utc(dt: datetime, default_tz: ZoneInfo | timezone = timezone.utc) -> datetime:
    """Гарантирует timezone-aware datetime в UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=default_tz).astimezone(timezone.utc)
    return dt.astimezone(timezone.utc)

