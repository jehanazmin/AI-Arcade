import base64
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

import httpx
from arcade import setting

host = (setting("LANGFUSE_HOST", "") or setting("LANGFUSE_BASE_URL", "")).rstrip("/")
public = setting("LANGFUSE_PUBLIC_KEY", "")
secret = setting("LANGFUSE_SECRET_KEY", "")
print("LANGFUSE_HOST or LANGFUSE_BASE_URL:", host or "(not set)")
print("LANGFUSE_PUBLIC_KEY:", (public[:10] + "...") if public else "(not set)")
print("LANGFUSE_SECRET_KEY:", "set" if secret else "(not set)")
if not (host and public and secret):
    sys.exit("All three Langfuse settings must be in .env. Until then, traces go to the traces\\ folder.")

auth = {"Authorization": "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()}
try:
    health = httpx.get(f"{host}/api/public/health", timeout=5)
    print("Health:", health.status_code, health.text[:200])
except httpx.HTTPError as exc:
    sys.exit(f"Cannot reach Langfuse at {host}: {type(exc).__name__}. Is it running?")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
import tracing

item = {"trace_id": "req_check_" + uuid.uuid4().hex[:8], "session": "check-session", "player": "AR-CHECK",
        "service": "check", "game": "check", "step": "langfuse_check", "model": "check-model",
        "prompt": "hello from the arcade", "reply": "hello back", "input_tokens": 5, "output_tokens": 2,
        "started": time.time() - 1, "ended": time.time(), "outcome": "ok"}
reply = httpx.post(f"{host}/api/public/otel/v1/traces", json=tracing.otel_payload([item]), timeout=10,
                   headers={**auth, "Content-Type": "application/json"})
print("OpenTelemetry endpoint:", reply.status_code, reply.text[:600])
if reply.status_code < 300:
    print("\nAccepted. Look for the trace named 'check:langfuse_check' (session 'check-session') in Langfuse "
          "within a minute.")
