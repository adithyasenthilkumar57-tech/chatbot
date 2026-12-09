"""Add autonomous agent runs, knowledge base RAG tables, and modular AI provider columns.

Revision ID: 0002_autonomous_echo
Revises: 0001_initial_echo
Create Date: 2026-12-09
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0002_autonomous_echo"
down_revision: Union[str, None] = "0001_initial_echo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=bind)
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("user_settings")}
    with op.batch_alter_table("user_settings") as batch:
        if "ai_provider" not in cols:
            batch.add_column(sa.Column("ai_provider", sa.String(32), server_default="gemini", nullable=False))
        if "local_llm_base_url" not in cols:
            batch.add_column(sa.Column("local_llm_base_url", sa.String(255), nullable=True))
        if "local_llm_model" not in cols:
            batch.add_column(sa.Column("local_llm_model", sa.String(120), nullable=True))
        if "echo_mode" not in cols:
            batch.add_column(sa.Column("echo_mode", sa.String(32), server_default="auto", nullable=False))
        if "camera_privacy_locked" not in cols:
            batch.add_column(sa.Column("camera_privacy_locked", sa.Boolean(), server_default=sa.true(), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("user_settings") as batch:
        batch.drop_column("camera_privacy_locked")
        batch.drop_column("echo_mode")
        batch.drop_column("local_llm_model")
        batch.drop_column("local_llm_base_url")
        batch.drop_column("ai_provider")
