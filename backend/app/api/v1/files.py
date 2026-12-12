"""Secure per-user file handling with untrusted upload isolation."""

import hashlib
import io
from pathlib import Path
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_owned_record, get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.conversation import Attachment
from app.models.productivity import Project, ProjectFile
from app.models.user import User
from app.services.audit import record_audit


router = APIRouter(prefix="/files", tags=["files"])

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".py", ".ts", ".tsx", ".js", ".yaml", ".yml", ".log"}


def _extract_attachment_preview(raw: bytes, ext: str, content_type: str) -> str | None:
    """Extract clean bounded text previews from TXT/CSV/JSON/PDF/DOCX/XLSX uploads."""
    try:
        if ext in TEXT_EXTENSIONS or content_type.startswith("text/"):
            return raw.decode("utf-8", errors="replace")[:12000]

        if ext == ".pdf":
            reader = PdfReader(io.BytesIO(raw))
            pages = [(page.extract_text() or "").strip() for page in reader.pages[:40]]
            text = "\n\n".join(p for p in pages if p)
            return text[:12000] or None

        if ext == ".docx":
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                if "word/document.xml" not in zf.namelist():
                    return None
                root = ET.fromstring(zf.read("word/document.xml"))
                paras = []
                ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                for p in root.iter(f"{ns}p"):
                    runs = [t.text or "" for t in p.iter(f"{ns}t")]
                    line = "".join(runs).strip()
                    if line:
                        paras.append(line)
                return "\n".join(paras)[:12000] or None

        if ext == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                shared: list[str] = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    s_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in s_root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"):
                        shared.append("".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
                sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
                out_lines: list[str] = []
                ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
                for s_name in sheets[:3]:
                    sh_root = ET.fromstring(zf.read(s_name))
                    out_lines.append(f"[{Path(s_name).stem}]")
                    for row in list(sh_root.iter(f"{ns}row"))[:100]:
                        vals = []
                        for cell in row.iter(f"{ns}c"):
                            ctype = cell.attrib.get("t", "")
                            v_el = cell.find(f"{ns}v")
                            if v_el is None or v_el.text is None:
                                continue
                            val = v_el.text
                            if ctype == "s" and val.isdigit() and int(val) < len(shared):
                                val = shared[int(val)]
                            vals.append(val)
                        if vals:
                            out_lines.append(" | ".join(vals))
                return "\n".join(out_lines)[:12000] or None
    except Exception:
        return None
    return None


@router.get("")
async def list_user_files(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    attachments = (
        await db.execute(
            select(Attachment).where(Attachment.user_id == user.id).order_by(Attachment.created_at.desc())
        )
    ).scalars().all()
    sandbox_dir = get_settings().storage_path / "users" / user.id / "workspace"
    workspace_files = []
    if sandbox_dir.exists():
        for p in sandbox_dir.rglob("*"):
            if p.is_file():
                workspace_files.append(
                    {
                        "filename": p.relative_to(sandbox_dir).as_posix(),
                        "size_bytes": p.stat().st_size,
                    }
                )
    return {
        "attachments": [
            {
                "id": a.id,
                "filename": a.filename,
                "content_type": a.content_type,
                "size_bytes": a.size_bytes,
                "sha256": a.sha256,
                "is_untrusted_source": a.is_untrusted_source,
                "created_at": a.created_at,
            }
            for a in attachments
        ],
        "workspace_files": workspace_files,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    project_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    raw = await file.read()
    max_bytes = settings.echo_max_upload_mb * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.echo_max_upload_mb}MB limit.",
        )

    await ensure_owned_record(db, Project, project_id, user.id, "Project")
    safe_name = Path(file.filename or "upload.bin").name[:220]
    upload_dir = settings.storage_path / "users" / user.id / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = (upload_dir / f"{uuid4()}_{safe_name}").resolve()
    stored_path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()

    ext = Path(safe_name).suffix.lower()
    content_type = (file.content_type or "application/octet-stream")[:120]
    preview = _extract_attachment_preview(raw, ext, content_type)

    att = Attachment(
        user_id=user.id,
        filename=safe_name[:255],
        content_type=content_type,
        size_bytes=len(raw),
        sha256=digest,
        storage_path=str(stored_path)[:512],
        is_untrusted_source=True,
        extracted_text_preview=preview,
    )
    db.add(att)
    await db.flush()

    if project_id:
        db.add(
            ProjectFile(
                user_id=user.id,
                project_id=project_id,
                filename=safe_name,
                relative_path=safe_name,
                content_type=att.content_type,
                size_bytes=att.size_bytes,
                sha256=digest,
                storage_path=str(stored_path),
                summary=preview[:300] if preview else None,
            )
        )

    await record_audit(
        db,
        user_id=user.id,
        event_type="file_uploaded",
        resource_type="attachment",
        resource_id=att.id,
        details={"filename": safe_name, "size_bytes": len(raw)},
    )
    await db.commit()
    await db.refresh(att)
    return {
        "id": att.id,
        "filename": att.filename,
        "content_type": att.content_type,
        "size_bytes": att.size_bytes,
        "sha256": att.sha256,
        "has_text_preview": bool(preview),
    }


@router.get("/{attachment_id}/download")
async def download_file(
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    att = (
        await db.execute(
            select(Attachment).where(Attachment.id == attachment_id, Attachment.user_id == user.id)
        )
    ).scalar_one_or_none()
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    path = Path(att.storage_path)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file missing.")
    return FileResponse(path, filename=att.filename, media_type=att.content_type)


@router.delete("/{attachment_id}")
async def delete_file(
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    att = (
        await db.execute(
            select(Attachment).where(Attachment.id == attachment_id, Attachment.user_id == user.id)
        )
    ).scalar_one_or_none()
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    path = Path(att.storage_path)
    if path.exists():
        path.unlink(missing_ok=True)
    await db.delete(att)
    await db.commit()
    return {"status": "deleted", "id": attachment_id}
