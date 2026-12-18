"""Phase 14 tests - risk-gated tool router & extraction."""
from core.tool_router import (
    RiskLevel,
    available_tool_specs,
    execute_tool_call,
    extract_tool_calls,
    infer_quick_tool,
    strip_tool_calls,
)
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools.registry import ToolRegistry


def _make_registry(tmp_path) -> ToolRegistry:
    store = MemoryStore(str(tmp_path / "t.db"))
    audit = AuditLog(store)
    stop = EmergencyStop()
    reg = ToolRegistry(audit, stop, confirm=lambda _n, _a: True)

    def _ping(name: str = "world") -> str:
        return f"pong:{name}"

    def _wipe() -> str:
        return "wiped"

    reg.register("ping", "Ping test", RiskLevel.LOW, _ping)
    reg.register("wipe_data", "Destructive test", RiskLevel.HIGH, _wipe)
    return reg


def test_extract_and_strip_tool_calls():
    reply = 'Main check karta hoon.\nTOOL_CALL: {"tool": "doc_search", "args": {"query": "notes"}}\nURDU: میں چیک کرتا ہوں۔'
    calls = extract_tool_calls(reply)
    assert calls == [{"tool": "doc_search", "args": {"query": "notes"}}]
    cleaned = strip_calls = strip_tool_calls(reply)
    assert "TOOL_CALL" not in cleaned
    assert "Main check karta hoon." in cleaned


def test_infer_quick_tool_urdu_and_roman():
    assert infer_quick_tool("اس وقت کرنٹ ٹائم کیا ہو رہا ہے اور ڈیٹ بھی") == ("current_time", {})
    assert infer_quick_tool("abhi kya waqt hai") == ("current_time", {})
    assert infer_quick_tool("system info dikhao") == ("system_info", {})
    assert infer_quick_tool("my tasks") == ("task_list", {})


def test_execute_low_and_high_risk_gating(tmp_path):
    reg = _make_registry(tmp_path)
    assert len(available_tool_specs(reg)) == 2

    low_res = execute_tool_call(reg, "ping", {"name": "jarvis"})
    assert low_res.ok and low_res.output == "pong:jarvis"

    denied = execute_tool_call(reg, "wipe_data", {}, confirm_high_risk=lambda _n, _r, _a: False)
    assert not denied.ok and denied.denied

    allowed = execute_tool_call(reg, "wipe_data", {}, confirm_high_risk=lambda _n, _r, _a: True)
    assert allowed.ok and allowed.output == "wiped"
