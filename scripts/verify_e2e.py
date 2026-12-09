"""End-to-end verification script against a live ECHO FastAPI server."""

import subprocess
import sys
import time
from pathlib import Path
import httpx


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"


def main() -> int:
    proc = subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8011"],
        cwd=str(BACKEND),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    client = httpx.Client(trust_env=False, timeout=15.0)
    try:
        base = "http://127.0.0.1:8011"
        ready = False
        for _ in range(40):
            try:
                r = client.get(f"{base}/health", timeout=2.0)
                if r.status_code == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.5)

        if not ready:
            print("ERROR: Backend server failed to start on port 8011")
            return 1

        email = f"e2e_{int(time.time())}@example.com"
        username = f"e2e_{int(time.time())}"
        reg = client.post(
            f"{base}/api/v1/auth/register",
            json={"email": email, "username": username, "password": "E2ePassword!2026"},
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        me = client.get(f"{base}/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["username"] == username

        conv = client.post(
            f"{base}/api/v1/conversations",
            json={"title": "E2E Check", "surface": "mini"},
            headers=headers,
        )
        assert conv.status_code == 201
        conv_id = conv.json()["id"]

        stream = client.post(
            f"{base}/api/v1/conversations/{conv_id}/stream",
            json={"content": "Hi ECHO, verify persistence!", "surface": "mini"},
            headers=headers,
        )
        assert stream.status_code == 200
        assert "event: done" in stream.text

        msgs = client.get(
            f"{base}/api/v1/conversations/{conv_id}/messages",
            headers=headers,
        )
        assert msgs.status_code == 200
        assert len(msgs.json()) == 2

        deleted = client.delete(f"{base}/api/v1/auth/account", headers=headers)
        assert deleted.status_code == 200
        print("E2E live server verification PASSED!")
        return 0
    finally:
        client.close()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
