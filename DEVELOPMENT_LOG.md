# Development Log

Status words: VERIFIED = checked on the author's PC. PENDING = code written, not yet verified on the PC.

## 2026-12-18 - Phase 1: Foundation (VERIFIED)
- Folder structure, config loader (.env), logging with secret redaction, smoke tests.
- Dependencies: python-dotenv, pytest. Python 3.13.14, Git 2.56.1.
- Decision: free cloud AI first (no dedicated GPU). Approved folders default to data only.

## 2026-12-18 - Phase 2: AI brain (VERIFIED)
- core/ai_engine.py (one OpenAI-compatible client, standard library only), conversation.py, assistant.py, chat.py.
- Provider: gemini, model gemini-3.5-flash-lite (gemini-2.5-flash-lite gave 404: retired for new users).
- Result: 9 tests pass, live chat and /clear memory test passed.

## 2026-12-18 - Phase 3: Memory and security core (VERIFIED)
- SQLite store (explicit /remember memories + audit log), ToolRegistry with risk levels,
  deny-by-default confirmation, emergency stop. Audit log stores argument names only.
- Result: 15 tests pass, memory survives restart, AI uses remembered facts.

## 2026-12-18 - Phase 4: Safe tools and offline commands (code delivered)
- tools/builtin.py: time, system info, find_files (approved folders only), open_app (allow-list, asks first).
- Slash commands work offline. /stop and /resume control the emergency stop.

## Phases 5-10 (reported complete by the author)
- 5: voice (push-to-talk listener, voice/listener.py). 6: first desktop UI with privacy state (interface/app.py).
- 7-10: documents, web research, personal manager, clipboard, multi-agent router,
  plugin loader (plugins/quick_tools.py), startup health check (Overall: PASS), unified main.py launcher.
- Details of these phases were not re-checked in this log; see git history.

## Phases 11-12: Workspace tabs and Arc Reactor HUD
- interface/workspace_tabs.py and interface/jarvis_hud.py: main-thread DB reads, sounddevice mic (ur-PK),
  Roman Urdu prompt, voice on/off toggle.
- Fix: jarvis_hud.py imported a class AIEngine that does not exist; the AI call uses create_provider(settings).

## Phase 13: Neural voice (VERIFIED, commit a6a6a83)
- voice/neural_tts.py: edge-tts Urdu/English neural voices, offline fallback, split_reply, speech prompt suffix.
- Result: 47 tests passed at that point.

## Phase 14: Tool router (pushed, commit 3bc3b4a)
- core/tool_router.py and tests/test_phase14.py: tool-call extraction from AI replies, quick intent
  matching (Urdu / Roman Urdu / English), risk-gated execution.
- Fix: RiskLevel import fallback and ToolRegistry.run() signature handling; test argument renamed name -> target.

## 2026-12-19 - Phase 15A: Website builder and auto-start (PENDING)
- tools/site_builder.py: writes static sites into data/sites only, HTML-escaped, file names and types checked.
- tools/startup.py: Startup-folder .vbs auto-launch (install / uninstall / status), no admin rights.
- tests/test_phase15.py: 11 tests.

## 2026-12-19 - Phase 15B-D (PENDING)
- core/power_mode.py: optional auto-approve for LOW and MEDIUM only. HIGH and unknown tools always ask.
  Emergency stop switches it off.
- interface/uploads.py: file picker support, copies into workspace uploads folder, type and size limits.
- voice/handsfree.py: hands-free listener with no fixed time limit, pause while JARVIS speaks.
  (Mistake fixed: first written into voice/listener.py by accident, which overwrote the Phase 5 Listener;
  restored with git restore and moved to its own file.)
- interface/web_hud.py: local browser chat, localhost only, secret token, Host-header check.
- tools/repo_audit.py: finds empty files, placeholder stubs, syntax errors and leaked keys.
- Not yet wired: HUD buttons (upload, Power Mode, hands-free mic) and main.py --web.

## Known limits
- The hands-free recorder is untested on real microphone hardware.
- Temperature sensors report "unavailable" instead of guessing.
- Free Gemini tier limits change; prompts may be used by Google to improve its products.

## 2026-12-19 - Phase 15B-D verified
- 78 tests passed. voice/handsfree.py fixed after an accidental overwrite of voice/listener.py.
- Note: DEVELOPMENT_LOG.md was deleted by mistake once and restored from git history.

## 2026-12-20 - Phases 15E-16 (VERIFIED: 114 tests pass)
- 15E: HUD upload, Power Mode, hands-free mic, tool calls, --web.
- 15F/15G: tool loop for the web chat, tolerant TOOL_CALL parsing.
- 16: new web app (interface/web_app.py and web_ui.html): agent loop, ddgs web and news search, live sandboxed site preview, uploads, Power Mode, browser voice. Auto-start can launch --web.
- Tagged v1.1.
