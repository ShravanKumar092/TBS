"""add stripe checkout lifecycle records

Revision ID: a73c4dd164b2
Revises: c022b8951c5a
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a73c4dd164b2"
down_revision: Union[str, Sequence[str], None] = "c022b8951c5a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("bookings") as batch_op:
        batch_op.add_column(sa.Column("payment_expires_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("payments") as batch_op:
        batch_op.alter_column("provider_reference", existing_type=sa.String(length=100), nullable=True)
        batch_op.add_column(sa.Column("payment_intent_reference", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("refund_reference", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("checkout_url", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("currency", sa.String(length=3), nullable=False, server_default="usd"))
        batch_op.create_unique_constraint("uq_payments_payment_intent_reference", ["payment_intent_reference"])
        batch_op.create_unique_constraint("uq_payments_refund_reference", ["refund_reference"])
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider_event_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=120), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_event_id"),
    )


def downgrade() -> None:
    op.drop_table("webhook_events")
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint("uq_payments_refund_reference", type_="unique")
        batch_op.drop_constraint("uq_payments_payment_intent_reference", type_="unique")
        batch_op.drop_column("checkout_url")
        batch_op.drop_column("refund_reference")
        batch_op.drop_column("payment_intent_reference")
        batch_op.drop_column("currency")
        batch_op.alter_column("provider_reference", existing_type=sa.String(length=100), nullable=False)
    with op.batch_alter_table("bookings") as batch_op:
        batch_op.drop_column("payment_expires_at")
