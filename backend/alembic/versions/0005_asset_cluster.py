"""Asset cluster table.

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
        "asset_clusters",
        sa.Column("coin_id", sa.String(length=64), primary_key=True),
        sa.Column("cluster_id", sa.Integer(), nullable=False),
        sa.Column("cluster_label", sa.String(length=32), nullable=False),
        sa.Column("volatility_30d", sa.Float(), nullable=False),
        sa.Column("market_cap_log", sa.Float(), nullable=False),
        sa.Column("btc_correlation", sa.Float(), nullable=False),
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
    op.create_index("ix_asset_clusters_cluster_id", "asset_clusters", ["cluster_id"])
    op.create_index("ix_asset_clusters_cluster_label", "asset_clusters", ["cluster_label"])


def downgrade() -> None:
    op.drop_index("ix_asset_clusters_cluster_label", table_name="asset_clusters")
    op.drop_index("ix_asset_clusters_cluster_id", table_name="asset_clusters")
    op.drop_table("asset_clusters")
