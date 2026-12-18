"""Tool registry: every action JARVIS can take is a named tool with a risk level."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk

log = logging.getLogger("jarvis.tools")
ConfirmFn = Callable[[str, dict[str, Any]], bool]


class ToolError(Exception):
    """A tool could not run. The message is safe to show the user."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    risk: Risk
    func: Callable[..., Any]


class ToolRegistry:
    def __init__(self, audit: AuditLog, stop: EmergencyStop, confirm: ConfirmFn | None = None) -> None:
        self._audit, self._stop = audit, stop
        self._confirm: ConfirmFn = confirm or (lambda name, args: False)  # deny by default
        self._tools: dict[str, Tool] = {}

    def register(self, name: str, description: str, risk: Risk, func: Callable[..., Any]) -> None:
        if name in self._tools:
            raise ValueError(f"Tool '{name}' is already registered.")
        self._tools[name] = Tool(name, description, risk, func)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def run(self, name: str, **kwargs: Any) -> str:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolError(f"Unknown tool '{name}'.")
        detail = "args: " + ", ".join(sorted(kwargs)) if kwargs else ""  # names only, never values

        if self._stop.active:
            self._audit.record(name, tool.risk, "blocked_by_stop", detail)
            raise ToolError("Emergency stop is active. No tools can run.")
        if tool.risk is not Risk.LOW and not self._confirm(name, kwargs):
            self._audit.record(name, tool.risk, "denied", detail)
            raise ToolError(f"Permission for '{name}' was not given.")
        try:
            result = tool.func(**kwargs)
        except Exception as exc:
            log.warning("Tool %s failed: %s", name, type(exc).__name__)
            self._audit.record(name, tool.risk, "error", f"{detail} | {type(exc).__name__}")
            raise ToolError(f"Tool '{name}' failed.") from None
        self._audit.record(name, tool.risk, "ok", detail)
        return str(result)