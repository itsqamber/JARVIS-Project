"""Phase 15F tests: tool use for the web chat."""
from core.tool_loop import run_with_tools, tools_hint
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ToolRegistry


class FakeAsk:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, text):
        self.prompts.append(text)
        return self.replies.pop(0)


def make_registry():
    store = MemoryStore(":memory:")
    reg = ToolRegistry(AuditLog(store), EmergencyStop())
    reg.register("search", "Search the web. args: query", Risk.LOW, lambda query: f"results for {query}")
    reg.register("open_app", "Open an app. args: target", Risk.MEDIUM, lambda target: "opened")
    return reg


def test_plain_answer_is_returned_untouched():
    ask = FakeAsk(["Salam!"])
    assert run_with_tools(ask, make_registry(), "hi") == "Salam!"
    assert len(ask.prompts) == 1


def test_low_risk_tool_runs_and_result_goes_back_to_the_ai():
    ask = FakeAsk(['TOOL_CALL: {"tool": "search", "args": {"query": "news"}}', "Yeh hain khabrein."])
    assert run_with_tools(ask, make_registry(), "latest news") == "Yeh hain khabrein."
    assert "results for news" in ask.prompts[1] and "OK" in ask.prompts[1]


def test_medium_risk_tool_is_refused_without_permission():
    ask = FakeAsk(['TOOL_CALL: {"tool": "open_app", "args": {"target": "notepad"}}', "Mujhe ijazat nahi mili."])
    run_with_tools(ask, make_registry(), "open notepad")
    assert "FAILED" in ask.prompts[1] and "opened" not in ask.prompts[1]


def test_unknown_tool_is_reported_not_crashing():
    ask = FakeAsk(['TOOL_CALL: {"tool": "nope", "args": {}}', "Ok."])
    assert run_with_tools(ask, make_registry(), "x") == "Ok."
    assert "Unknown tool" in ask.prompts[1]


def test_hint_lists_only_low_risk_tools_on_the_web():
    hint = tools_hint(make_registry(), low_only=True)
    assert "search" in hint and "open_app" not in hint and "TOOL_CALL" in hint
    assert "open_app" in tools_hint(make_registry(), low_only=False)