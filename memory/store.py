"""SQLite storage: approved long-term memories and the audit log."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    tool TEXT NOT NULL,
    risk TEXT NOT NULL,
    outcome TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


class MemoryStore:
    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(_SCHEMA)
        self._db.commit()

    @property
    def db(self) -> sqlite3.Connection:
        return self._db

    def add_memory(self, text: str) -> int:
        text = text.strip()
        if not text:
            raise ValueError("Memory text is empty.")
        cur = self._db.execute("INSERT INTO memories (ts, text) VALUES (?, ?)", (time.time(), text))
        self._db.commit()
        return int(cur.lastrowid)

    def list_memories(self) -> list[dict]:
        rows = self._db.execute("SELECT id, text FROM memories ORDER BY id").fetchall()
        return [{"id": r["id"], "text": r["text"]} for r in rows]

    def forget(self, memory_id: int) -> bool:
        cur = self._db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self._db.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        self._db.close()