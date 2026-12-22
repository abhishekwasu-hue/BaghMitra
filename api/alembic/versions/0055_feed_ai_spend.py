"""News AI monthly budget (owner 2026-12-22; `feed/spend.py`).

- `feed_ai_spend` (private, service-only): one row per AI answer of the news job with its
  billed tokens and cost at list price; the article step stops for the month at
  FEED_AI_NEWS_MONTHLY_BUDGET_USD.

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from bagmitra_api.db.rls import disable_private_rls, enable_private_rls

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None

SPEND = "feed_ai_spend"


def upgrade() -> None:
    op.create_table(
        SPEND,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job", sa.String(16), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("batch", sa.Boolean(), nullable=False),
        sa.Column("usd", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{SPEND}")),
    )
    op.create_index(op.f(f"ix_{SPEND}_created_at"), SPEND, ["created_at"])
    if op.get_bind().dialect.name == "postgresql":
        for stmt in enable_private_rls(SPEND):
            op.execute(stmt)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for stmt in disable_private_rls(SPEND):
            op.execute(stmt)
    op.drop_index(op.f(f"ix_{SPEND}_created_at"), table_name=SPEND)
    op.drop_table(SPEND)
