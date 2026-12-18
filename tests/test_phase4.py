"""Phase 4 tests."""
from types import SimpleNamespace

import pytest

from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools import builtin
from tools.registry import ToolError


def test_time_and_sysinfo():
    assert len(builtin.current_time()) > 10
    info = builtin.system_info()
    assert "Python" in info and "CPU cores" in info


def test_find_files_stays_inside_approved_folder(tmp_path):
    approved, other = tmp_path / "approved", tmp_path / "other"
    approved.mkdir()
    other.mkdir()
    (approved / "notes.txt").write_text("x")
    (other / "notes_secret.txt").write_text("x")
    find = builtin.make_find_files((approved,))
    result = find("notes")
    assert "notes.txt" in result
    assert "secret" not in result
    assert "Give part" in find("  ")


def test_open_app_only_from_allow_list(monkeypatch):
    launched = []
    monkeypatch.setattr("subprocess.Popen", lambda args: launched.append(args))
    assert "not allowed" in builtin.open_app("cmd")
    assert launched == []
    builtin.open_app("notepad")
    assert launched == [["notepad.exe"]]


def test_registry_asks_before_opening_app(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr("subprocess.Popen", lambda args: launched.append(args))
    store = MemoryStore(":memory:")
    reg = builtin.build_registry(SimpleNamespace(approved_dirs=(tmp_path,)), AuditLog(store), EmergencyStop())
    with pytest.raises(ToolError):  # no confirm function = denied
        reg.run("open_app", app_name="notepad")
    assert launched == []
    assert reg.run("current_time")
    store.close()


def test_registry_has_expected_tools(tmp_path):
    store = MemoryStore(":memory:")
    reg = builtin.build_registry(SimpleNamespace(approved_dirs=(tmp_path,)), AuditLog(store), EmergencyStop())
    assert reg.names() == ["current_time", "find_files", "open_app", "system_info"]
    store.close()