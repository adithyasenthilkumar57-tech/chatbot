"""Controlled Windows Computer Assistance: allowlisted apps, window control, approved files & PDFs, and web reading."""

import os
from pathlib import Path
import platform
import shutil
import subprocess
from typing import Any
from urllib.parse import urlparse
import httpx
from pypdf import PdfReader

from app.core.config import ROOT_DIR, get_settings
from app.core.security import sanitize_untrusted_text


# Allowlisted local Windows apps (never permits arbitrary executable strings!)
ALLOWLISTED_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "vscode": ["code.cmd", "code", "Code.exe"],
    "antigravity": ["agy.cmd", "agy", "antigravity.exe", "Antigravity.exe"],
    "browser": ["msedge.exe", "chrome.exe"],
}


def get_approved_roots(user_id: str) -> list[Path]:
    """Return strictly allowlisted directories ECHO may inspect or organize."""
    sandbox = (get_settings().storage_path / "users" / user_id / "workspace").resolve()
    sandbox.mkdir(parents=True, exist_ok=True)
    roots = [sandbox, ROOT_DIR.resolve()]
    home = Path.home()
    for folder in ("Desktop", "Documents", "Downloads", "Projects"):
        cand = (home / folder).resolve()
        if cand.exists():
            roots.append(cand)
    return roots


def resolve_approved_path(user_id: str, raw_path: str, require_sandbox_write: bool = False) -> Path:
    """Validate path belongs inside approved user roots (never system/Windows folders)."""
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("Path cannot be empty.")

    sandbox = (get_settings().storage_path / "users" / user_id / "workspace").resolve()
    sandbox.mkdir(parents=True, exist_ok=True)

    candidate = Path(cleaned)
    if not candidate.is_absolute():
        # Check relative to project root first for read-only, else sandbox
        if not require_sandbox_write and (ROOT_DIR / candidate).exists():
            candidate = (ROOT_DIR / candidate).resolve()
        else:
            candidate = (sandbox / candidate).resolve()
    else:
        candidate = candidate.resolve()

    allowed = [sandbox] if require_sandbox_write else get_approved_roots(user_id)
    if not any(root == candidate or root in candidate.parents for root in allowed):
        raise ValueError(
            f"Access denied: '{candidate}' is outside ECHO's approved directories."
        )
    return candidate


def launch_application(app_id: str, target_path: str | None = None) -> dict[str, Any]:
    key = app_id.strip().lower()
    if key not in ALLOWLISTED_APPS:
        raise ValueError(
            f"App '{app_id}' is not allowlisted. Allowed: {', '.join(sorted(ALLOWLISTED_APPS))}"
        )

    if platform.system() != "Windows":
        return {
            "launched": False,
            "app_id": key,
            "note": "Local Windows launcher only executes on Windows hosts.",
        }

    candidates = ALLOWLISTED_APPS[key]
    resolved_exe = None
    for exe in candidates:
        found = shutil.which(exe)
        if found:
            resolved_exe = found
            break

    # Special fallback search for Antigravity in standard Windows AppData
    if resolved_exe is None and key == "antigravity":
        local_app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Antigravity" / "Antigravity.exe"
        if local_app.exists():
            resolved_exe = str(local_app)

    if resolved_exe is None:
        return {
            "launched": False,
            "app_id": key,
            "error": f"Allowlisted app '{key}' was not found on PATH.",
        }

    cmd = [resolved_exe]
    if target_path and key in {"vscode", "antigravity", "explorer", "notepad"}:
        cmd.append(target_path)

    proc = subprocess.Popen(cmd, shell=False)
    return {
        "launched": True,
        "app_id": key,
        "executable": Path(resolved_exe).name,
        "pid": proc.pid,
        "verified": proc.poll() is None,
    }


def list_open_windows() -> list[dict[str, Any]]:
    """List visible top-level desktop windows using Windows UI Automation / Win32 API."""
    if platform.system() != "Windows":
        return []
    try:
        from pywinauto import Desktop
        windows = Desktop(backend="uia").windows()
        items = []
        for w in windows[:40]:
            try:
                title = w.window_text().strip()
                if title and w.is_visible():
                    items.append(
                        {
                            "title": title[:160],
                            "handle": int(w.handle),
                            "class_name": w.class_name(),
                        }
                    )
            except Exception:
                continue
        return items
    except Exception:
        return []


def control_window(title_query: str, action: str) -> dict[str, Any]:
    """Focus, minimize, maximize, or close an open window matching title_query."""
    if platform.system() != "Windows":
        return {"ok": False, "message": "Window control is Windows-only."}
    act = action.lower().strip()
    if act not in {"focus", "minimize", "maximize", "close"}:
        raise ValueError("Window action must be focus, minimize, maximize, or close.")

    from pywinauto import Desktop
    q = title_query.lower().strip()
    for w in Desktop(backend="uia").windows():
        try:
            title = w.window_text().strip()
            if title and q in title.lower():
                if act == "focus":
                    w.restore()
                    w.set_focus()
                elif act == "minimize":
                    w.minimize()
                elif act == "maximize":
                    w.maximize()
                elif act == "close":
                    w.close()
                return {"ok": True, "window_title": title, "action": act, "verified": True}
        except Exception:
            continue
    return {"ok": False, "error": f"No visible window matching '{title_query}' found."}


