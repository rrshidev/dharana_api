"""add description to app_videos

Revision ID: a1b2c3d4e5f6
Revises: f5e4d3c2b1a9
Create Date: 2026-11-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = 'f5e4d3c2b1a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('app_videos', sa.Column('description', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('app_videos', 'description')
