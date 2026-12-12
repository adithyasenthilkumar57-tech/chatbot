"""Google Sheets sync, document/PDF/CSV ingestion, RAG retrieval, and fine-tuning JSONL export."""

import csv
from datetime import datetime, timezone
import io
import json
import math
import re
from typing import Any
import httpx
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiClientService, resolve_user_gemini_key
from app.core.config import get_settings
from app.models.knowledge import KnowledgeChunk, KnowledgeSource
from app.services.audit import record_audit


def extract_google_sheet_id(url_or_id: str) -> str | None:
    cleaned = url_or_id.strip()
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9\-_]+)", cleaned)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9\-_]{20,}", cleaned):
        return cleaned
    return None


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


async def _embed_text(db: AsyncSession, user_id: str, text: str) -> list[float] | None:
    key_info = await resolve_user_gemini_key(db, user_id)
    if not key_info.api_key:
        return None
    try:
        svc = GeminiClientService(key_info.api_key)
        res = await svc.client.aio.models.embed_content(
            model=get_settings().gemini_embedding_model,
            contents=text[:4000],
        )
        embs = getattr(res, "embeddings", None) or []
        if embs and getattr(embs[0], "values", None):
            return list(embs[0].values)
    except Exception:
        return None
    return None


def _chunk_plain_text(text: str, max_chars: int = 1000) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paragraphs:
        if len(buf) + len(p) + 2 <= max_chars:
            buf = f"{buf}\n\n{p}".strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p[:max_chars]
    if buf:
        chunks.append(buf)
    return chunks or ([text[:max_chars]] if text.strip() else [])


async def ingest_csv_or_qa_text(
    db: AsyncSession,
    *,
    user_id: str,
    name: str,
    csv_text: str,
    source_type: str = "csv",
    category: str = "dataset",
    source_url: str | None = None,
    auto_sync: bool = False,
) -> KnowledgeSource:
    safe_name = (name.strip() or "Knowledge Dataset")[:200]
    rows: list[dict[str, Any]] = []
    fieldnames: list[str] = []
    if source_type in {"csv", "google_sheet"}:
        reader = csv.DictReader(io.StringIO(csv_text))
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])

    source = KnowledgeSource(
        user_id=user_id,
        source_type=source_type,
        name=safe_name,
        category=category[:64],
        source_url=source_url[:500] if source_url else None,
        sync_status="synced",
        auto_sync=auto_sync,
        last_synced_at=datetime.now(timezone.utc),
        metadata_json={"columns": fieldnames, "row_count": len(rows)},
    )
    db.add(source)
    await db.flush()

    chunks_created = 0
    if rows:
        for idx, row in enumerate(rows[:300]):
            formatted = " | ".join(f"{k}: {v}" for k, v in row.items() if v is not None and str(v).strip())
            if not formatted:
                continue
            emb = await _embed_text(db, user_id, formatted) if idx < 25 else None
            db.add(
                KnowledgeChunk(
                    user_id=user_id,
                    source_id=source.id,
                    chunk_index=idx,
                    title=str(next(iter(row.values()), f"Row {idx + 1}"))[:200],
                    content=formatted[:3500],
                    embedding_json=emb,
                    metadata_json={"row_index": idx, "row_data": row},
                )
            )
            chunks_created += 1
    else:
        for idx, piece in enumerate(_chunk_plain_text(csv_text)):
            emb = await _embed_text(db, user_id, piece) if idx < 20 else None
            db.add(
                KnowledgeChunk(
                    user_id=user_id,
                    source_id=source.id,
                    chunk_index=idx,
                    title=f"{safe_name[:220]} #{idx + 1}"[:240],
                    content=piece,
                    embedding_json=emb,
                )
            )
            chunks_created += 1

    source.chunk_count = chunks_created
    await record_audit(
        db,
        user_id=user_id,
        event_type="knowledge_ingested",
        resource_type="knowledge_source",
        resource_id=source.id,
        details={"source_type": source_type, "chunks": chunks_created},
    )
    await db.commit()
    await db.refresh(source)
    return source


async def sync_google_sheet(
    db: AsyncSession,
    *,
    user_id: str,
    sheet_url_or_id: str,
    name: str | None = None,
    category: str = "google_sheet",
    gid: str = "0",
    auto_sync: bool = True,
) -> KnowledgeSource:
    sheet_id = extract_google_sheet_id(sheet_url_or_id)
    if not sheet_id:
        raise ValueError("Invalid Google Sheets URL or Spreadsheet ID.")

    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        resp = await client.get(export_url)
        if resp.status_code in {401, 403}:
            raise PermissionError(
                "This Google Sheet is private. Either share it as 'Anyone with link can view' or connect Google OAuth credentials."
            )
        resp.raise_for_status()
        content_type = (resp.headers.get("content-type") or "").lower()
        csv_text = resp.text
        if "text/html" in content_type or csv_text.lstrip()[:200].lower().startswith(("<!doctype html", "<html")):
            raise PermissionError(
                "This Google Sheet returned an HTML sign-in page instead of CSV. Share it as 'Anyone with link can view' or configure Google OAuth."
            )

    return await ingest_csv_or_qa_text(
        db,
        user_id=user_id,
        name=name or f"Google Sheet ({sheet_id[:8]}…)",
        csv_text=csv_text,
        source_type="google_sheet",
        category=category,
        source_url=f"https://docs.google.com/spreadsheets/d/{sheet_id}",
        auto_sync=auto_sync,
    )


