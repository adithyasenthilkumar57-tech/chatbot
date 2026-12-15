"""Add ECHO TRUST core relational entities, provenance records, and Postgres cache table.

Revision ID: 0004_echo_trust_core
Revises: 0003_multi_provider_ai
Create Date: 2026-12-14
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0004_echo_trust_core"
down_revision: Union[str, None] = "0003_multi_provider_ai"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TRUST_TABLES_ORDER: tuple[str, ...] = (
    "companies",
    "source_records",
    "company_identifiers",
    "company_domains",
    "company_verification_records",
    "jobs",
    "job_verification_records",
    "recruiters",
    "recruiter_verification_records",
    "investigations",
    "investigation_steps",
    "uploaded_documents",
    "document_extractions",
    "evidence_records",
    "risk_assessments",
    "public_reports",
    "user_complaints",
    "complaint_evidence",
    "moderation_records",
    "generated_reports",
    "notifications",
    "verification_cache",
)


def upgrade() -> None:
    bind = op.get_bind()
    from app.database.base import Base
    import app.models  # noqa: F401

    existing = set(sa.inspect(bind).get_table_names())
    tables_to_create = [
        Base.metadata.tables[name]
        for name in _TRUST_TABLES_ORDER
        if name in Base.metadata.tables and name not in existing
    ]
    if tables_to_create:
        Base.metadata.create_all(bind=bind, tables=tables_to_create)


def downgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for name in reversed(_TRUST_TABLES_ORDER):
        if name in existing:
            op.drop_table(name)
