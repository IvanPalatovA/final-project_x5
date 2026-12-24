from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class BookingStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    FINISHED = "finished"


class Booking(Base):
    """Бронь переговорной комнаты."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_bookings_valid_interval"),
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'finished')",
            name="ck_bookings_status",
        ),
        ExcludeConstraint(
            (Column("resource_id"), "="),
            (func.tstzrange(Column("starts_at"), Column("ends_at"), "[)"), "&&"),
            name="uq_bookings_no_overlap",
            where=text("status IN ('pending', 'confirmed')"),
            using="gist",
        ),
        Index("ix_bookings_user_starts", "user_id", "starts_at"),
        Index("ix_bookings_user_created", "user_id", "created_at"),
        Index("ix_bookings_resource_status_starts", "resource_id", "status", "starts_at"),
        Index("ix_bookings_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    resource_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("resources.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=BookingStatus.PENDING.value,
    )
    comment: Mapped[str | None] = mapped_column(String(500), nullable=True)
    calendar_data_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

