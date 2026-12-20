"""Safe, risk-gated tool dispatcher for JARVIS HUD & CLI."""
from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from tools.registry import ToolError, ToolRegistry

try:
    from tools.registry import RiskLevel  # type: ignore[attr-defined]
except Exception:
    class RiskLevel(str, Enum):
        LOW = "LOW"
        MEDIUM = "MEDIUM"
        HIGH = "HIGH"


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

_TIME_WORDS = ("time", "waqt", "baje", "date", "tareekh", "ٹائم", "وقت", "ڈیٹ", "تاریخ")
_SYS_WORDS = ("system info", "pc info", "specs", "ram", "cpu")
_TASK_LIST_WORDS = ("my tasks", "list tasks", "tasks", "schedule", "کام", "ٹاسک")


_TOOL_START = re.compile(r"^[ \t]*(?:[`*>-]+[ \t]*)?TOOL_CALL\s*:\s*", re.IGNORECASE | re.MULTILINE)
_DECODER = json.JSONDecoder(strict=False)


def _tool_call_at(text: str, match: re.Match[str]) -> tuple[dict[str, Any], int] | None:
    """Parse the JSON object that follows TOOL_CALL:. Anything after its closing brace (like a stray ]) is ignored."""
    start = text.find("{", match.end())
    if start == -1 or text[match.end():start].strip():
        return None
    try:
        parsed, end = _DECODER.raw_decode(text, start)
    except ValueError:
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("tool"), str):
        return parsed, end
    return None


def extract_tool_calls(text: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for match in _TOOL_START.finditer(text):
        found = _tool_call_at(text, match)
        if found:
            calls.append(found[0])
    if calls:
        return calls
    for match in _JSON_BLOCK.finditer(text):
        parsed = _safe_load_json(match.group(1))
        if isinstance(parsed, dict) and isinstance(parsed.get("tool"), str):
            calls.append(parsed)
    return calls


def strip_tool_calls(text: str) -> str:
    pieces: list[str] = []
    last = 0
    for match in _TOOL_START.finditer(text):
        found = _tool_call_at(text, match)
        if not found or match.start() < last:
            continue
        line_end = text.find("\n", found[1])
        pieces.append(text[last:match.start()])
        last = len(text) if line_end == -1 else line_end
    pieces.append(text[last:])

    def _drop_tool_blocks(block: re.Match[str]) -> str:
        parsed = _safe_load_json(block.group(1))
        is_call = isinstance(parsed, dict) and isinstance(parsed.get("tool"), str)
        return "" if is_call else block.group(0)

    cleaned = _JSON_BLOCK.sub(_drop_tool_blocks, "".join(pieces))
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _safe_load_json(raw: str) -> Any:
    try:
        return json.loads(raw.strip())
    except Exception:
        return None


def infer_quick_tool(user_text: str) -> tuple[str, dict[str, Any]] | None:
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
    risk_name = getattr(risk, "name", str(risk)).upper()
    if risk_name in ("MEDIUM", "HIGH"):
        if confirm_high_risk is None:
            return ToolCallResult(
                tool_name=tool_name,
                ok=False,
                output=f"Confirmation required for {risk_name} tool '{tool_name}'.",
                denied=True,
            )
        approved = confirm_high_risk(tool_name, risk_name, payload)
        if not approved:
            return ToolCallResult(
                tool_name=tool_name,
                ok=False,
                output=f"Action '{tool_name}' cancelled by user.",
                denied=True,
            )

    try:
        sig = inspect.signature(registry.run)
        params = list(sig.parameters.values())
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        positional_params = [
            p
            for p in params
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]

        if has_var_kw:
            safe_payload = dict(payload)
            if len(positional_params) >= 1 and positional_params[0].name == "name":
                safe_payload.pop("name", None)
            raw_result = registry.run(tool_name, **safe_payload)
        elif len(positional_params) >= 2:
            raw_result = registry.run(tool_name, payload)
        else:
            raw_result = registry.run(tool_name)
        return ToolCallResult(tool_name=tool_name, ok=True, output=str(raw_result))
    except ToolError as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"ToolError: {exc}")
    except TypeError as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"Invalid arguments: {exc}")
    except Exception as exc:
        return ToolCallResult(tool_name=tool_name, ok=False, output=f"{type(exc).__name__}: {exc}")
