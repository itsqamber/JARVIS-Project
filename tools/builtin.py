"""Built-in safe tools. No shell access: apps come from a fixed allow-list."""
from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ConfirmFn, ToolRegistry

ALLOWED_APPS = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe"}
MAX_RESULTS = 20
MAX_SCANNED = 20000


def current_time() -> str:
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


def _ram_text() -> str:
    if sys.platform != "win32":
        return "unavailable"

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return "unavailable"
    gb = 1024 ** 3
    return f"{status.ullAvailPhys / gb:.1f} GB free of {status.ullTotalPhys / gb:.1f} GB"


def system_info() -> str:
    try:
        disk = shutil.disk_usage(Path(__file__).anchor or "/")
        disk_text = f"{disk.free / 1024 ** 3:.1f} GB free of {disk.total / 1024 ** 3:.1f} GB"
    except OSError:
        disk_text = "unavailable"
    return "\n".join([
        f"System: {platform.platform()}",
        f"Python: {platform.python_version()}",
        f"CPU cores: {os.cpu_count()}",
        f"RAM: {_ram_text()}",
        f"Disk: {disk_text}",
        "Temperature: unavailable (not read yet)",
    ])


def open_app(name: str) -> str:
    exe = ALLOWED_APPS.get(str(name).strip().lower())
    if exe is None:
        return f"'{name}' is not allowed. Allowed apps: {', '.join(sorted(ALLOWED_APPS))}."
    subprocess.Popen([exe])  # fixed list, no shell
    return f"Opened {name}."


def make_find_files(approved_dirs: tuple[Path, ...]) -> Callable[[str], str]:
    def find_files(pattern: str) -> str:
        needle = str(pattern).strip().lower()
        if not needle:
            return "Give part of a file name to search for."
        found: list[str] = []
        scanned = 0
        for root in approved_dirs:
            if not Path(root).is_dir():
                continue
            for dirpath, _dirs, files in os.walk(root):  # does not follow symlinks
                for fname in files:
                    scanned += 1
                    if needle in fname.lower():
                        found.append(str(Path(dirpath) / fname))
                        if len(found) >= MAX_RESULTS:
                            return "\n".join(found) + f"\n(showing first {MAX_RESULTS})"
                if scanned >= MAX_SCANNED:
                    return "\n".join(found) + "\n(search stopped: too many files)" if found else "Search stopped: too many files."
        return "\n".join(found) if found else "No files found in approved folders."

    return find_files


def build_registry(settings: Any, audit: AuditLog, stop: EmergencyStop, confirm: ConfirmFn | None = None) -> ToolRegistry:
    reg = ToolRegistry(audit, stop, confirm)
    reg.register("current_time", "Show date and time", Risk.LOW, current_time)
    reg.register("system_info", "Show basic system info", Risk.LOW, system_info)
    reg.register("find_files", "Find files by name in approved folders", Risk.LOW,
                 make_find_files(tuple(settings.approved_dirs)))
    reg.register("open_app", "Open an allowed app", Risk.MEDIUM, open_app)
    return reg