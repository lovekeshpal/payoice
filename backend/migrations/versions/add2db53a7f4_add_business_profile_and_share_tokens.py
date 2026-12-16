"""add business profile and share tokens

Revision ID: add2db53a7f4
Revises: e68cb241f882
Create Date: 2026-12-16 17:52:48.556791

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "add2db53a7f4"
down_revision: str | Sequence[str] | None = "e68cb241f882"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("businesses", sa.Column("address", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("phone", sa.String(length=20), nullable=True))
    op.add_column("businesses", sa.Column("email", sa.String(length=254), nullable=True))
    op.add_column("businesses", sa.Column("gstin", sa.String(length=15), nullable=True))
    op.add_column("businesses", sa.Column("upi_id", sa.String(length=100), nullable=True))

    op.add_column("invoices", sa.Column("share_token", sa.String(length=64), nullable=True))
    op.create_unique_constraint(
        op.f("uq_invoices_share_token"),
        "invoices",
        ["share_token"],
    )

    op.add_column("payments", sa.Column("share_token", sa.String(length=64), nullable=True))
    op.create_unique_constraint(
        op.f("uq_payments_share_token"),
        "payments",
        ["share_token"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("uq_payments_share_token"), "payments", type_="unique")
    op.drop_column("payments", "share_token")

    op.drop_constraint(op.f("uq_invoices_share_token"), "invoices", type_="unique")
    op.drop_column("invoices", "share_token")

    op.drop_column("businesses", "upi_id")
    op.drop_column("businesses", "gstin")
    op.drop_column("businesses", "email")
    op.drop_column("businesses", "phone")
    op.drop_column("businesses", "address")
