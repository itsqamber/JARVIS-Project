"""Safe, risk-gated tool dispatcher for JARVIS HUD & CLI."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable

from security.permissions import RiskLevel
from tools.registry import ToolError, ToolRegistry


@dataclass
class ToolCallResult:
    tool_name: str
    ok: bool
    output: str
    denied: bool = False


_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_TOOL_LINE = re.compile(
    r"^[ \t]*TOOL_CALL\s*:\s*(\{.*\})\s*$",
    re.IGNORECASE | re.MULTILINE,
)

# Keywords that indicate a tool-worthy request in Roman Urdu, Urdu script, or English.
_TIME_WORDS = ("time", "waqt", "baje", "date", "tareekh", "ٹائم", "وقت", "ڈیٹ", "تاریخ")
_SYS_WORDS = ("system info", "pc info", "specs", "ram", "cpu")
_TASK_LIST_WORDS = ("my tasks", "list tasks", "tasks", "schedule", "کام", "ٹاسک")


def extract_tool_calls(text: str) -> list[dict[str, Any]]:
    """Extract explicit JSON tool calls from AI output if present."""
    calls: list[dict[str, Any]] = []

    for match in _TOOL_LINE.finditer(text):
        parsed = _safe_load_json(match.group(1))
        if isinstance(parsed, dict) and isinstance(parsed.get("tool"), str):
            calls.append(parsed)

    if calls:
        return calls

    for match in _JSON_BLOCK.finditer(text):
        parsed = _safe_load_json(match.group(1))
        if isinstance(parsed, dict) and isinstance(parsed.get("tool"), str):
            calls.append(parsed)

    return calls


def strip_tool_calls(text: str) -> str:
    """Remove TOOL_CALL lines or JSON tool blocks before displaying to the user."""
    cleaned = _TOOL_LINE.sub("", text)
    cleaned = _JSON_BLOCK.sub("", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _safe_load_json(raw: str) -> Any:
    try:
        return json.loads(raw.strip())
    except Exception:
        return None


def infer_quick_tool(user_text: str) -> tuple[str, dict[str, Any]] | None:
    """Fast deterministic routing for common Roman Urdu, Urdu, and English requests."""
    lower = user_text.lower().strip()

    if any(w in lower for w in _TIME_WORDS):
        return ("current_time", {})
    if any(w in lower for w in _SYS_WORDS):
        return ("system_info", {})
    if any(w in lower for w in _TASK_LIST_WORDS) and not any(
        k in lower for k in ("add", "create", "naye", "naya", "likho", "شامل")
    ):
        return ("task_list", {})
    return None


def available_tool_specs(registry: ToolRegistry) -> list[dict[str, Any]]:
    """Return a compact schema summary of registered tools for system prompts."""
    specs: list[dict[str, Any]] = []
    tools_map = getattr(registry, "_tools", {})
    if not isinstance(tools_map, dict):
        return specs
    for name, tool in sorted(tools_map.items()):
        risk = getattr(tool, "risk", RiskLevel.LOW)
        risk_name = getattr(risk, "name", str(risk))
        specs.append(
            {
                "name": name,
                "description": getattr(tool, "description", ""),
                "risk": risk_name,
            }
        )
    return specs


def execute_tool_call(
    registry: ToolRegistry,
    tool_name: str,
    args: dict[str, Any] | None = None,
    confirm_high_risk: Callable[[str, str, dict[str, Any]], bool] | None = None,
) -> ToolCallResult:
    """Execute a registered tool with risk-aware confirmation."""
    payload = args or {}
    tools_map = getattr(registry, "_tools", {})
    tool = tools_map.get(tool_name) if isinstance(tools_map, dict) else None

    if tool is None:
        return ToolCallResult(
            tool_name=tool_name,
            ok=False,
            output=f"Unknown tool: {tool_name}",
        )

    risk = getattr(tool, "risk", RiskLevel.LOW)
    if risk in (RiskLevel.MEDIUM, RiskLevel.HIGH):
        if confirm_high_risk is None:
            return ToolCallResult(
                tool_name=tool_name,
                ok=False,
                output=f"Confirmation required for {risk.name} tool '{tool_name}'.",
                denied=True,
            )
        approved = confirm_high_risk(tool_name, risk.name, payload)
        if not approved:
            return ToolCallResult(
                tool_name=tool_name,
                ok=False,
                output=f"Action '{tool_name}' cancelled by user.",
                denied=True,
            )

    try:
        raw_result = registry.run(tool_name, **payload)
        return ToolCallResult(tool_name=tool_name, ok=True, output=str(raw_result))
    except ToolError as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"ToolError: {exc}")
    except TypeError as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"Invalid arguments: {exc}")
    except Exception as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"{type(exc).__name__}: {exc}")