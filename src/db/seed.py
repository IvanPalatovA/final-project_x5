from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from src.db.database import SessionFactory, engine
from src.models import User, UserRole
from src.security import hash_password

logger = logging.getLogger(__name__)

INITIAL_USERS = [
    ("alice", "alice-secret", UserRole.USER.value),
    ("bob", "bob-secret", UserRole.USER.value),
    ("admin", "admin-secret", UserRole.ADMIN.value),
]


async def seed_initial_users() -> None:
    """Идемпотентно создаёт начальных пользователей alice, bob и admin."""
    try:
        async with SessionFactory() as session:
            async with session.begin():
                for username, raw_password, role in INITIAL_USERS:
                    existing = await session.scalar(
                        select(User).where(User.username == username)
                    )
                    if existing is None:
                        session.add(
                            User(
                                username=username,
                                password_hash=hash_password(raw_password),
                                role=role,
                            )
                        )
                        logger.info("Seeded user %s (%s)", username, role)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_initial_users())

