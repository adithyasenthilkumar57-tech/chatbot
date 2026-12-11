"""Vercel and ASGI root entrypoint re-exporting ECHO FastAPI application."""

from pathlib import Path
import sys

_BACKEND_ROOT = str(Path(__file__).resolve().parent)
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.main import app  # noqa: F401
