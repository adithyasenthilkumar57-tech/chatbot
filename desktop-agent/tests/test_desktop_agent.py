"""Unit & API integration tests for ECHO Local Desktop Agent."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

from fastapi.testclient import TestClient

AGENT_ROOT = Path(__file__).resolve().parents[1]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

os.environ["ECHO_AGENT_DISABLE_RELAY"] = "true"

from config import get_agent_settings  # noqa: E402
from main import app  # noqa: E402
from permissions import EMERGENCY_STOP_EVENT  # noqa: E402


def _auth_headers() -> dict[str, str]:
    creds = get_agent_settings().load_or_create_credentials()
    return {"Authorization": f"Bearer {creds['agent_token']}"}


def test_health_and_token_guard() -> None:
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        unauth = client.get("/status")
        assert unauth.status_code == 401

        authed = client.get("/status", headers=_auth_headers())
        assert authed.status_code == 200
        assert "actions" in authed.json()


def test_pairing_code_redeem_flow() -> None:
    with TestClient(app) as client:
        code_resp = client.post("/pair/code", headers={"Origin": "http://localhost:3000"})
        assert code_resp.status_code == 200
        code = code_resp.json()["code"]

        redeem_resp = client.post("/pair/redeem", json={"code": code}, headers={"Origin": "http://localhost:3000"})
        assert redeem_resp.status_code == 200
        assert redeem_resp.json()["agent_token"]

        reuse_resp = client.post("/pair/redeem", json={"code": code}, headers={"Origin": "http://localhost:3000"})
        assert reuse_resp.status_code == 401


def test_safe_file_lifecycle_and_sensitive_path_blocking() -> None:
    headers = {**_auth_headers(), "Origin": "http://localhost:3000"}
    sandbox_dir = get_agent_settings().data_path / "sandbox" / "pytest_run"

    with TestClient(app) as client:
        # Block reading .env
        blocked = client.post(
            "/execute",
            json={"action": "read_file", "arguments": {"path": ".env"}},
            headers=headers,
        )
        assert blocked.status_code == 200
        assert blocked.json()["ok"] is False

        # Create file inside sandbox
        created = client.post(
            "/execute",
            json={
                "action": "create_file",
                "arguments": {"path": str(sandbox_dir / "note.txt"), "content": "ECHO verified line 1\n"},
            },
            headers=headers,
        )
        assert created.status_code == 200
        assert created.json()["ok"] is True
        assert created.json()["verified"] is True

        # Content search
        searched = client.post(
            "/execute",
            json={
                "action": "search_file_contents",
                "arguments": {"pattern": "ECHO verified", "directory": str(sandbox_dir)},
            },
            headers=headers,
        )
        assert searched.status_code == 200
        assert len(searched.json()["matches"]) >= 1

        # Deleting requires confirmation
        unconfirmed_del = client.post(
            "/execute",
            json={"action": "delete_path", "arguments": {"path": str(sandbox_dir / "note.txt")}},
            headers=headers,
        )
        assert unconfirmed_del.json()["requires_confirmation"] is True

        confirmed_del = client.post(
            "/execute",
            json={"action": "delete_path", "arguments": {"path": str(sandbox_dir / "note.txt")}, "confirmed": True},
            headers=headers,
        )
        assert confirmed_del.json()["ok"] is True
        assert confirmed_del.json()["verified"] is True


def test_terminal_allowlist_and_emergency_stop() -> None:
    headers = {**_auth_headers(), "Origin": "http://localhost:3000"}
    with TestClient(app) as client:
        # Chained command blocked
        chained = client.post(
            "/execute",
            json={"action": "run_terminal", "arguments": {"command": "python --version && echo evil"}, "confirmed": True},
            headers=headers,
        )
        assert chained.json()["ok"] is False

        # Allowed single command passes
        py_ver = client.post(
            "/execute",
            json={"action": "run_terminal", "arguments": {"command": "python --version"}, "confirmed": True},
            headers=headers,
        )
        assert py_ver.json()["ok"] is True
        assert py_ver.json()["exit_code"] == 0

        # Emergency stop halts actions immediately until resumed
        stop = client.post("/emergency-stop", headers=headers)
        assert stop.json()["emergency_stop"] is True
        blocked = client.post("/execute", json={"action": "system_telemetry", "arguments": {}}, headers=headers)
        assert blocked.json()["ok"] is False
        client.post("/emergency-resume", headers=headers)
        assert not EMERGENCY_STOP_EVENT.is_set()


def test_long_audit_arguments_and_telemetry_resilience() -> None:
    headers = {**_auth_headers(), "Origin": "http://localhost:3000"}
    with TestClient(app) as client:
        sandbox_dir = get_agent_settings().data_path / "sandbox" / "audit_trunc_test"
        long_content = "A" * 5000
        created = client.post(
            "/execute",
            json={
                "action": "create_file",
                "arguments": {"path": str(sandbox_dir / "big.txt"), "content": long_content},
            },
            headers=headers,
        )
        assert created.status_code == 200
        assert created.json()["ok"] is True

        # Ensure /audit deserializes cleanly without JSONDecodeError even on >4000 char arguments
        audit_resp = client.get("/audit", headers=headers)
        assert audit_resp.status_code == 200
        assert len(audit_resp.json()["logs"]) >= 1

        # Cleanup sandbox file cleanly
        client.post(
            "/execute",
            json={"action": "delete_path", "arguments": {"path": str(sandbox_dir / "big.txt")}, "confirmed": True},
            headers=headers,
        )