async def ingest_uploaded_knowledge_bytes(
    db: AsyncSession,
    *,
    user_id: str,
    filename: str,
    raw_bytes: bytes,
    category: str = "document",
) -> KnowledgeSource:
    lower = filename.lower()
    safe_filename = (filename or "uploaded_document")[:200]
    if lower.endswith(".csv"):
        return await ingest_csv_or_qa_text(
            db,
            user_id=user_id,
            name=safe_filename,
            csv_text=raw_bytes.decode("utf-8", errors="replace"),
            source_type="csv",
            category=category,
        )

    if lower.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            if getattr(reader, "is_encrypted", False):
                raise ValueError("Encrypted PDFs cannot be indexed. Upload an unlocked PDF.")
            text = "\n\n".join((p.extract_text() or "") for p in reader.pages[:60])
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read PDF file ({type(exc).__name__}).") from exc
        source_type = "pdf"
    elif lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".exe", ".dll", ".zip")):
        raise ValueError("Unsupported binary file type for text knowledge indexing.")
    else:
        text = raw_bytes.decode("utf-8", errors="replace")
        source_type = "document"

    chunks = _chunk_plain_text(text)
    source = KnowledgeSource(
        user_id=user_id,
        source_type=source_type,
        name=safe_filename,
        category=category[:64],
        sync_status="synced",
        chunk_count=len(chunks),
        last_synced_at=datetime.now(timezone.utc),
    )
    db.add(source)
    await db.flush()

    for idx, piece in enumerate(chunks):
        emb = await _embed_text(db, user_id, piece) if idx < 20 else None
        db.add(
            KnowledgeChunk(
                user_id=user_id,
                source_id=source.id,
                chunk_index=idx,
                title=f"{safe_filename[:220]} (Part {idx + 1})"[:240],
                content=piece,
                embedding_json=emb,
            )
        )
    await db.commit()
    await db.refresh(source)
    return source


async def retrieve_knowledge_context(
    db: AsyncSession,
    *,
    user_id: str,
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    chunks = (
        await db.execute(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.user_id == user_id)
            .order_by(KnowledgeChunk.created_at.desc())
            .limit(250)
        )
    ).scalars().all()
    if not chunks:
        return []

    sources = {
        s.id: s
        for s in (
            await db.execute(select(KnowledgeSource).where(KnowledgeSource.user_id == user_id))
        ).scalars().all()
    }

    query_emb = await _embed_text(db, user_id, query) if any(c.embedding_json for c in chunks) else None
    terms = {t.lower() for t in re.findall(r"[a-zA-Z0-9_]{3,}", query)}

    scored: list[tuple[float, KnowledgeChunk]] = []
    for ch in chunks:
        hay = f"{ch.title or ''} {ch.content}".lower()
        lexical = sum(1.0 for t in terms if t in hay) / max(1, len(terms))
        semantic = _cosine_similarity(query_emb, ch.embedding_json) if (query_emb and ch.embedding_json) else 0.0
        score = (semantic * 2.0) + lexical
        if score > 0.05:
            scored.append((score, ch))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "source_name": sources[c.source_id].name if c.source_id in sources else "Knowledge Base",
            "category": sources[c.source_id].category if c.source_id in sources else "general",
            "title": c.title,
            "content": c.content,
            "score": round(score, 3),
        }
        for score, c in scored[:limit]
    ]


async def export_finetuning_jsonl(db: AsyncSession, user_id: str) -> str:
    """Export curated Q&A and knowledge chunks as OpenAI/open-weight JSONL fine-tuning records."""
    chunks = (
        await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id))
    ).scalars().all()
    lines: list[str] = []
    for ch in chunks:
        row_data = (ch.metadata_json or {}).get("row_data")
        if isinstance(row_data, dict):
            q = row_data.get("question") or row_data.get("Question") or row_data.get("prompt") or ch.title
            a = row_data.get("answer") or row_data.get("Answer") or row_data.get("response") or ch.content
        else:
            q = f"Summarize the knowledge topic: {ch.title or 'Reference'}"
            a = ch.content
        record = {
            "messages": [
                {"role": "system", "content": "You are ECHO, a helpful and accurate personal AI companion."},
                {"role": "user", "content": str(q)},
                {"role": "assistant", "content": str(a)},
            ]
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    return "\n".join(lines)
