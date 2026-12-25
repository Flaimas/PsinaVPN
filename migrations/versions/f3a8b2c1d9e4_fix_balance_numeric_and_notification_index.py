"""fix: balance numeric type and notification sent_at/index

Revision ID: f3a8b2c1d9e4
Revises: e83f7651e1ae
Create Date: 2026-12-25 14:50:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3a8b2c1d9e4"
down_revision: str | Sequence[str] | None = "e83f7651e1ae"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "users",
        "balance",
        existing_type=sa.DOUBLE_PRECISION(precision=53),
        type_=sa.Numeric(precision=10, scale=2),
        server_default="0.00",
        postgresql_using="ROUND(balance::numeric, 2)",
        existing_nullable=False,
    )
    op.alter_column(
        "subscription_notifications",
        "sent_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=None,
        existing_nullable=True,
    )
    op.create_index(
        "ix_subscription_notifications_status_id",
        "subscription_notifications",
        ["status", "id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_subscription_notifications_status_id",
        table_name="subscription_notifications",
    )
    op.alter_column(
        "subscription_notifications",
        "sent_at",
        existing_type=sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        existing_nullable=True,
    )
    op.alter_column(
        "users",
        "balance",
        existing_type=sa.Numeric(precision=10, scale=2),
        type_=sa.DOUBLE_PRECISION(precision=53),
        server_default="0.0",
        postgresql_using="balance::double precision",
        existing_nullable=False,
    )
