"""Initial ECHO schema across all 20 relational tables.

Revision ID: 0001_initial_echo
Revises:
Create Date: 2026-12-07
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_echo"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.drop_all(bind=bind)
