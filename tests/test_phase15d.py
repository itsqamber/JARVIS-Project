"""Phase 15D tests: repo audit."""
from tools.repo_audit import audit


def test_audit_finds_problems_and_skips_exempt_files(tmp_path):
    (tmp_path / "__init__.py").write_text("")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "skipped.py").write_text("")
    (tmp_path / "empty.py").write_text("")
    (tmp_path / "stub.py").write_text('"""todo"""\npass\n')
    (tmp_path / "broken.py").write_text("def x(:\n")
    (tmp_path / "notes.md").write_text("key: " + "AIza" + "A" * 35 + "\n")
    (tmp_path / ".env").write_text("JARVIS_AI_API_KEY=" + "AIza" + "B" * 35 + "\n")
    found = {(f.kind, f.path) for f in audit(tmp_path)}
    assert found == {("empty", "empty.py"), ("placeholder", "stub.py"),
                     ("syntax-error", "broken.py"), ("secret", "notes.md")}
    assert all("AAAA" not in f.detail for f in audit(tmp_path))


def test_audit_clean_project(tmp_path):
    (tmp_path / "app.py").write_text("print('hi')\n")
    assert audit(tmp_path) == []