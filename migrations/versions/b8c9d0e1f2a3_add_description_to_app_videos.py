"""add description to app_videos

Revision ID: b8c9d0e1f2a3
Revises: e7f8a9b0c1d2
Create Date: 2026-11-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8c9d0e1f2a3'
down_revision: Union[str, None] = 'e7f8a9b0c1d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('app_videos', sa.Column('description', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('app_videos', 'description')
