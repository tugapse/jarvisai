"""Container health: the server answers /api/health on the port its config.json sets."""
import json
import os
import sys
import urllib.request

root = os.environ.get("AI_ASSISTANT_DIRECTORY") or os.path.join(os.path.expanduser("~"), "Ai")
try:
    with open(os.path.join(root, "config.json"), encoding="utf-8") as f:
        port = json.load(f).get("SERVER_PORT", 9999)
except (OSError, ValueError):
    port = 9999
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
