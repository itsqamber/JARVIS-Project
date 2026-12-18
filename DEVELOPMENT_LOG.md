# Development Log

## 2026-12-18 - Phase 1 started
- Created folder structure, config loader, logging with secret redaction, smoke tests.
- Dependencies: python-dotenv (runtime), pytest (dev). Both pure Python.
- Decision: cloud free-tier AI providers first (no dedicated GPU for local models).
- Decision: approved folders default to the data folder only.
- Result: 4 tests pass; Phase 1 verified

## 2026-12-18 - Phase 2: AI brain
- Added ai_engine.py, conversation.py, assistant.py, chat.py (standard library only).
- Provider: gemini, model gemini-3.5-flash-lite (gemini-2.5-flash-lite gave 404, retired for new users).
- Result: 9 tests pass, live chat and /clear memory test passed.

## 2026-12-18 - Phase 3: Memory and security core
- SQLite store (explicit memories + audit log), tool registry with risk levels, deny-by-default confirmation,     emergency stop.
- Audit log stores argument names only, never values. Chat history is not saved automatically.
- Result: 15 tests pass, /remember persists across restarts.

## 2026-12-18 - Phase 4: Safe tools and offline commands
- Added tools/builtin.py (current_time, system_info, find_files in approved dirs, allow-listed open_app with Risk.MEDIUM confirmation).
- Fixed open_app parameter name clash with ToolRegistry.run(name=...) by renaming to app_name.
- Result: 20 tests pass (0.81s).

## 2026-12-18 - Phase 5: Voice (TTS and Push-to-Talk STT)
- Phase 5A: Added offline TTS (`voice/speaker.py`) using `pyttsx3` (Windows built-in voices).
- Phase 5B: Added push-to-talk STT (`voice/listener.py`) using `sounddevice`, `numpy`, and `SpeechRecognition`.
- Result: 25 tests pass; live speaker output and mic transcription verified.

## 2026-12-18 - Phase 6: Desktop UI, Activity Panel, Privacy Dashboard
- Built PySide6 desktop UI (`interface/app.py`) with real Gemini AI chat, SQLite memory refresh, PTT mic, TTS toggle, activity feed, privacy toggles, and emergency stop.
- Result: 27 tests pass; live UI chat and voice checks verified.

## 2026-12-18 - Phase 7: Research & Documents
- Added sandboxed document tools (`tools/documents.py`: search, read, write for TXT/MD/CSV/JSON/PDF/DOCX inside approved folders).
- Added web research helpers (`tools/research.py`: DuckDuckGo search and URL text extraction with scheme/timeout checks).
- Result: (fill in after running `python -m pytest -q`)

## 2026-12-18 - Phase 8: Personal Manager & Smart Clipboard
- Added SQLite-backed task/reminder manager (`tools/manager.py`).
- Added safe smart clipboard helper (`tools/clipboard.py`) with translate, summarize, and improve prompt builders.
- Result: (fill in after running `python -m pytest -q`)

## 2026-12-18 - Phase 9: Multi-Agent Router, Context Awareness & Plugins
- Added `core/agents.py` (keyword router + coding, research, writing, automation, general agents + context prompt builder).
- Added `core/plugins.py` (safe plugin loader for `plugins/*.py` registering tools into `ToolRegistry`).
- Result: (fill in after running `python -m pytest -q`)

## 2026-12-18 - Phase 10: Final Integration, Health Check & Unified Launcher
- Added `core/health.py` (startup diagnostics for Python, env/provider, SQLite, approved dirs, tools, plugins).
- Updated `main.py` with clean flags: `--check`, `--plugins`, `--cli`, `--ui`.
- Result: (fill in after running `python -m pytest -q`)
## 2026-12-18 - Phase 11: Desktop UI v2 Workspace
- Added `interface/workspace_tabs.py` with `WorkspaceController` (Documents search/read, SQLite Tasks/Due Soon, Smart Clipboard prompt prep, Agent switcher) and optional PySide6 `WorkspaceTabsWidget`.
- Result: (fill in after running `python -m pytest -q`)