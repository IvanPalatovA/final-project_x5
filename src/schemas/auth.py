from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    username: str = Field(
        min_length=1,
        max_length=64,
        description="Логин пользователя",
        examples=["alice"],
    )
    password: str = Field(
        min_length=1,
        max_length=128,
        description="Пароль пользователя",
    )


class TokenResponse(BaseModel):
    access_token: str = Field(
        min_length=1,
        description="Подписанный JWT access-токен",
    )
    token_type: Literal["bearer"] = Field(
        default="bearer",
        description="Схема авторизации токена",
    )
