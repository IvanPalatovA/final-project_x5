"""Equipment extension: equipment and resource_equipment tables.

Revision ID: 0002_equipment_extension
Revises: 0001_initial_core
Create Date: 2026-12-21 20:31:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_equipment_extension"
down_revision: Union[str, None] = "0001_initial_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "equipment",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_equipment_code", "equipment", ["code"], unique=True)

    op.create_table(
        "resource_equipment",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("resource_id", sa.BigInteger(), nullable=False),
        sa.Column("equipment_id", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity >= 1 AND quantity <= 100", name="ck_resource_equipment_qty"),
        sa.ForeignKeyConstraint(["equipment_id"], ["equipment.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resource_id"], ["resources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("resource_id", "equipment_id", name="uq_resource_equipment"),
    )
    op.create_index(
        "ix_resource_equipment_equipment_id",
        "resource_equipment",
        ["equipment_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_resource_equipment_equipment_id", table_name="resource_equipment")
    op.drop_table("resource_equipment")
    op.drop_index("ix_equipment_code", table_name="equipment")
    op.drop_table("equipment")