def search_approved_files(user_id: str, query: str = "", directory: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
    roots = (
        [resolve_approved_path(user_id, directory, require_sandbox_write=False)]
        if directory
        else get_approved_roots(user_id)
    )
    q = query.lower().strip()
    results: list[dict[str, Any]] = []
    skip_dirs = {"node_modules", ".git", ".venv", "__pycache__", ".next", "target"}

    for root in roots:
        if not root.exists():
            continue
        for current_root, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fname in files:
                if not q or q in fname.lower():
                    fpath = Path(current_root) / fname
                    try:
                        results.append(
                            {
                                "name": fname,
                                "path": str(fpath),
                                "size_bytes": fpath.stat().st_size,
                            }
                        )
                    except OSError:
                        continue
                    if len(results) >= limit:
                        return results
    return results


def read_document_or_pdf(user_id: str, file_path: str) -> dict[str, Any]:
    target = resolve_approved_path(user_id, file_path, require_sandbox_write=False)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = target.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(target))
        pages = [page.extract_text() or "" for page in reader.pages[:25]]
        text = "\n\n".join(pages)[:16000]
        return {
            "filename": target.name,
            "pages": len(reader.pages),
            "isolated_content": sanitize_untrusted_text(text, source_label=target.name),
        }

    raw = target.read_text(encoding="utf-8", errors="replace")[:16000]
    return {
        "filename": target.name,
        "isolated_content": sanitize_untrusted_text(raw, source_label=target.name),
    }


def create_approved_directory(user_id: str, dir_path: str) -> dict[str, Any]:
    target = resolve_approved_path(user_id, dir_path, require_sandbox_write=True)
    target.mkdir(parents=True, exist_ok=True)
    return {"path": str(target), "created": True, "verified": target.is_dir()}


def move_or_copy_sandbox_file(user_id: str, src_path: str, dest_path: str, copy_only: bool = False) -> dict[str, Any]:
    src = resolve_approved_path(user_id, src_path, require_sandbox_write=True)
    dest = resolve_approved_path(user_id, dest_path, require_sandbox_write=True)
    if not src.exists():
        raise FileNotFoundError(f"Source not found in sandbox: {src_path}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if copy_only:
        shutil.copy2(src, dest)
        op = "copied"
    else:
        shutil.move(str(src), str(dest))
        op = "moved"
    return {"operation": op, "source": str(src), "destination": str(dest), "verified": dest.exists()}


def open_url_in_browser(url: str) -> dict[str, Any]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only http/https URLs are permitted.")
    if platform.system() == "Windows":
        os.startfile(parsed.geturl())  # noqa: S606 - validated http/https URL only
        return {"opened": True, "url": parsed.geturl(), "verified": True}
    return {"opened": False, "url": parsed.geturl(), "note": "Browser launch is local-only."}


def _validate_public_http_url(raw_url: str) -> str:
    import ipaddress
    import socket

    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError("Only http/https URLs are permitted.")
    host = parsed.hostname.strip().lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254"}:
        raise ValueError("Internal/metadata addresses cannot be fetched via browser reader.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            raise ValueError("Private or internal IP addresses cannot be fetched via browser reader.")
    except ValueError as exc:
        if "Private" in str(exc) or "Internal" in str(exc):
            raise
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = info[4][0].split("%")[0]
                resolved = ipaddress.ip_address(addr)
                if (
                    resolved.is_private
                    or resolved.is_loopback
                    or resolved.is_link_local
                    or resolved.is_reserved
                    or resolved.is_multicast
                ):
                    raise ValueError("Resolved address targets a private or internal network.")
        except socket.gaierror:
            pass
    return parsed.geturl()


async def fetch_webpage_summary_text(url: str) -> dict[str, Any]:
    """Fetch and strip text from a validated public HTTP/HTTPS webpage for Research Mode."""
    target_url = _validate_public_http_url(url)

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=False) as client:
        current_url = target_url
        resp = None
        for _ in range(4):
            current_url = _validate_public_http_url(current_url)
            resp = await client.get(current_url, headers={"User-Agent": "ECHO-Companion/1.0"})
            if resp.status_code in {301, 302, 303, 307, 308} and resp.headers.get("location"):
                from urllib.parse import urljoin

                current_url = urljoin(current_url, resp.headers["location"])
                continue
            break
        assert resp is not None
        resp.raise_for_status()
        import re
        html = resp.text[:150000]
        cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()[:12000]
        return {
            "url": current_url,
            "status_code": resp.status_code,
            "isolated_content": sanitize_untrusted_text(cleaned, source_label=urlparse(current_url).netloc),
        }
