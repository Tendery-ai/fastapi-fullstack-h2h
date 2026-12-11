"""Add is_archived and archived_at to Item

Revision ID: a7c3d1e5b9f2
Revises: fe56fa70289e
Create Date: 2026-02-01 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a7c3d1e5b9f2'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'item',
        sa.Column('is_archived', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column('item', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('item', 'archived_at')
    op.drop_column('item', 'is_archived')
