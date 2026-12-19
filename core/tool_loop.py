"""One round of tool use: the AI asks for tools, JARVIS runs them, the AI answers using the results."""
from __future__ import annotations

from typing import Any, Callable

from core.tool_router import available_tool_specs, execute_tool_call, extract_tool_calls, strip_tool_calls

MAX_CALLS = 3
MAX_RESULT_CHARS = 3000


def tools_hint(registry: Any, low_only: bool = False) -> str:
    """Text for the system prompt that tells the AI which tools exist and how to call them."""
    specs = available_tool_specs(registry)
    if low_only:
        specs = [s for s in specs if str(s["risk"]).upper() == "LOW"]
    lines = [f"- {s['name']} ({s['risk']}): {s['description']}" for s in specs]
    note = "Only these LOW risk tools can run here. " if low_only else ""
    return (
        "\n\nUPDATE (overrides any earlier 'chat only' rule): you can use tools. "
        "To use one, write a line exactly like:\n"
        'TOOL_CALL: {"tool": "tool_name", "args": {}}\n'
        + note
        + "Never claim a tool ran until you see its result.\nTools:\n"
        + "\n".join(lines)
    )


def run_with_tools(ask: Callable[[str], str], registry: Any, text: str) -> str:
    """Ask the AI, run any tools it requests (the registry decides what is allowed), then let it answer."""
    reply = ask(text)
    calls = extract_tool_calls(reply)
    if not calls:
        return reply
    results = []
    for call in calls[:MAX_CALLS]:
        name = str(call.get("tool", ""))
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        # the real permission check happens inside registry.run (deny by default on the web)
        outcome = execute_tool_call(registry, name, args, confirm_high_risk=lambda *_: True)
        status = "OK" if outcome.ok else "FAILED"
        results.append(f"[{name}] {status}: {outcome.output[:MAX_RESULT_CHARS]}")
    followup = ask(
        "Tool results:\n" + "\n\n".join(results)
        + "\n\nNow answer the user using these results. Do not write another TOOL_CALL line."
    )
    return strip_tool_calls(followup) or followup