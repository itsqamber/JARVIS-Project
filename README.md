# JARVIS

Modular personal AI assistant for Windows (Python). Work in progress.

## Setup
1. `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1`
2. `python -m pip install -r requirements-dev.txt`
3. Copy `.env.example` to `.env` (never commit `.env`)
4. `python main.py` and `python -m pytest -q`

See JARVIS_STATUS.md for progress.
## Quickstart (Phase 15)
- python main.py --check : health check
- python main.py --hud : desktop HUD (Listen, Voice, Attach, Power Mode, STOP)
- python main.py --web : browser chat on localhost (token link printed)
- python -m tools.startup install|uninstall|status : start JARVIS at login
- python -m tools.repo_audit : find empty files and leaked keys
- python -m pytest -q : run all tests

Safety: Power Mode auto-approves LOW and MEDIUM tools only. HIGH risk always asks. STOP switches Power Mode and the mic off.
