"""Agent loop: the AI may call tools several times (search, read a page, search again) before it answers."""
from __future__ import annotations

from typing import Any, Callable

from core.tool_router import available_tool_specs, execute_tool_call, extract_tool_calls, strip_tool_calls

MAX_ROUNDS = 2
MAX_CALLS = 3
MAX_RESULT_CHARS = 3500
EVENT_CHARS = 1500


def agent_hint(registry: Any) -> str:
    """System-prompt text listing the tools and how to call them."""
    lines = [f"- {s['name']} ({s['risk']}): {s['description']}" for s in available_tool_specs(registry)]
    return (
        "\n\nTOOLS: you can use tools. To call one, write a line exactly like:\n"
        'TOOL_CALL: {"tool": "tool_name", "args": {"arg": "value"}}\n'
        "You may write several TOOL_CALL lines. LOW tools run immediately. MEDIUM tools run only if the user "
        "has switched Power Mode ON; if one is refused, tell the user to switch Power Mode on. "
        "Never claim a tool ran until you see its result.\nAvailable tools:\n" + "\n".join(lines)
    )


def run_agent(
    ask: Callable[[str], str],
    registry: Any,
    text: str,
    max_rounds: int = MAX_ROUNDS,
    should_stop: Callable[[], bool] | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Ask the AI; run the tools it requests; give it the results; repeat until it answers.

    Returns (final answer, list of tool events). The registry decides what is allowed.
    """
    def note(message: str) -> None:
        if on_progress:
            on_progress(message)

    events: list[dict[str, Any]] = []
    note("Soch raha hoon...")
    reply = ask(text)
    for _ in range(max_rounds):
        calls = extract_tool_calls(reply)
        if not calls:
            return reply, events
        results = []
        for call in calls[:MAX_CALLS]:
            if should_stop and should_stop():
                return "Emergency stop is ON, so I stopped. Press Resume when you want to continue.", events
            name = str(call.get("tool", ""))
            args = call.get("args") if isinstance(call.get("args"), dict) else {}
            note(f"Tool chala raha hoon: {name}({', '.join(f'{k}={str(v)[:30]}' for k, v in list(args.items())[:2])})")
            outcome = execute_tool_call(registry, name, args, confirm_high_risk=lambda *_: True)
            events.append({"tool": name, "args": args, "ok": outcome.ok, "output": outcome.output[:EVENT_CHARS]})
            results.append(f"[{name}] {'OK' if outcome.ok else 'FAILED'}: {outcome.output[:MAX_RESULT_CHARS]}")
        note("Nateeje parh kar jawab bana raha hoon...")
        reply = ask(
            "Tool results:\n" + "\n\n".join(results)
            + "\n\nIf you still need information, call another tool (refine the search words, or open a promising "
              "page with fetch_url). Otherwise answer the user now, in the user's language, using these results. "
              "Name your sources. Do not paste raw tool output."
        )
    cleaned = strip_tool_calls(reply)
    return cleaned or "Maine kaafi koshish ki, lekin mukammal jawab nahi bana sakha. Sawal thora badal kar poochhein.", events
