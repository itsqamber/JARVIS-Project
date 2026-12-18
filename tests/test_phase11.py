"""Phase 11 tests: headless Desktop UI v2 workspace controller."""
from datetime import date, timedelta

from interface.workspace_tabs import WorkspaceController
from memory.store import MemoryStore
from tools.documents import write_document
from tools.manager import PersonalManager


def test_workspace_controller_docs_tasks_agents_and_clipboard(tmp_path):
    approved = tmp_path / "data"
    approved.mkdir()
    write_document(controller_sandbox := WorkspaceController((approved,), PersonalManager(store := MemoryStore(":memory:"))).sandbox, "spec.md", "JARVIS UI v2 spec")

    mgr = PersonalManager(store)
    ctrl = WorkspaceController((approved,), mgr)

    assert "spec.md" in ctrl.search_docs("UI v2")
    assert "JARVIS UI v2 spec" in ctrl.read_doc("spec.md")

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    added = ctrl.add_task("Review UI v2", due_date=tomorrow, priority="high")
    assert "Task #" in added
    assert "Review UI v2" in ctrl.due_soon_text(days=3)

    agent = ctrl.auto_route("Fix pytest bug in python")
    assert agent.name == "coding"
    agent = ctrl.set_agent("writing")
    assert agent.name == "writing"

    prompt = ctrl.prepare_clipboard_action("summarize", text_override="Long note about project status.")
    assert "bullet points" in prompt
    store.close()