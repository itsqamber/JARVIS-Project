"""Repo audit: finds empty files, placeholder stubs, syntax errors and leaked keys.

  python -m tools.repo_audit          (exit code 1 if anything is found)

The .env file is skipped on purpose. Secrets are never printed, only the line number.
"""
from __future__ import annotations

import ast
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "data", "logs"}
EXEMPT_NAMES = {"__init__.py", ".gitkeep"}
SCAN_SUFFIXES = {".py", ".md", ".txt", ".json", ".toml", ".cfg", ".ini", ".yml", ".yaml",
                 ".html", ".css", ".js", ".example"}
MAX_SCAN_BYTES = 1_000_000
SECRET_PATTERNS = [
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("OpenAI-style key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("Groq key", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
]


@dataclass(frozen=True)
class Finding:
    kind: str    # empty | blank | placeholder | syntax-error | secret
    path: str
    detail: str = ""


def _is_placeholder(tree: ast.Module) -> bool:
    if not tree.body:
        return False
    for node in tree.body:
        if isinstance(node, ast.Pass):
            continue
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                and (isinstance(node.value.value, str) or node.value.value is Ellipsis)):
            continue
        return False
    return True


def audit(root: str | Path) -> list[Finding]:
    base = Path(root).resolve()
    findings: list[Finding] = []
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for filename in sorted(files):
            if filename == ".env":
                continue
            path = Path(dirpath) / filename
            rel = str(path.relative_to(base))
            size = path.stat().st_size
            exempt = filename in EXEMPT_NAMES
            if size == 0:
                if not exempt:
                    findings.append(Finding("empty", rel))
                continue
            if path.suffix.lower() not in SCAN_SUFFIXES or size > MAX_SCAN_BYTES:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if not text.strip():
                if not exempt:
                    findings.append(Finding("blank", rel))
                continue
            if path.suffix.lower() == ".py" and not exempt:
                try:
                    if _is_placeholder(ast.parse(text)):
                        findings.append(Finding("placeholder", rel, "only docstring/pass"))
                except SyntaxError as exc:
                    findings.append(Finding("syntax-error", rel, f"line {exc.lineno}"))
            for number, line in enumerate(text.splitlines(), 1):
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(line):
                        findings.append(Finding("secret", rel, f"{label} on line {number}"))
    return findings


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    findings = audit(root)
    if not findings:
        print("Repo audit: clean.")
        return 0
    for item in findings:
        print(f"[{item.kind}] {item.path} {item.detail}".rstrip())
    print(f"Repo audit: {len(findings)} issue(s) found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())