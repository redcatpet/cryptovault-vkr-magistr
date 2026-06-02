"""Asset risk-group table.

Revision ID: 0005_asset_cluster
Revises: 0004_risk_profile
Create Date: 2026-04-29

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_asset_cluster"
down_revision: Union[str, None] = "0004_risk_profile"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asset_risk_groups",
        sa.Column("ticker", sa.String(length=32), primary_key=True),
        sa.Column("risk_group", sa.String(length=8), nullable=False),
        sa.Column("volatility_annualised", sa.Float(), nullable=False),
        sa.Column("sample_size_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at_run", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_asset_risk_groups_risk_group", "asset_risk_groups", ["risk_group"])


def downgrade() -> None:
    op.drop_index("ix_asset_risk_groups_risk_group", table_name="asset_risk_groups")
    op.drop_table("asset_risk_groups")
