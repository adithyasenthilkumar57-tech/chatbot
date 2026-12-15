"""Apply PostgreSQL Row Level Security policies safely on Supabase PostgreSQL instances.

Revision ID: 0005_echo_trust_rls
Revises: 0004_echo_trust_core
Create Date: 2026-12-14
"""

from pathlib import Path
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0005_echo_trust_rls"
down_revision: Union[str, None] = "0004_echo_trust_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PRIVATE_RLS_TABLES: tuple[str, ...] = (
    "investigations",
    "investigation_steps",
    "jobs",
    "recruiters",
    "uploaded_documents",
    "document_extractions",
    "evidence_records",
    "risk_assessments",
    "generated_reports",
    "user_complaints",
    "complaint_evidence",
    "notifications",
    "public_reports",
)


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split SQL statements on ';' while preserving dollar-quoted $$ ... $$ blocks."""
    statements: list[str] = []
    buf: list[str] = []
    in_dollar = False
    i = 0
    n = len(sql_text)
    while i < n:
        if sql_text[i : i + 2] == "$$":
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = sql_text[i]
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Always enable RLS on Postgres private investigation tables
    for tbl in _PRIVATE_RLS_TABLES:
        op.execute(sa.text(f"ALTER TABLE IF EXISTS public.{tbl} ENABLE ROW LEVEL SECURITY"))

    # Apply Supabase auth.uid() helper & storage bucket policies only when Supabase auth schema exists
    has_supa_auth = bind.execute(
        sa.text(
            "SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'auth' AND p.proname = 'uid'"
        )
    ).scalar()
    if has_supa_auth:
        sql_path = Path(__file__).resolve().with_name("0005_echo_trust_supabase_rls.sql")
        raw_sql = sql_path.read_text(encoding="utf-8")
        # Filter storage schema statements if Supabase storage schema is absent
        has_storage = bind.execute(
            sa.text("SELECT 1 FROM pg_namespace WHERE nspname = 'storage'")
        ).scalar()
        if not has_storage:
            raw_sql = raw_sql.split("-- 5. Private Supabase Storage bucket")[0]
        for stmt in _split_sql_statements(raw_sql):
            op.execute(sa.text(stmt))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for tbl in _PRIVATE_RLS_TABLES:
        op.execute(sa.text(f"ALTER TABLE IF EXISTS public.{tbl} DISABLE ROW LEVEL SECURITY"))
