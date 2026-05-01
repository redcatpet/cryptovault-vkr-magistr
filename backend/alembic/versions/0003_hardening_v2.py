"""Hardening v2: token_version, wider Numeric, encrypted totp_secret,
threshold_currency on alerts, hashed challenge_id.

Revision ID: 0003_hardening_v2
Revises: 0002_auth_hardening
Create Date: 2026-04-17

"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_hardening_v2"
down_revision: Union[str, None] = "0002_auth_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Users ---
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    # Move from plaintext totp_secret to encrypted; the old column was unused in
    # production data so we simply replace it.
    op.add_column("users", sa.Column("totp_secret_encrypted", sa.String(length=512), nullable=True))
    op.drop_column("users", "totp_secret")

    # --- Alerts ---
    op.add_column(
        "alerts",
        sa.Column("threshold_currency", sa.String(length=8), nullable=False, server_default="usd"),
    )
    # Widen numeric precision on alert thresholds.
    with op.batch_alter_table("alerts") as batch:
        batch.alter_column("threshold_price", type_=sa.Numeric(36, 18))
        batch.alter_column("triggered_price", type_=sa.Numeric(36, 18))

    # --- Holdings / Transactions ---
    with op.batch_alter_table("holdings") as batch:
        batch.alter_column("quantity", type_=sa.Numeric(36, 18))
        batch.alter_column("avg_buy_price", type_=sa.Numeric(36, 18))
        batch.alter_column("total_cost", type_=sa.Numeric(36, 18))
    with op.batch_alter_table("transactions") as batch:
        batch.alter_column("quantity", type_=sa.Numeric(36, 18))
        batch.alter_column("price", type_=sa.Numeric(36, 18))
        batch.alter_column("fee", type_=sa.Numeric(36, 18))

    # --- Login challenges: rename challenge_id → challenge_id_hash ---
    with op.batch_alter_table("login_challenges") as batch:
        batch.alter_column("challenge_id", new_column_name="challenge_id_hash")


def downgrade() -> None:
    with op.batch_alter_table("login_challenges") as batch:
        batch.alter_column("challenge_id_hash", new_column_name="challenge_id")

    with op.batch_alter_table("transactions") as batch:
        batch.alter_column("quantity", type_=sa.Numeric(28, 10))
        batch.alter_column("price", type_=sa.Numeric(28, 10))
        batch.alter_column("fee", type_=sa.Numeric(28, 10))
    with op.batch_alter_table("holdings") as batch:
        batch.alter_column("quantity", type_=sa.Numeric(28, 10))
        batch.alter_column("avg_buy_price", type_=sa.Numeric(28, 10))
        batch.alter_column("total_cost", type_=sa.Numeric(28, 10))
    with op.batch_alter_table("alerts") as batch:
        batch.alter_column("triggered_price", type_=sa.Numeric(28, 10))
        batch.alter_column("threshold_price", type_=sa.Numeric(28, 10))
    op.drop_column("alerts", "threshold_currency")

    op.add_column("users", sa.Column("totp_secret", sa.String(length=64), nullable=True))
    op.drop_column("users", "totp_secret_encrypted")
    op.drop_column("users", "token_version")
