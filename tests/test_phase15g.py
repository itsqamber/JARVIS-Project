"""Phase 15G tests: tolerant tool-call parsing."""
from core.tool_loop import run_with_tools
from core.tool_router import extract_tool_calls, strip_tool_calls
from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ToolRegistry

CALL = '{"tool": "web_search", "args": {"query": "news"}}'


def test_stray_bracket_after_the_call_is_ignored():
    text = f"TOOL_CALL: {CALL}]"
    assert extract_tool_calls(text) == [{"tool": "web_search", "args": {"query": "news"}}]
    assert strip_tool_calls(text) == ""


def test_backticks_and_bullets_around_the_call():
    assert len(extract_tool_calls(f"`TOOL_CALL: {CALL}`")) == 1
    assert len(extract_tool_calls(f"- TOOL_CALL: {CALL}")) == 1


def test_nested_braces_in_arguments():
    call = '{"tool": "write_site", "args": {"site": "x", "files": {"index.html": "<p>{a}</p>"}}}'
    assert extract_tool_calls(f"TOOL_CALL: {call}")[0]["args"]["files"]["index.html"] == "<p>{a}</p>"


def test_mentioning_the_word_in_prose_is_not_a_call():
    assert extract_tool_calls(f"You can write TOOL_CALL: {CALL} to search.") == []
    assert extract_tool_calls("TOOL_CALL: not json at all") == []


def test_text_around_the_call_is_kept():
    out = strip_tool_calls(f"Ek second.\nTOOL_CALL: {CALL}]\nShukriya.")
    assert "Ek second." in out and "Shukriya." in out and "TOOL_CALL" not in out and "]" not in out


def test_normal_json_code_block_is_not_removed():
    text = 'Example:\n```json\n{"a": 1}\n```\n' + f"TOOL_CALL: {CALL}"
    out = strip_tool_calls(text)
    assert '{"a": 1}' in out and "TOOL_CALL" not in out


def test_full_loop_survives_the_stray_bracket():
    store = MemoryStore(":memory:")
    reg = ToolRegistry(AuditLog(store), EmergencyStop())
    reg.register("web_search", "Search. args: query", Risk.LOW, lambda query: f"found {query}")
    replies = [f"TOOL_CALL: {CALL}]", "Yeh khabrein hain."]
    prompts = []

    def ask(text):
        prompts.append(text)
        return replies.pop(0)

    assert run_with_tools(ask, reg, "news?") == "Yeh khabrein hain."
    assert "found news" in prompts[1]