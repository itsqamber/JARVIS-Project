"""Audit log: a permanent record of every tool request and what happened."""
from __future__ import annotations

import time

from memory.store import MemoryStore
from security.permissions import Risk


class AuditLog:
    def __init__(self, store: MemoryStore) -> None:
        self._db = store.db

    def record(self, tool: str, risk: Risk, outcome: str, detail: str = "") -> None:
        self._db.execute(
            "INSERT INTO audit (ts, tool, risk, outcome, detail) VALUES (?, ?, ?, ?, ?)",
            (time.time(), tool, risk.value, outcome, detail),
        )
        self._db.commit()

    def recent(self, limit: int = 20) -> list[dict]:
        rows = self._db.execute(
            "SELECT ts, tool, risk, outcome, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]