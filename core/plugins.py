"""Plugin loader: safely discover and register external tools from plugins/*.py."""
from __future__ import annotations

import importlib.util
import logging
from dataclasses import dataclass
from pathlib import Path

from tools.registry import ToolRegistry

log = logging.getLogger("jarvis.plugins")


@dataclass(frozen=True)
class PluginReport:
    name: str
    loaded: bool
    detail: str = ""


def load_plugins(plugins_dir: Path, registry: ToolRegistry) -> list[PluginReport]:
    """Load valid plugins from `plugins_dir` and call `register(registry)`."""
    reports: list[PluginReport] = []
    root = Path(plugins_dir)
    if not root.exists() or not root.is_dir():
        return reports

    for path in sorted(root.glob("*.py")):
        if path.name == "__init__.py" or path.name.startswith("_"):
            continue
        module_name = f"jarvis_plugin_{path.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, str(path))
            if spec is None or spec.loader is None:
                reports.append(PluginReport(path.stem, False, "Invalid module spec"))
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            register_fn = getattr(module, "register", None)
            if not callable(register_fn):
                reports.append(PluginReport(path.stem, False, "Missing callable register(registry)"))
                continue

            register_fn(registry)
            reports.append(PluginReport(path.stem, True, "registered"))
        except Exception as exc:
            log.warning("Plugin '%s' failed (%s): %s", path.stem, type(exc).__name__, exc)
            reports.append(PluginReport(path.stem, False, type(exc).__name__))

    return reports