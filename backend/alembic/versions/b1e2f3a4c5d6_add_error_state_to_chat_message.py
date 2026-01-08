"""add error_state column to chat_message

Revision ID: b1e2f3a4c5d6
Revises: a3c1a7904cd0
Create Date: 2025-01-08

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "b1e2f3a4c5d6"
down_revision = "a3c1a7904cd0"
branch_labels: None = None
depends_on: None = None


def upgrade() -> None:
    op.add_column(
        "chat_message",
        sa.Column("error_state", sa.String(50), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_message", "error_state")
