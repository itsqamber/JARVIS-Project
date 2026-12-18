"""Desktop UI v2 workspace helpers and optional PySide6 tabs for Phases 7-9."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from core.agents import AGENTS, AgentProfile, AgentRouter
from tools.clipboard import build_clipboard_prompt, read_clipboard
from tools.documents import DocumentSandbox, read_document, search_documents
from tools.manager import PersonalManager
from tools.registry import ToolError


class WorkspaceController:
    """Headless controller wiring agents, sandboxed docs, tasks, and smart clipboard."""

    def __init__(
        self,
        approved_dirs: Sequence[Path],
        manager: PersonalManager,
        router: AgentRouter | None = None,
    ) -> None:
        self.sandbox = DocumentSandbox(tuple(Path(p) for p in approved_dirs))
        self.manager = manager
        self.router = router or AgentRouter()
        self.active_agent: AgentProfile = AGENTS["general"]

    def set_agent(self, name: str) -> AgentProfile:
        self.active_agent = self.router.route("", preferred_agent=name)
        return self.active_agent

    def auto_route(self, text: str) -> AgentProfile:
        self.active_agent = self.router.route(text)
        return self.active_agent

    def search_docs(self, query: str) -> str:
        return search_documents(self.sandbox, query)

    def read_doc(self, file_path: str) -> str:
        return read_document(self.sandbox, file_path)

    def add_task(self, title: str, due_date: str = "", priority: str = "normal") -> str:
        task_id = self.manager.add_task(title, due_date=due_date, priority=priority)
        return f"Task #{task_id} added."

    def list_tasks(self, include_done: bool = False) -> list[dict]:
        return self.manager.list_tasks(include_done=include_done)

    def complete_task(self, task_id: int) -> str:
        return "Task completed." if self.manager.complete_task(task_id) else "Task not found."

    def due_soon_text(self, days: int = 3) -> str:
        items = self.manager.due_soon(days=days)
        if not items:
            return f"No tasks due within {days} day(s)."
        return "\n".join(
            f"#{i['id']} [{i['priority']}] {i['title']} (due {i['due_date']})"
            for i in items
        )

    def prepare_clipboard_action(
        self,
        action: str,
        text_override: str | None = None,
        target_language: str = "Urdu",
    ) -> str:
        source_text = text_override if text_override is not None else read_clipboard()
        return build_clipboard_prompt(action, source_text, target_language=target_language)


def build_workspace_tabs(controller: WorkspaceController):
    """Build a PySide6 QTabWidget for Documents, Tasks, Clipboard, and Agents."""
    try:
        from PySide6.QtWidgets import (
            QComboBox,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QTabWidget,
            QTextEdit,
            QVBoxLayout,
            QWidget,
        )
    except Exception as exc:
        raise ToolError("PySide6 is required to build WorkspaceTabsWidget.") from exc

    tabs = QTabWidget()

    # --- Documents Tab ---
    doc_tab = QWidget()
    doc_layout = QVBoxLayout(doc_tab)
    doc_query = QLineEdit()
    doc_query.setPlaceholderText("Search documents in approved folders...")
    doc_search_btn = QPushButton("Search")
    doc_path = QLineEdit()
    doc_path.setPlaceholderText("Relative path to read (e.g. notes.md)")
    doc_read_btn = QPushButton("Read")
    doc_output = QTextEdit()
    doc_output.setReadOnly(True)

    def _on_doc_search() -> None:
        try:
            doc_output.setPlainText(controller.search_docs(doc_query.text()))
        except Exception as exc:
            doc_output.setPlainText(f"Error: {exc}")

    def _on_doc_read() -> None:
        try:
            doc_output.setPlainText(controller.read_doc(doc_path.text()))
        except Exception as exc:
            doc_output.setPlainText(f"Error: {exc}")

    doc_search_btn.clicked.connect(_on_doc_search)
    doc_read_btn.clicked.connect(_on_doc_read)
    doc_layout.addWidget(doc_query)
    doc_layout.addWidget(doc_search_btn)
    doc_layout.addWidget(doc_path)
    doc_layout.addWidget(doc_read_btn)
    doc_layout.addWidget(doc_output)
    tabs.addTab(doc_tab, "Documents")

    # --- Tasks Tab ---
    task_tab = QWidget()
    task_layout = QVBoxLayout(task_tab)
    task_title = QLineEdit()
    task_title.setPlaceholderText("New task title...")
    task_due = QLineEdit()
    task_due.setPlaceholderText("Due date YYYY-MM-DD (optional)")
    task_add_btn = QPushButton("Add Task")
    task_due_btn = QPushButton("Due Soon (3d)")
    task_output = QTextEdit()
    task_output.setReadOnly(True)

    def _refresh_tasks() -> None:
        rows = controller.list_tasks()
        if not rows:
            task_output.setPlainText("No open tasks.")
            return
        task_output.setPlainText(
            "\n".join(f"#{r['id']} [{r['priority']}] {r['title']} ({r['due_date'] or 'no due'})" for r in rows)
        )

    def _on_add_task() -> None:
        try:
            msg = controller.add_task(task_title.text(), due_date=task_due.text())
            task_title.clear()
            task_due.clear()
            _refresh_tasks()
            task_output.append(f"\n{msg}")
        except Exception as exc:
            task_output.setPlainText(f"Error: {exc}")

    task_add_btn.clicked.connect(_on_add_task)
    task_due_btn.clicked.connect(lambda: task_output.setPlainText(controller.due_soon_text(3)))
    task_layout.addWidget(task_title)
    task_layout.addWidget(task_due)
    row_btns = QHBoxLayout()
    row_btns.addWidget(task_add_btn)
    row_btns.addWidget(task_due_btn)
    task_layout.addLayout(row_btns)
    task_layout.addWidget(task_output)
    _refresh_tasks()
    tabs.addTab(task_tab, "Tasks")

    # --- Agent & Clipboard Tab ---
    agent_tab = QWidget()
    agent_layout = QVBoxLayout(agent_tab)
    agent_combo = QComboBox()
    agent_combo.addItems(list(AGENTS.keys()))
    agent_status = QLabel(f"Active agent: {controller.active_agent.name}")
    clip_input = QTextEdit()
    clip_input.setPlaceholderText("Paste text or leave blank to use clipboard...")
    clip_output = QTextEdit()
    clip_output.setReadOnly(True)

    def _on_agent_change(name: str) -> None:
        prof = controller.set_agent(name)
        agent_status.setText(f"Active agent: {prof.name}")

    def _on_clip(action: str) -> None:
        override = clip_input.toPlainText().strip() or None
        try:
            prompt = controller.prepare_clipboard_action(action, text_override=override)
            clip_output.setPlainText(prompt)
        except Exception as exc:
            clip_output.setPlainText(f"Error: {exc}")

    agent_combo.currentTextChanged.connect(_on_agent_change)
    btn_row = QHBoxLayout()
    for label, mode in (("Summarize", "summarize"), ("Improve", "improve"), ("Translate (UR)", "translate")):
        btn = QPushButton(label)
        btn.clicked.connect(lambda _checked=False, m=mode: _on_clip(m))
        btn_row.addWidget(btn)

    agent_layout.addWidget(agent_combo)
    agent_layout.addWidget(agent_status)
    agent_layout.addWidget(clip_input)
    agent_layout.addLayout(btn_row)
    agent_layout.addWidget(clip_output)
    tabs.addTab(agent_tab, "Agents & Clipboard")

    return tabs