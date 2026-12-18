"""File uploads: copies chosen files into the workspace 'uploads' folder only."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

TEXT_EXT = {".txt", ".md", ".csv", ".json", ".py", ".js", ".html", ".css"}
ALLOWED_EXT = TEXT_EXT | {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_BYTES = 10 * 1024 * 1024


class UploadError(Exception):
    """An upload was refused. The message is safe to show the user."""


def _safe_name(filename: str) -> str:
    path = Path(filename)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem)[:60] or "file"
    return stem + path.suffix.lower()


class UploadManager:
    def __init__(self, workspace_dir: str | Path) -> None:
        self.folder = (Path(workspace_dir) / "uploads").resolve()
        self.folder.mkdir(parents=True, exist_ok=True)

    def add(self, source: str | Path) -> Path:
        src = Path(source)
        if not src.is_file():
            raise UploadError("File not found.")
        if src.suffix.lower() not in ALLOWED_EXT:
            raise UploadError(f"File type '{src.suffix}' is not allowed.")
        size = src.stat().st_size
        if size == 0:
            raise UploadError("The file is empty.")
        if size > MAX_BYTES:
            raise UploadError(f"The file is too big (limit {MAX_BYTES // (1024 * 1024)} MB).")
        name = _safe_name(src.name)
        dest = self.folder / name
        counter = 1
        while dest.exists():
            dest = self.folder / f"{Path(name).stem}_{counter}{Path(name).suffix}"
            counter += 1
        shutil.copy2(src, dest)
        return dest

    def list(self) -> list[str]:
        return sorted(p.name for p in self.folder.iterdir() if p.is_file())

    def read_text(self, name: str, max_chars: int = 20000) -> str:
        path = (self.folder / Path(name).name).resolve()  # folders in the name are dropped
        if path.parent != self.folder or not path.is_file():
            raise UploadError("No such upload.")
        if path.suffix.lower() not in TEXT_EXT:
            raise UploadError("Only text and code files can be read as text.")
        return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def pick_files(parent=None) -> list[str]:
    """Open the Windows file picker (tkinter). Pass your tkinter window as parent if you have one."""
    import tkinter as tk
    from tkinter import filedialog

    root = None
    if parent is None:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
    try:
        patterns = " ".join("*" + ext for ext in sorted(ALLOWED_EXT))
        paths = filedialog.askopenfilenames(
            parent=parent or root, title="Choose files for JARVIS",
            filetypes=[("Supported files", patterns), ("All files", "*.*")],
        )
    finally:
        if root is not None:
            root.destroy()
    return list(paths)