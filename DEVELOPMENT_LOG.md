
## 2026-12-19 - Phase 15 (code delivered, verify on PC)
- 15A: tools/site_builder.py (sandboxed sites in data/sites), tools/startup.py (Startup folder auto-launch).
- 15B: core/power_mode.py (auto-approve LOW and MEDIUM only), interface/uploads.py, voice/handsfree.py (hands-free listener; kept separate from the Phase 5 Listener in voice/listener.py).
- 15C: interface/web_hud.py (localhost-only browser chat with token).
- 15D: tools/repo_audit.py.
- Mistake fixed: handsfree code was first written into voice/listener.py by accident; restored with git restore.
- Not yet wired: HUD buttons (upload, Power Mode, hands-free mic) and main.py --web.
