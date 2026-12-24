from __future__ import annotations

from src.db.database import UnitOfWork
from src.exceptions import AuthenticationError
from src.models import User
from src.repositories.user import UserRepository
from src.schemas.auth import TokenResponse
from src.security import create_access_token, decode_access_token, verify_password


class AuthService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def authenticate(self, *, username: str, password: str) -> TokenResponse:
        async with self._uow:
            repo = UserRepository(self._uow.session)
            user = await repo.get_by_username(username)
            if user is None or not verify_password(password, user.password_hash):
                raise AuthenticationError("Неверное имя пользователя или пароль")

        token = create_access_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
        )
        return TokenResponse(access_token=token)

    async def get_current_user(self, token: str) -> User:
        payload = decode_access_token(token)
        if payload is None:
            raise AuthenticationError("Недействительный или просроченный токен")

        try:
            user_id = int(str(payload["sub"]))
        except (TypeError, ValueError) as exc:
            raise AuthenticationError("Недействительный токен") from exc

        async with self._uow:
            repo = UserRepository(self._uow.session)
            user = await repo.get_by_id(user_id)
            if user is None:
                raise AuthenticationError("Пользователь не найден")
            return user

