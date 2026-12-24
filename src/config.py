from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения, загружаемые строго из окружения / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(min_length=1)

    calendar_base_url: str = Field(min_length=1)
    calendar_connect_timeout: float = Field(gt=0)
    calendar_read_timeout: float = Field(gt=0)
    calendar_max_retries: int = Field(ge=0)

    jwt_secret_key: str = Field(min_length=16)
    jwt_algorithm: str = Field(min_length=1)
    jwt_expire_minutes: int = Field(ge=1)

    office_timezone: str = Field(min_length=1)
    office_workday_start: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    office_workday_end: str = Field(pattern=r"^(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)$")
    pending_expiration_minutes: int = Field(ge=1)
    expiration_check_interval_seconds: float = Field(gt=0)
    max_active_bookings_per_user: int = Field(ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
