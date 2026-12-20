"""Time a few AI models, one request each.

Usage:  python speedtest.py model-one model-two model-three
"""
import sys
import time

from core.ai_engine import AIError, OpenAICompatibleProvider, create_provider
from core.configuration import load_settings

settings = load_settings()
try:
    base = create_provider(settings)
except AIError as exc:
    sys.exit(f"Setup problem: {exc}")

models = sys.argv[1:] or [settings.ai_model]
print(f"Provider: {settings.ai_provider}")
for name in models:
    provider = OpenAICompatibleProvider(base._base, name, settings.ai_api_key, timeout=40.0)
    start = time.time()
    try:
        provider.chat([{"role": "user", "content": "Say hi in one short sentence."}])
        print(f"{name}: {time.time() - start:.1f}s OK")
    except AIError as exc:
        print(f"{name}: {time.time() - start:.1f}s FAILED - {exc}")