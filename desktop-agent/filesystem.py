"""Controlled Windows file system operations for ECHO Desktop Agent."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any
from xml.etree import ElementTree as ET
import zipfile

from pypdf import PdfReader

from security import get_approved_roots, validate_safe_path


_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", ".next", "__pycache__", "target", "dist", ".pytest_cache"}

_CATEGORY_MAP = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".ppt", ".pptx"},
    "Spreadsheets": {".csv", ".tsv", ".xlsx", ".xls"},
    "Code": {".py", ".ts", ".tsx", ".js", ".jsx", ".rs", ".go", ".java", ".cpp", ".c", ".h", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".sql"},
    "Archives": {".zip", ".tar", ".gz", ".7z", ".rar"},
    "Media": {".mp3", ".wav", ".ogg", ".mp4", ".mov", ".mkv", ".avi"},
}


def _resolve_search_roots(directory: str | None) -> list[Path]:
    if directory and directory.strip():
        target = validate_safe_path(directory)
        if not target.is_dir():
            raise ValueError(f"Not a directory: {target}")
        return [target]
    return get_approved_roots()


def search_files(query: str, directory: str | None = None, limit: int = 40) -> dict[str, Any]:
    q = query.strip().lower()
    if not q:
        raise ValueError("Search query cannot be empty.")
    roots = _resolve_search_roots(directory)
    matches: list[dict[str, Any]] = []
    cap = max(1, min(limit, 100))

    for root in roots:
        for current_str, dirs, files in os.walk(root):
            current = Path(current_str)
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")]
            for name in files:
                if q in name.lower():
                    p = current / name
                    try:
                        stat = p.stat()
                        matches.append(
                            {
                                "path": str(p),
                                "name": name,
                                "size_bytes": stat.st_size,
                                "kind": "file",
                            }
                        )
                    except OSError:
                        continue
                    if len(matches) >= cap:
                        return {"ok": True, "verified": True, "query": query, "count": len(matches), "matches": matches}
            for dname in dirs:
                if q in dname.lower():
                    matches.append({"path": str(current / dname), "name": dname, "kind": "directory"})
                    if len(matches) >= cap:
                        return {"ok": True, "verified": True, "query": query, "count": len(matches), "matches": matches}

    return {"ok": True, "verified": True, "query": query, "count": len(matches), "matches": matches}


def search_file_contents(
    pattern: str,
    directory: str | None = None,
    extension_filter: str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    needle = pattern.strip().lower()
    if not needle:
        raise ValueError("Content pattern cannot be empty.")
    roots = _resolve_search_roots(directory)
    ext_norm = extension_filter.strip().lower() if extension_filter else None
    if ext_norm and not ext_norm.startswith("."):
        ext_norm = f".{ext_norm}"

    hits: list[dict[str, Any]] = []
    cap = max(1, min(limit, 100))
    scanned_files = 0

    for root in roots:
        for current_str, dirs, files in os.walk(root):
            current = Path(current_str)
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")]
            for name in files:
                p = current / name
                if ext_norm and p.suffix.lower() != ext_norm:
                    continue
                if p.name.lower() in {".env", ".env.local", "agent_credentials.json"}:
                    continue
                try:
                    if p.stat().st_size > 512_000:
                        continue
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                scanned_files += 1
                for idx, line in enumerate(text.splitlines(), start=1):
                    if needle in line.lower():
                        hits.append(
                            {
                                "path": str(p),
                                "line_number": idx,
                                "line": line.strip()[:240],
                            }
                        )
                        if len(hits) >= cap:
                            return {
                                "ok": True,
                                "verified": True,
                                "pattern": pattern,
                                "scanned_files": scanned_files,
                                "matches": hits,
                            }

    return {
        "ok": True,
        "verified": True,
        "pattern": pattern,
        "scanned_files": scanned_files,
        "matches": hits,
    }


def _read_docx_text(path: Path) -> str:
    try:
        import docx  # type: ignore

        doc = docx.Document(str(path))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except ImportError:
        with zipfile.ZipFile(path) as zf:
            xml_bytes = zf.read("word/document.xml")
        tree = ET.fromstring(xml_bytes)
        texts = [node.text for node in tree.iter() if node.tag.endswith("}t") and node.text]
        return " ".join(texts)


def _read_xlsx_text(path: Path) -> str:
    try:
        import openpyxl  # type: ignore

        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        chunks: list[str] = []
        for sheet_name in wb.sheetnames[:6]:
            ws = wb[sheet_name]
            chunks.append(f"## Sheet: {sheet_name}")
            for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if row_idx > 100:
                    chunks.append("... (truncated)")
                    break
                vals = ["" if v is None else str(v) for v in row]
                chunks.append(" | ".join(vals))
        wb.close()
        return "\n".join(chunks)
    except ImportError as exc:
        raise RuntimeError("openpyxl is required to parse .xlsx spreadsheets cleanly.") from exc


def read_file_text(raw_path: str, max_chars: int = 24000) -> dict[str, Any]:
    path = validate_safe_path(raw_path)
    if not path.is_file():
        raise ValueError(f"Path is not a file: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages[:40]]
        content = "\n\n".join(pages)
    elif suffix == ".docx":
        content = _read_docx_text(path)
    elif suffix == ".xlsx":
        content = _read_xlsx_text(path)
    elif suffix in {".csv", ".tsv"}:
        delim = "\t" if suffix == ".tsv" else ","
        rows: list[str] = []
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.reader(handle, delimiter=delim)
            for idx, row in enumerate(reader, start=1):
                if idx > 150:
                    rows.append("... (truncated)")
                    break
                rows.append(" | ".join(row))
        content = "\n".join(rows)
    else:
        content = path.read_text(encoding="utf-8", errors="replace")

    truncated = len(content) > max_chars
    return {
        "ok": True,
        "verified": True,
        "path": str(path),
        "extension": suffix,
        "size_bytes": path.stat().st_size,
        "truncated": truncated,
        "content": content[:max_chars],
    }


def inspect_project_directory(raw_path: str | None = None) -> dict[str, Any]:
    target = validate_safe_path(raw_path or ".")
    if not target.is_dir():
        raise ValueError(f"Path is not a directory: {target}")

    manifests = [
        name
        for name in (
            "package.json",
            "pyproject.toml",
            "requirements.txt",
            "Cargo.toml",
            "go.mod",
            "tsconfig.json",
            "next.config.ts",
            "next.config.mjs",
            "README.md",
        )
        if (target / name).exists()
    ]

    entries: list[dict[str, str]] = []
    for item in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if item.name in _SKIP_DIRS or item.name.startswith(".env"):
            continue
        entries.append({"name": item.name, "kind": "dir" if item.is_dir() else "file"})
        if item.is_dir() and len(entries) < 80:
            for sub in sorted(item.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:12]:
                if sub.name in _SKIP_DIRS:
                    continue
                entries.append(
                    {
                        "name": f"{item.name}/{sub.name}",
                        "kind": "dir" if sub.is_dir() else "file",
                    }
                )
        if len(entries) >= 120:
            break

    git_status: dict[str, Any] = {"is_git_repo": (target / ".git").exists()}
    if git_status["is_git_repo"]:
        try:
            branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=target,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            status = subprocess.run(
                ["git", "status", "--short"],
                cwd=target,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            git_status["branch"] = branch.stdout.strip()
            git_status["dirty_files"] = [ln for ln in status.stdout.splitlines() if ln.strip()][:25]
        except Exception:
            pass

    return {
        "ok": True,
        "verified": True,
        "root": str(target),
        "manifests": manifests,
        "git": git_status,
        "entries": entries,
    }


def create_directory(raw_path: str) -> dict[str, Any]:
    target = validate_safe_path(raw_path, allow_create=True)
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "verified": target.is_dir(), "path": str(target)}


def create_or_update_file(raw_path: str, content: str, append: bool = False) -> dict[str, Any]:
    target = validate_safe_path(raw_path, allow_create=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"
    with target.open(mode, encoding="utf-8") as handle:
        handle.write(content)
    return {
        "ok": True,
        "verified": target.is_file(),
        "path": str(target),
        "bytes_written": target.stat().st_size,
        "mode": "append" if append else "overwrite",
    }


def copy_file(src_path: str, dst_path: str) -> dict[str, Any]:
    src = validate_safe_path(src_path)
    dst = validate_safe_path(dst_path, allow_create=True)
    if not src.is_file():
        raise ValueError(f"Source is not a file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return {"ok": True, "verified": dst.is_file(), "source": str(src), "destination": str(dst)}


def move_or_rename(src_path: str, dst_path: str) -> dict[str, Any]:
    src = validate_safe_path(src_path)
    dst = validate_safe_path(dst_path, allow_create=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"ok": True, "verified": dst.exists() and not src.exists(), "source": str(src), "destination": str(dst)}


def delete_path(raw_path: str) -> dict[str, Any]:
    target = validate_safe_path(raw_path)
    if target.is_dir():
        if any(target.iterdir()):
            raise ValueError("Refusing to delete non-empty directory for safety. Move or empty its contents first.")
        target.rmdir()
    else:
        target.unlink()
    return {"ok": True, "verified": not target.exists(), "deleted_path": str(target)}


def organize_directory(raw_path: str, dry_run: bool = False) -> dict[str, Any]:
    target = validate_safe_path(raw_path)
    if not target.is_dir():
        raise ValueError(f"Path is not a directory: {target}")

    planned: list[dict[str, str]] = []
    moved_count = 0
    for item in sorted(target.iterdir()):
        if not item.is_file() or item.name.startswith("."):
            continue
        ext = item.suffix.lower()
        category = "Other"
        for cat, exts in _CATEGORY_MAP.items():
            if ext in exts:
                category = cat
                break
        dest_dir = target / category
        dest = dest_dir / item.name
        planned.append({"file": item.name, "category": category, "destination": str(dest)})
        if not dry_run:
            dest_dir.mkdir(exist_ok=True)
            if not dest.exists():
                shutil.move(str(item), str(dest))
                moved_count += 1

    return {
        "ok": True,
        "verified": True,
        "directory": str(target),
        "dry_run": dry_run,
        "moved_count": moved_count,
        "items": planned[:80],
    }
