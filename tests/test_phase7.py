"""Phase 7 tests: sandboxed document intelligence and research helpers."""
import sys
import types

import pytest

from memory.store import MemoryStore
from security.audit import AuditLog
from security.permissions import EmergencyStop
from tools.documents import (
    DocumentSandbox,
    read_document,
    register_document_tools,
    search_documents,
    write_document,
)
from tools.registry import ToolError, ToolRegistry
from tools.research import SearchResult, fetch_page_summary, format_research_brief, web_search


def test_document_write_search_read_and_sandbox(tmp_path):
    approved = tmp_path / "approved"
    outside = tmp_path / "outside"
    approved.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("top secret", encoding="utf-8")

    sandbox = DocumentSandbox((approved,))
    write_document(sandbox, "notes/project.md", "JARVIS Phase 7 architecture notes.")
    hits = search_documents(sandbox, "architecture")
    assert "project.md" in hits

    content = read_document(sandbox, "notes/project.md")
    assert "JARVIS Phase 7" in content

    with pytest.raises(ToolError):
        read_document(sandbox, str(outside / "secret.txt"))

    with pytest.raises(ToolError):
        write_document(sandbox, "../escape.txt", "bad")


def test_document_tools_permissions_in_registry(tmp_path):
    store = MemoryStore(":memory:")
    audit = AuditLog(store)
    stop = EmergencyStop()
    reg = ToolRegistry(audit, stop)  # deny by default for MEDIUM
    register_document_tools(reg, (tmp_path,), audit, stop)

    with pytest.raises(ToolError):
        reg.run("doc_write", file_path="a.txt", content="hello")

    reg_ok = ToolRegistry(audit, stop, confirm=lambda name, args: True)
    register_document_tools(reg_ok, (tmp_path,), audit, stop)
    out = reg_ok.run("doc_write", file_path="a.txt", content="hello jarvis")
    assert "Saved document" in out
    assert "hello jarvis" in reg_ok.run("doc_read", file_path="a.txt")
    store.close()


def test_research_search_and_brief(monkeypatch):
    class FakeDDGS:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def text(self, query, max_results=5):
            return [{"title": "Python Docs", "href": "https://docs.python.org", "body": "Official docs."}]

    monkeypatch.setitem(sys.modules, "duckduckgo_search", types.SimpleNamespace(DDGS=FakeDDGS))
    res = web_search("python 3.13")
    assert len(res) == 1
    brief = format_research_brief("python 3.13", res)
    assert "Python Docs" in brief


def test_fetch_page_summary_rejects_bad_scheme():
    with pytest.raises(ToolError):
        fetch_page_summary("file:///etc/passwd")

    brief = format_research_brief("empty", [SearchResult("T", "https://example.com", "S")])
    assert "example.com" in brief