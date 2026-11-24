# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# SPDX-License-Identifier: Apache-2.0

"""add compiled columns to catalog tables

Revision ID: a7c3e9d2f410
Revises: 5d2f8a1c7e40
Create Date: 2026-11-12 19:00:00.000000

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "a7c3e9d2f410"
down_revision: str | Sequence[str] | None = "5d2f8a1c7e40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable and not backfilled: null means "no baseline yet", and the first
    # semantic pass records the current columns without changing anything.
    op.add_column(
        "catalog_table",
        sa.Column("compiled_columns", postgresql.ARRAY(sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("catalog_table", "compiled_columns")
