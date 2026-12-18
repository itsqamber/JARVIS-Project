"""Website builder: writes small static sites into one sandbox folder only.

Every page text is HTML-escaped. File names are checked so nothing can be
written outside the sandbox. Only safe web file types are allowed.
"""
from __future__ import annotations

import html
import re
import webbrowser
from pathlib import Path

ALLOWED_EXT = {".html", ".css", ".js", ".svg", ".json", ".txt", ".md"}
MAX_FILE_BYTES = 200_000
MAX_FILES = 20
MAX_SECTIONS = 12

THEMES = {
    "dark": {"bg": "#0b1220", "fg": "#e6f1ff", "accent": "#00d4ff", "card": "#121c33"},
    "light": {"bg": "#f7f9fc", "fg": "#14213d", "accent": "#0077b6", "card": "#ffffff"},
}

_CSS = """:root{--bg:@bg;--fg:@fg;--accent:@accent;--card:@card}
*{box-sizing:border-box}
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--fg);line-height:1.6}
header{padding:80px 20px;text-align:center;border-bottom:2px solid var(--accent)}
h1{margin:0 0 12px;font-size:2.4rem;color:var(--accent)}
.tagline{font-size:1.2rem;opacity:.85}
main{max-width:900px;margin:0 auto;padding:30px 20px;display:grid;gap:20px}
section{background:var(--card);padding:22px;border-radius:12px}
section h2{margin-top:0;color:var(--accent)}
footer{text-align:center;padding:24px;opacity:.7}
"""

_JS = """document.getElementById('year').textContent = new Date().getFullYear();
"""

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@title</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header><h1>@title</h1><p class="tagline">@tagline</p></header>
<main>
@sections
</main>
<footer>&copy; <span id="year"></span> @title</footer>
<script src="script.js"></script>
</body>
</html>
"""


class SiteError(Exception):
    """A site request was refused. The message is safe to show the user."""


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40]
    if not slug:
        raise SiteError("Give the site a name using letters or numbers.")
    return slug


class SiteBuilder:
    def __init__(self, base_dir: str | Path) -> None:
        self.base = Path(base_dir).resolve()
        self.base.mkdir(parents=True, exist_ok=True)

    def site_dir(self, name: str) -> Path:
        folder = (self.base / slugify(name)).resolve()
        if self.base not in folder.parents:
            raise SiteError("Site folder must stay inside the sites sandbox.")
        return folder

    @staticmethod
    def _check_relative(root: Path, rel: str) -> Path:
        text = str(rel).replace("\\", "/").strip()
        path = Path(text)
        if not text or path.is_absolute() or ".." in path.parts:
            raise SiteError(f"File name '{rel}' is not allowed.")
        if path.suffix.lower() not in ALLOWED_EXT:
            raise SiteError(f"File type of '{rel}' is not allowed. Allowed: {', '.join(sorted(ALLOWED_EXT))}.")
        target = (root / path).resolve()
        if root not in target.parents:
            raise SiteError(f"File name '{rel}' is not allowed.")
        return target

    def write_files(self, name: str, files: dict[str, str]) -> Path:
        """Write several files (for example AI-written HTML/CSS/JS). Validates everything first."""
        root = self.site_dir(name)
        if not files or len(files) > MAX_FILES:
            raise SiteError(f"Provide between 1 and {MAX_FILES} files.")
        if "index.html" not in files:
            raise SiteError("A site needs an index.html file.")
        checked: list[tuple[Path, str]] = []
        for rel, content in files.items():
            target = self._check_relative(root, rel)
            text = str(content)
            if len(text.encode("utf-8")) > MAX_FILE_BYTES:
                raise SiteError(f"'{rel}' is too big (limit {MAX_FILE_BYTES // 1000} KB).")
            checked.append((target, text))
        for target, text in checked:  # nothing is written unless every file passed
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return root

    def build_landing(self, name: str, title: str, tagline: str,
                      sections: list[dict[str, str]], theme: str = "dark") -> Path:
        """Build a ready landing page from plain text. Everything is HTML-escaped."""
        colors = THEMES.get(theme)
        if colors is None:
            raise SiteError(f"Unknown theme '{theme}'. Choose: {', '.join(THEMES)}.")
        blocks = []
        for item in list(sections)[:MAX_SECTIONS]:
            heading = html.escape(str(item.get("heading", "")))
            text = html.escape(str(item.get("text", "")))
            blocks.append(f"<section><h2>{heading}</h2><p>{text}</p></section>")
        page = (_PAGE.replace("@title", html.escape(str(title)))
                     .replace("@tagline", html.escape(str(tagline)))
                     .replace("@sections", "\n".join(blocks)))
        css = _CSS
        for key, value in colors.items():
            css = css.replace("@" + key, value)
        return self.write_files(name, {"index.html": page, "style.css": css, "script.js": _JS})

    def list_sites(self) -> list[str]:
        return sorted(p.name for p in self.base.iterdir() if (p / "index.html").is_file())

    def preview(self, name: str) -> str:
        index = self.site_dir(name) / "index.html"
        if not index.is_file():
            raise SiteError("That site does not exist yet.")
        webbrowser.open(index.as_uri())
        return f"Opened {index}"