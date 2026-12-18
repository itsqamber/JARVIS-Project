"""Phase 3 tests: memory, permissions, audit, emergency stop."""
import pytest

from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ToolError, ToolRegistry


@pytest.fixture
def env():
    store = MemoryStore(":memory:")
    yield store, AuditLog(store), EmergencyStop()
    store.close()


def test_memory_survives_reopen_and_forget(tmp_path):
    path = tmp_path / "t.db"
    store = MemoryStore(path)
    mem_id = store.add_memory("I like tea")
    store.close()
    store = MemoryStore(path)
    assert store.list_memories() == [{"id": mem_id, "text": "I like tea"}]
    assert store.forget(mem_id) is True
    assert store.list_memories() == []
    with pytest.raises(ValueError):
        store.add_memory("   ")
    store.close()


def test_low_risk_tool_runs_and_is_audited(env):
    store, audit, stop = env
    reg = ToolRegistry(audit, stop)
    reg.register("add", "adds", Risk.LOW, lambda a, b: a + b)
    assert reg.run("add", a=2, b=3) == "5"
    row = audit.recent(1)[0]
    assert row["tool"] == "add" and row["outcome"] == "ok"
    assert "2" not in row["detail"] and "args: a, b" in row["detail"]  # names only


def test_risky_tool_denied_by_default(env):
    _, audit, stop = env
    reg = ToolRegistry(audit, stop)
    reg.register("open_app", "opens", Risk.MEDIUM, lambda: "opened")
    with pytest.raises(ToolError):
        reg.run("open_app")
    assert audit.recent(1)[0]["outcome"] == "denied"


def test_risky_tool_runs_when_confirmed(env):
    _, audit, stop = env
    reg = ToolRegistry(audit, stop, confirm=lambda name, args: True)
    reg.register("open_app", "opens", Risk.MEDIUM, lambda: "opened")
    assert reg.run("open_app") == "opened"


def test_emergency_stop_blocks_everything(env):
    _, audit, stop = env
    reg = ToolRegistry(audit, stop, confirm=lambda n, a: True)
    reg.register("ping", "pings", Risk.LOW, lambda: "pong")
    stop.trigger()
    with pytest.raises(ToolError):
        reg.run("ping")
    assert audit.recent(1)[0]["outcome"] == "blocked_by_stop"
    stop.reset()
    assert reg.run("ping") == "pong"


def test_tool_failure_hides_details(env):
    _, audit, stop = env
    reg = ToolRegistry(audit, stop)

    def boom():
        raise RuntimeError("secret-path-123")

    reg.register("boom", "fails", Risk.LOW, boom)
    with pytest.raises(ToolError) as err:
        reg.run("boom")
    assert "secret-path-123" not in str(err.value)
    assert audit.recent(1)[0]["outcome"] == "error"
    with pytest.raises(ToolError):
        reg.run("nonexistent")