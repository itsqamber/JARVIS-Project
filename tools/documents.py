"""Safe document intelligence: sandboxed search, read, write, and summarization prep."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from security.audit import AuditLog
from security.permissions import EmergencyStop, Risk
from tools.registry import ToolError, ToolRegistry

SUPPORTED_READ_EXTS = {".txt", ".md", ".csv", ".json", ".log", ".pdf", ".docx"}
SUPPORTED_WRITE_EXTS = {".txt", ".md", ".docx"}
MAX_READ_CHARS = 12_000


@dataclass(frozen=True)
class DocumentSandbox:
    approved_dirs: tuple[Path, ...]

    def __post_init__(self) -> None:
        resolved = tuple(Path(p).resolve() for p in self.approved_dirs)
        object.__setattr__(self, "approved_dirs", resolved)

    def resolve_safe_path(self, relative_or_path: str) -> Path:
        raw = (relative_or_path or "").strip()
        if not raw:
            raise ToolError("Document path cannot be empty.")

        candidate = Path(raw).expanduser()
        matches: list[Path] = []

        if candidate.is_absolute():
            resolved = candidate.resolve()
            if self._is_allowed(resolved):
                matches.append(resolved)
        else:
            for base in self.approved_dirs:
                resolved = (base / candidate).resolve()
                if self._is_allowed(resolved):
                    matches.append(resolved)

        if not matches:
            raise ToolError("Access denied: path must stay inside approved folders.")
        return matches[0]

    def _is_allowed(self, target: Path) -> bool:
        for base in self.approved_dirs:
            try:
                target.relative_to(base)
                return True
            except ValueError:
                continue
        return False


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except Exception as exc:
        raise ToolError("PDF support requires 'pypdf' to be installed.") from exc

    reader = PdfReader(str(path))
    pages: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"[Page {idx}]\n{txt}")
    return "\n\n".join(pages)


def _read_docx(path: Path) -> str:
    try:
        from docx import Document  # type: ignore[import-not-found]
    except Exception as exc:
        raise ToolError("DOCX support requires 'python-docx' to be installed.") from exc

    doc = Document(str(path))
    lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(lines)


def _write_docx(path: Path, content: str) -> None:
    try:
        from docx import Document  # type: ignore[import-not-found]
    except Exception as exc:
        raise ToolError("DOCX writing requires 'python-docx' to be installed.") from exc

    doc = Document()
    for line in content.splitlines():
        doc.add_paragraph(line)
    doc.save(str(path))


def read_document(sandbox: DocumentSandbox, file_path: str, max_chars: int = MAX_READ_CHARS) -> str:
    target = sandbox.resolve_safe_path(file_path)
    if not target.exists() or not target.is_file():
        raise ToolError("Document not found.")

    ext = target.suffix.lower()
    if ext not in SUPPORTED_READ_EXTS:
        raise ToolError(f"Unsupported file type '{ext}'.")

    if ext == ".pdf":
        content = _read_pdf(target)
    elif ext == ".docx":
        content = _read_docx(target)
    else:
        content = target.read_text(encoding="utf-8", errors="replace")
        if ext == ".json":
            try:
                parsed = json.loads(content)
                content = json.dumps(parsed, indent=2, ensure_ascii=False)
            except Exception:
                pass

    if len(content) > max_chars:
        content = content[:max_chars] + f"\n... [truncated at {max_chars} chars]"
    return f"File: {target.name}\n{content}"


def write_document(sandbox: DocumentSandbox, file_path: str, content: str) -> str:
    target = sandbox.resolve_safe_path(file_path)
    ext = target.suffix.lower()
    if ext not in SUPPORTED_WRITE_EXTS:
        raise ToolError(f"Cannot write '{ext}'. Allowed: {sorted(SUPPORTED_WRITE_EXTS)}")

    target.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".docx":
        _write_docx(target, content)
    else:
        target.write_text(content, encoding="utf-8")
    return f"Saved document: {target.name} ({len(content)} chars)"


def search_documents(sandbox: DocumentSandbox, query: str, limit: int = 10) -> str:
    needle = (query or "").strip().lower()
    if not needle:
        raise ToolError("Search query cannot be empty.")

    hits: list[str] = []
    seen: set[Path] = set()

    for base in sandbox.approved_dirs:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path in seen or not path.is_file():
                continue
            if path.suffix.lower() not in SUPPORTED_READ_EXTS:
                continue
            seen.add(path)

            name_match = needle in path.name.lower()
            snippet = ""
            if path.suffix.lower() in {".txt", ".md", ".csv", ".json", ".log"}:
                text = path.read_text(encoding="utf-8", errors="replace")
                idx = text.lower().find(needle)
                if idx != -1:
                    start = max(0, idx - 60)
                    end = min(len(text), idx + 100)
                    snippet = text[start:end].replace("\n", " ").strip()
            if name_match or snippet:
                rel = path.relative_to(base)
                hits.append(f"- {rel}" + (f": {snippet}" if snippet else ""))
                if len(hits) >= limit:
                    return "\n".join(hits)

    return "\n".join(hits) if hits else "No matching documents found."


def register_document_tools(
    registry: ToolRegistry,
    approved_dirs: Iterable[Path],
    audit: AuditLog,
    stop: EmergencyStop,
) -> None:
    sandbox = DocumentSandbox(tuple(approved_dirs))

    def _doc_read(file_path: str) -> str:
        return read_document(sandbox, file_path)

    def _doc_write(file_path: str, content: str) -> str:
        return write_document(sandbox, file_path, content)

    def _doc_search(query: str) -> str:
        return search_documents(sandbox, query)

    # Keep audit trail clean if callers inspect via registry
    _ = (audit, stop)
    registry.register("doc_search", "Search documents in approved folders.", Risk.LOW, _doc_search)
    registry.register("doc_read", "Read TXT/MD/CSV/JSON/PDF/DOCX in approved folders.", Risk.LOW, _doc_read)
    registry.register("doc_write", "Create or update TXT/MD/DOCX in approved folders.", Risk.MEDIUM, _doc_write)