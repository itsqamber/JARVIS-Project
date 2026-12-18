"""Phase 8 tests: personal manager (SQLite) and smart clipboard helpers."""
from datetime import date, timedelta

import pytest

from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools.clipboard import build_clipboard_prompt
from tools.manager import PersonalManager, register_manager_tools
from tools.registry import ToolError, ToolRegistry


def test_task_lifecycle_and_due_soon():
    store = MemoryStore(":memory:")
    mgr = PersonalManager(store)

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    next_month = (date.today() + timedelta(days=30)).isoformat()

    id1 = mgr.add_task("Prepare client proposal", due_date=tomorrow, priority="high")
    id2 = mgr.add_task("Archive old demos", due_date=next_month, priority="low")

    assert len(mgr.list_tasks()) == 2
    due = mgr.due_soon(days=3)
    assert len(due) == 1 and due[0]["id"] == id1

    assert mgr.complete_task(id1) is True
    assert len(mgr.list_tasks()) == 1
    assert mgr.delete_task(id2) is True
    assert mgr.list_tasks() == []
    store.close()


def test_reminders_and_validation():
    store = MemoryStore(":memory:")
    mgr = PersonalManager(store)

    with pytest.raises(ToolError):
        mgr.add_task("   ")
    with pytest.raises(ToolError):
        mgr.add_task("Bad date", due_date="not-a-date")

    rid = mgr.add_reminder("Call client", remind_at="2026-12-20 15:30")
    assert rid >= 1
    assert "Call client" in mgr.format_schedule_summary()
    store.close()


def test_manager_registry_permissions():
    store = MemoryStore(":memory:")
    audit = AuditLog(store)
    stop = EmergencyStop()
    mgr = PersonalManager(store)

    reg_deny = ToolRegistry(audit, stop)
    register_manager_tools(reg_deny, mgr)
    with pytest.raises(ToolError):
        reg_deny.run("task_add", title="Blocked task")

    reg_allow = ToolRegistry(audit, stop, confirm=lambda name, args: True)
    register_manager_tools(reg_allow, mgr)
    assert "added" in reg_allow.run("task_add", title="Allowed task")
    assert "Allowed task" in reg_allow.run("task_list")
    store.close()


def test_clipboard_prompt_builders():
    assert "Urdu" in build_clipboard_prompt("translate", "Good morning", target_language="Urdu")
    assert "bullet points" in build_clipboard_prompt("summarize", "Long text here.")
    assert "grammar" in build_clipboard_prompt("improve", "he go to school")

    with pytest.raises(ToolError):
        build_clipboard_prompt("translate", "   ")
    with pytest.raises(ToolError):
        build_clipboard_prompt("unknown", "hello")