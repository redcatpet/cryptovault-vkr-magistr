"""Default display currency is RUB.

Revision ID: 0006_default_currency_rub
Revises: 0005_asset_cluster
Create Date: 2026-06-02

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_default_currency_rub"
down_revision: Union[str, None] = "0005_asset_cluster"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE users SET display_currency = 'RUB' WHERE display_currency = 'USD'")
    with op.batch_alter_table("users") as batch:
        batch.alter_column(
            "display_currency",
            existing_type=sa.String(length=8),
            server_default="RUB",
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column(
            "display_currency",
            existing_type=sa.String(length=8),
            server_default="USD",
            existing_nullable=False,
        )
