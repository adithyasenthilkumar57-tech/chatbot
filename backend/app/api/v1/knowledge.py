"""Google Sheets sync, PDF/CSV RAG ingestion, knowledge search, and fine-tuning JSONL export."""

import os
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.knowledge.rag import (
    export_finetuning_jsonl,
    ingest_csv_or_qa_text,
    ingest_uploaded_knowledge_bytes,
    retrieve_knowledge_context,
    sync_google_sheet,
)
from app.models.knowledge import KnowledgeChunk, KnowledgeSource
from app.models.user import User
from app.schemas.all import KnowledgeSheetSyncRequest, KnowledgeTextIngestRequest


router = APIRouter(prefix="/knowledge", tags=["knowledge"])

MAX_KNOWLEDGE_BYTES = 15 * 1024 * 1024


def _serialize_source(src: KnowledgeSource) -> dict:
    return {
        "id": src.id,
        "source_type": src.source_type,
        "name": src.name,
        "category": src.category,
        "source_url": src.source_url,
        "sync_status": src.sync_status,
        "auto_sync": src.auto_sync,
        "chunk_count": src.chunk_count,
        "last_synced_at": src.last_synced_at.isoformat() if src.last_synced_at else None,
        "created_at": src.created_at.isoformat(),
    }


@router.get("/sources")
async def list_knowledge_sources(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(KnowledgeSource)
            .where(KnowledgeSource.user_id == user.id)
            .order_by(KnowledgeSource.created_at.desc())
        )
    ).scalars().all()
    return {"sources": [_serialize_source(r) for r in rows]}


@router.post("/google-sheet", status_code=status.HTTP_201_CREATED)
async def connect_google_sheet(
    payload: KnowledgeSheetSyncRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        source = await sync_google_sheet(
            db,
            user_id=user.id,
            sheet_url_or_id=payload.sheet_url_or_id,
            name=payload.name,
            category=payload.category,
            gid=payload.gid,
            auto_sync=payload.auto_sync,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Google Sheet sync failed: {exc}") from exc
    return {"source": _serialize_source(source)}


@router.post("/text", status_code=status.HTTP_201_CREATED)
async def ingest_text_or_csv_dataset(
    payload: KnowledgeTextIngestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    source = await ingest_csv_or_qa_text(
        db,
        user_id=user.id,
        name=payload.name,
        csv_text=payload.content,
        source_type=payload.source_type,
        category=payload.category,
    )
    return {"source": _serialize_source(source)}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_knowledge_file(
    file: UploadFile = File(...),
    category: str = Form("document"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw = await file.read()
    if len(raw) > MAX_KNOWLEDGE_BYTES:
        raise HTTPException(status_code=413, detail="Knowledge file exceeds 15 MB limit.")
    try:
        source = await ingest_uploaded_knowledge_bytes(
            db,
            user_id=user.id,
            filename=file.filename or "document.txt",
            raw_bytes=raw,
            category=category[:48],
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"source": _serialize_source(source)}


@router.get("/search")
async def search_knowledge_base(
    q: str = Query(..., min_length=1, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hits = await retrieve_knowledge_context(db, user_id=user.id, query=q, limit=8)
    return {"results": hits}


@router.delete("/sources/{source_id}")
async def delete_knowledge_source(
    source_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    src = (
        await db.execute(
            select(KnowledgeSource).where(
                KnowledgeSource.id == source_id, KnowledgeSource.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if src is None:
        raise HTTPException(status_code=404, detail="Knowledge source not found.")
    await db.execute(
        delete(KnowledgeChunk).where(
            KnowledgeChunk.source_id == src.id, KnowledgeChunk.user_id == user.id
        )
    )
    await db.delete(src)
    await db.commit()
    return {"deleted": True, "id": source_id}


@router.get("/export-finetuning")
async def download_finetuning_jsonl(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    jsonl = await export_finetuning_jsonl(db, user.id)
    return PlainTextResponse(
        content=jsonl,
        media_type="application/jsonl",
        headers={"Content-Disposition": 'attachment; filename="echo-finetuning-dataset.jsonl"'},
    )


@router.get("/google-oauth/status")
async def google_oauth_status(_user: User = Depends(get_current_user)):
    client_id = bool(os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip())
    client_secret = bool(os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip())
    configured = client_id and client_secret
    return {
        "oauth_configured": configured,
        "public_sheet_csv_supported": True,
        "setup_instructions": (
            "Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in backend .env for private Drive sheets, "
            "or paste any Google Sheet URL shared with 'Anyone with the link can view' for instant CSV sync."
            if not configured
            else "Google OAuth environment credentials detected."
        ),
    }
