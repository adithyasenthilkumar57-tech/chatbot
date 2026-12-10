"""Add multi-provider Groq, Ollama, and automatic failover columns to user_settings.

Revision ID: 0003_multi_provider_ai
Revises: 0002_autonomous_echo
Create Date: 2026-12-10
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0003_multi_provider_ai"
down_revision: Union[str, None] = "0002_autonomous_echo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("user_settings")}
    with op.batch_alter_table("user_settings") as batch:
        if "provider_mode" not in cols:
            batch.add_column(sa.Column("provider_mode", sa.String(16), server_default="auto", nullable=False))
        if "fallback_provider" not in cols:
            batch.add_column(sa.Column("fallback_provider", sa.String(32), server_default="groq", nullable=False))
        if "provider_priority_json" not in cols:
            batch.add_column(sa.Column("provider_priority_json", sa.JSON(), nullable=True))
        if "encrypted_groq_api_key" not in cols:
            batch.add_column(sa.Column("encrypted_groq_api_key", sa.Text(), nullable=True))
        if "groq_key_hint" not in cols:
            batch.add_column(sa.Column("groq_key_hint", sa.String(32), nullable=True))
        if "preferred_groq_model" not in cols:
            batch.add_column(sa.Column("preferred_groq_model", sa.String(96), nullable=True))
        if "ollama_base_url" not in cols:
            batch.add_column(sa.Column("ollama_base_url", sa.String(255), server_default="http://localhost:11434", nullable=False))
        if "ollama_model" not in cols:
            batch.add_column(sa.Column("ollama_model", sa.String(120), nullable=True))
        if "auto_fallback_enabled" not in cols:
            batch.add_column(sa.Column("auto_fallback_enabled", sa.Boolean(), server_default=sa.true(), nullable=False))


def downgrade() -> None:
    pass
