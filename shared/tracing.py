import base64
import hashlib
import json
import queue
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from arcade import PROJECT_ROOT, setting
import logs

KEEP_DAYS = 7
MAX_TEXT = 20000
SEND_EVERY_SECONDS = 2

_queue = queue.Queue(maxsize=5000)
_sender = None
_cleaned = False


def langfuse_settings():
    host = setting("LANGFUSE_HOST", "") or setting("LANGFUSE_BASE_URL", "")
    public, secret = setting("LANGFUSE_PUBLIC_KEY", ""), setting("LANGFUSE_SECRET_KEY", "")
    return (host.rstrip("/"), public, secret) if host and public and secret else None


def trace_folder():
    return Path(setting("TRACE_DIR", str(PROJECT_ROOT / "traces")))


def stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def forget_old_traces():
    global _cleaned
    if _cleaned:
        return
    _cleaned = True
    folder = trace_folder()
    if not folder.exists():
        return
    cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
    for path in folder.glob("*.jsonl"):
        if datetime.fromtimestamp(path.stat().st_mtime) < cutoff:
            path.unlink(missing_ok=True)


def trace(game, step, prompt, reply, input_tokens, output_tokens, model, started, ended, outcome="ok"):
    context = logs.current()
    item = {"trace_id": context["request_id"] or logs.new_request_id(), "session": context["game_id"],
            "player": context["player"], "service": logs.SERVICE_NAME, "game": game, "step": step, "model": model,
            "prompt": str(prompt)[:MAX_TEXT], "reply": str(reply)[:MAX_TEXT], "input_tokens": input_tokens,
            "output_tokens": output_tokens, "started": started, "ended": ended, "outcome": outcome}
    if langfuse_settings():
        start_sender()
        try:
            _queue.put_nowait(item)
        except queue.Full:
            pass
        return
    forget_old_traces()
    folder = trace_folder()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{datetime.now().strftime('%Y-%m-%d')}.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item) + "\n")


def attribute(key, value):
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    if isinstance(value, list):
        return {"key": key, "value": {"arrayValue": {"values": [{"stringValue": str(v)} for v in value]}}}
    return {"key": key, "value": {"stringValue": str(value)}}


def otel_span(item):
    trace_id = hashlib.md5(item["trace_id"].encode()).hexdigest()
    attributes = {
        "langfuse.observation.type": "generation",
        "langfuse.observation.input": item["prompt"],
        "langfuse.observation.output": item["reply"],
        "langfuse.observation.model.name": item["model"],
        "langfuse.observation.usage_details": json.dumps({"input": item["input_tokens"], "output": item["output_tokens"]}),
        "langfuse.observation.level": "DEFAULT" if item["outcome"] == "ok" else "ERROR",
        "langfuse.trace.name": f"{item['game']}:{item['step']}",
        "langfuse.trace.tags": [item["game"], item["service"]],
        "langfuse.trace.metadata.request_id": item["trace_id"],
        "gen_ai.request.model": item["model"],
        "gen_ai.usage.input_tokens": int(item["input_tokens"]),
        "gen_ai.usage.output_tokens": int(item["output_tokens"]),
    }
    if item["session"]:
        attributes["langfuse.session.id"] = item["session"]
    if item["player"]:
        attributes["langfuse.user.id"] = item["player"]
    return {
        "traceId": trace_id, "spanId": uuid.uuid4().hex[:16], "name": item["step"], "kind": 1,
        "startTimeUnixNano": str(int(item["started"] * 1e9)), "endTimeUnixNano": str(int(item["ended"] * 1e9)),
        "attributes": [attribute(key, value) for key, value in attributes.items()],
        "status": {"code": 1 if item["outcome"] == "ok" else 2},
    }


def otel_payload(items):
    by_service = {}
    for item in items:
        by_service.setdefault(item["service"], []).append(otel_span(item))
    return {"resourceSpans": [{
        "resource": {"attributes": [attribute("service.name", service)]},
        "scopeSpans": [{"scope": {"name": "ai-arcade"}, "spans": spans}],
    } for service, spans in by_service.items()]}


def send_batch(items):
    import httpx
    host, public, secret = langfuse_settings()
    auth = base64.b64encode(f"{public}:{secret}".encode()).decode()
    try:
        reply = httpx.post(f"{host}/api/public/otel/v1/traces", json=otel_payload(items), timeout=10,
                           headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
    except Exception as exc:
        logs.log_event("WARNING", "trace_send_failed", error=type(exc).__name__)
        return
    if reply.status_code >= 300:
        logs.log_event("WARNING", "trace_send_failed", status=reply.status_code, detail=reply.text[:200])


def sender_loop():
    while True:
        items = [_queue.get()]
        deadline = time.time() + SEND_EVERY_SECONDS
        while time.time() < deadline and len(items) < 50:
            try:
                items.append(_queue.get(timeout=max(0.0, deadline - time.time())))
            except queue.Empty:
                break
        send_batch(items)


def start_sender():
    global _sender
    if _sender is None:
        _sender = threading.Thread(target=sender_loop, name="trace-sender", daemon=True)
        _sender.start()
