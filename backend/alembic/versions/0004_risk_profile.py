"""Risk profile table.

Revision ID: 0004_risk_profile
Revises: 0003_hardening_v2
Create Date: 2026-04-29

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_risk_profile"
down_revision: Union[str, None] = "0003_hardening_v2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "risk_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "profile_type",
            sa.Enum(
                "CONSERVATIVE",
                "MODERATE",
                "AGGRESSIVE",
                name="risk_profile_type",
            ),
            nullable=False,
        ),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.UniqueConstraint("user_id", name="uq_risk_profile_user"),
    )
    op.create_index("ix_risk_profiles_user_id", "risk_profiles", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_risk_profiles_user_id", table_name="risk_profiles")
    op.drop_table("risk_profiles")
    sa.Enum(name="risk_profile_type").drop(op.get_bind(), checkfirst=True)
