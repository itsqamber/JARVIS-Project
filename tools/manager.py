"""Personal Manager: SQLite-backed tasks, deadlines, and reminders."""
from __future__ import annotations

import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from memory.store import MemoryStore
from security.permissions import Risk
from tools.registry import ToolError, ToolRegistry

_MANAGER_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    title TEXT NOT NULL,
    due_date TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL DEFAULT 'normal',
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    message TEXT NOT NULL,
    remind_at TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0
);
"""

_VALID_PRIORITIES = {"low", "normal", "high"}


class PersonalManager:
    """Manage tasks, deadlines, and reminders inside the existing SQLite store."""

    def __init__(self, store: MemoryStore) -> None:
        self._db: sqlite3.Connection = store.db
        self._db.executescript(_MANAGER_SCHEMA)
        self._db.commit()

    @staticmethod
    def _validate_iso_date(value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        try:
            date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ToolError("Use YYYY-MM-DD format for due dates.") from exc
        return cleaned

    def add_task(self, title: str, due_date: str = "", priority: str = "normal") -> int:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ToolError("Task title cannot be empty.")
        clean_priority = (priority or "normal").strip().lower()
        if clean_priority not in _VALID_PRIORITIES:
            clean_priority = "normal"
        clean_due = self._validate_iso_date(due_date)

        cur = self._db.execute(
            "INSERT INTO tasks (created_at, title, due_date, priority, done) VALUES (?, ?, ?, ?, 0)",
            (time.time(), clean_title, clean_due, clean_priority),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def list_tasks(self, include_done: bool = False) -> list[dict]:
        query = "SELECT id, title, due_date, priority, done FROM tasks"
        if not include_done:
            query += " WHERE done = 0"
        query += " ORDER BY CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date ASC, id ASC"
        rows = self._db.execute(query).fetchall()
        return [dict(r) for r in rows]

    def complete_task(self, task_id: int) -> bool:
        cur = self._db.execute("UPDATE tasks SET done = 1 WHERE id = ?", (int(task_id),))
        self._db.commit()
        return cur.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        cur = self._db.execute("DELETE FROM tasks WHERE id = ?", (int(task_id),))
        self._db.commit()
        return cur.rowcount > 0

    def due_soon(self, days: int = 3) -> list[dict]:
        today = date.today()
        limit = today + timedelta(days=max(0, int(days)))
        rows = self._db.execute(
            "SELECT id, title, due_date, priority FROM tasks WHERE done = 0 AND due_date != '' ORDER BY due_date ASC"
        ).fetchall()
        upcoming: list[dict] = []
        for r in rows:
            try:
                due = date.fromisoformat(r["due_date"])
            except ValueError:
                continue
            if due <= limit:
                item = dict(r)
                item["overdue"] = due < today
                upcoming.append(item)
        return upcoming

    def add_reminder(self, message: str, remind_at: str = "") -> int:
        clean_msg = (message or "").strip()
        if not clean_msg:
            raise ToolError("Reminder message cannot be empty.")
        clean_at = (remind_at or "").strip()
        if clean_at:
            try:
                datetime.fromisoformat(clean_at)
            except ValueError as exc:
                raise ToolError("Use ISO format (YYYY-MM-DD HH:MM) for remind_at.") from exc

        cur = self._db.execute(
            "INSERT INTO reminders (created_at, message, remind_at, done) VALUES (?, ?, ?, 0)",
            (time.time(), clean_msg, clean_at),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def list_reminders(self, include_done: bool = False) -> list[dict]:
        query = "SELECT id, message, remind_at, done FROM reminders"
        if not include_done:
            query += " WHERE done = 0"
        query += " ORDER BY CASE WHEN remind_at = '' THEN 1 ELSE 0 END, remind_at ASC, id ASC"
        rows = self._db.execute(query).fetchall()
        return [dict(r) for r in rows]

    def format_schedule_summary(self) -> str:
        tasks = self.list_tasks(include_done=False)
        reminders = self.list_reminders(include_done=False)
        lines: list[str] = []
        if tasks:
            lines.append("Open Tasks:")
            for t in tasks:
                due = f" (due {t['due_date']})" if t["due_date"] else ""
                lines.append(f"  #{t['id']} [{t['priority']}] {t['title']}{due}")
        else:
            lines.append("Open Tasks: none")

        if reminders:
            lines.append("Reminders:")
            for r in reminders:
                when = f" @ {r['remind_at']}" if r["remind_at"] else ""
                lines.append(f"  #{r['id']} {r['message']}{when}")
        else:
            lines.append("Reminders: none")
        return "\n".join(lines)


def register_manager_tools(registry: ToolRegistry, manager: PersonalManager) -> None:
    def _add_task(title: str, due_date: str = "", priority: str = "normal") -> str:
        tid = manager.add_task(title, due_date=due_date, priority=priority)
        return f"Task #{tid} added."

    def _list_tasks() -> str:
        return manager.format_schedule_summary()

    def _complete_task(task_id: int) -> str:
        return "Task completed." if manager.complete_task(task_id) else "Task not found."

    def _due_soon(days: int = 3) -> str:
        items = manager.due_soon(days=days)
        if not items:
            return f"No tasks due in the next {days} day(s)."
        return "\n".join(
            f"- #{i['id']} {i['title']} (due {i['due_date']}{', OVERDUE' if i['overdue'] else ''})"
            for i in items
        )

    registry.register("task_add", "Add a task with optional due date and priority.", Risk.MEDIUM, _add_task)
    registry.register("task_list", "List open tasks and reminders.", Risk.LOW, _list_tasks)
    registry.register("task_done", "Mark a task as completed.", Risk.MEDIUM, _complete_task)
    registry.register("task_due_soon", "Show tasks due within N days.", Risk.LOW, _due_soon)