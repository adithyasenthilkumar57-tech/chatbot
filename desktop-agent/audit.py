"""Local SQLite action & execution audit log for ECHO Desktop Agent."""

from datetime import datetime, timezone
import json
import sqlite3
from threading import Lock
from typing import Any
from uuid import uuid4

from config import get_agent_settings


class AgentAuditStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._db_path = get_agent_settings().data_path / "agent_audit.db"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_audit_logs (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    status TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 0,
                    summary TEXT,
                    error TEXT
                )
                """
            )
            conn.commit()

    def record(
        self,
        *,
        action: str,
        arguments: dict[str, Any],
        risk_level: str,
        status: str,
        verified: bool = False,
        summary: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        entry_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_audit_logs
                (id, created_at, action, arguments_json, risk_level, status, verified, summary, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    now,
                    action,
                    json.dumps(arguments, default=str)[:4000],
                    risk_level,
                    status,
                    1 if verified else 0,
                    summary,
                    error,
                ),
            )
            conn.commit()
        return {"id": entry_id, "created_at": now, "action": action, "status": status}

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_audit_logs ORDER BY created_at DESC LIMIT ?",
                (min(max(1, limit), 200),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "action": r["action"],
                "arguments": json.loads(r["arguments_json"]),
                "risk_level": r["risk_level"],
                "status": r["status"],
                "verified": bool(r["verified"]),
                "summary": r["summary"],
                "error": r["error"],
            }
            for r in rows
        ]


audit_store = AgentAuditStore()
