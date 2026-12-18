# Development Log

## 2026-12-18 - Phase 1 started
- Created folder structure, config loader, logging with secret redaction, smoke tests.
- Dependencies: python-dotenv (runtime), pytest (dev). Both pure Python.
- Decision: cloud free-tier AI providers first (no dedicated GPU for local models).
- Decision: approved folders default to the data folder only.
- Result: (fill in after running the checks)

## 2026-12-18 - Phase 2: AI brain
- Added ai_engine.py, conversation.py, assistant.py, chat.py (standard library only).
- Provider: gemini, model gemini-3.5-flash-lite (gemini-2.5-flash-lite gave 404, retired for new users).
- Result: 9 tests pass, live chat and /clear memory test passed.