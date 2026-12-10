"""Permission-gated screen capture via mss & Pillow."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import io
from typing import Any

import mss
from PIL import Image

from config import get_agent_settings


def capture_screenshot(monitor_index: int = 1, save_copy: bool = False) -> dict[str, Any]:
    with mss.mss() as sct:
        monitors = sct.monitors
        idx = monitor_index if 0 <= monitor_index < len(monitors) else (1 if len(monitors) > 1 else 0)
        shot = sct.grab(monitors[idx])
        image = Image.frombytes("RGB", shot.size, shot.rgb)

    orig_w, orig_h = image.size
    if orig_w > 1600:
        ratio = 1600 / float(orig_w)
        image = image.resize((1600, max(1, int(orig_h * ratio))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    png_bytes = buf.getvalue()
    encoded = base64.b64encode(png_bytes).decode("ascii")

    saved_path: str | None = None
    if save_copy:
        out_dir = get_agent_settings().data_path / "screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_file = out_dir / f"echo_screen_{stamp}.png"
        out_file.write_bytes(png_bytes)
        saved_path = str(out_file)

    return {
        "ok": True,
        "verified": len(encoded) > 0,
        "width": image.width,
        "height": image.height,
        "mime_type": "image/png",
        "image_base64": encoded,
        "saved_path": saved_path,
    }
