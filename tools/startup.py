"""Windows auto-start: a small .vbs file in your Startup folder.

  python -m tools.startup install      # start JARVIS HUD when you log in
  python -m tools.startup status
  python -m tools.startup uninstall

No admin rights, no registry changes. Uninstall just deletes the file.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPT_NAME = "JARVIS_autostart.vbs"
ALLOWED_ARGS = {"--hud", "--web"}
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class StartupError(Exception):
    """Auto-start could not be changed. The message is safe to show the user."""


def startup_folder() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise StartupError("APPDATA is not set. Auto-start works on Windows only.")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _pythonw() -> Path:
    exe = Path(sys.executable)
    windowless = exe.with_name("pythonw.exe")  # runs without a black console window
    return windowless if windowless.is_file() else exe


def _vbs_quote(path: str) -> str:
    if '"' in path:
        raise StartupError("Paths containing a double quote are not supported.")
    return '""' + path + '""'


def build_script(project_root: Path, python_exe: Path, args: str) -> str:
    if args not in ALLOWED_ARGS:
        raise StartupError(f"Auto-start option must be one of: {', '.join(sorted(ALLOWED_ARGS))}.")
    root = str(project_root)
    if '"' in root:
        raise StartupError("Paths containing a double quote are not supported.")
    command = f"{_vbs_quote(str(python_exe))} {_vbs_quote(str(project_root / 'main.py'))} {args}"
    return "\r\n".join([
        "' Created by JARVIS. Delete this file or run: python -m tools.startup uninstall",
        'Set sh = CreateObject("WScript.Shell")',
        f'sh.CurrentDirectory = "{root}"',
        f'sh.Run "{command}", 0, False',
        "",
    ])


def install(project_root: Path | None = None, args: str = "--hud",
            folder: Path | None = None, python_exe: Path | None = None) -> Path:
    root = Path(project_root or PROJECT_ROOT)
    target_dir = Path(folder) if folder else startup_folder()
    script = build_script(root, python_exe or _pythonw(), args)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / SCRIPT_NAME
    path.write_text(script, encoding="utf-16")  # WSH reads UTF-16 with BOM
    return path


def uninstall(folder: Path | None = None) -> bool:
    path = (Path(folder) if folder else startup_folder()) / SCRIPT_NAME
    if path.is_file():
        path.unlink()
        return True
    return False


def is_installed(folder: Path | None = None) -> bool:
    return ((Path(folder) if folder else startup_folder()) / SCRIPT_NAME).is_file()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.startup")
    parser.add_argument("action", choices=["install", "uninstall", "status"])
    parser.add_argument("--mode", default="--hud", choices=sorted(ALLOWED_ARGS),
                        help="what to launch at login (default --hud)")
    opts = parser.parse_args(argv)
    try:
        if opts.action == "install":
            print(f"Auto-start installed: {install(args=opts.mode)}")
        elif opts.action == "uninstall":
            print("Auto-start removed." if uninstall() else "Auto-start was not installed.")
        else:
            print("Auto-start is ON." if is_installed() else "Auto-start is OFF.")
    except StartupError as exc:
        print(f"[Error] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())