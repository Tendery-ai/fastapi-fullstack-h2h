"""Add archived_at to Item

Revision ID: b7c4e1a9d2f3
Revises: fe56fa70289e
Create Date: 2026-12-08 09:45:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7c4e1a9d2f3'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    # Nullable with no default: every existing item stays active.
    op.add_column('item', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('item', 'archived_at')
