import contextvars
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from arcade import PROJECT_ROOT, setting

SERVICES = {"gateway", "mystery", "kitchen", "quiz"}
SERVICE_NAME = setting("SERVICE_NAME", Path.cwd().name if Path.cwd().name in SERVICES else "arcade")
NEVER_LOG = {"password", "token", "api_key", "secret", "authorization", "cookie", "email", "prompt", "question",
             "reply", "answer", "solution", "killer", "correct"}
MAX_FIELD_LENGTH = 300
KEEP_DAYS = 7
REQUEST_ID = contextvars.ContextVar("request_id", default="")
PLAYER = contextvars.ContextVar("player", default="")
GAME_ID = contextvars.ContextVar("game_id", default="")
GAME_ROUTES = {"games", "orders"}

_logger = None


class CurrentStdout(logging.StreamHandler):
    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, value):
        pass


def logger():
    global _logger
    if _logger is None:
        _logger = logging.getLogger(f"arcade.{SERVICE_NAME}")
        _logger.setLevel(logging.INFO)
        _logger.propagate = False
        _logger.addHandler(CurrentStdout())
        folder = Path(setting("LOG_DIR", str(PROJECT_ROOT / "logs")))
        folder.mkdir(parents=True, exist_ok=True)
        handler = TimedRotatingFileHandler(folder / f"{SERVICE_NAME}.log", when="midnight", backupCount=KEEP_DAYS,
                                           encoding="utf-8", delay=True)
        _logger.addHandler(handler)
        for handler in _logger.handlers:
            handler.setFormatter(logging.Formatter("%(message)s"))
    return _logger


def new_request_id():
    return "req_" + uuid.uuid4().hex[:12]


def hidden(name):
    lowered = name.lower()
    return (lowered in NEVER_LOG or any(part in NEVER_LOG for part in lowered.split("_"))
            or any("_" in word and word in lowered for word in NEVER_LOG))


def clean_fields(fields):
    clean = {}
    for name, value in fields.items():
        if value is None:
            continue
        if hidden(name):
            clean[name] = "[hidden]"
            continue
        if not isinstance(value, (str, int, float, bool)):
            value = str(value)
        if isinstance(value, str) and len(value) > MAX_FIELD_LENGTH:
            value = value[:MAX_FIELD_LENGTH] + "..."
        clean[name] = value
    return clean


def log_event(level, event, request_id=None, **fields):
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
           "service": SERVICE_NAME, "level": level.upper(), "event": event,
           "request_id": request_id or REQUEST_ID.get() or None, "player": PLAYER.get() or None,
           "game_id": GAME_ID.get() or None}
    row = {key: value for key, value in row.items() if value is not None}
    row.update(clean_fields(fields))
    logger().log(getattr(logging, level.upper(), logging.INFO), json.dumps(row))
    return row


def timed_model_call(game, step, request_id, call):
    from recorder import record
    started = time.time()
    if request_id:
        REQUEST_ID.set(request_id)
    try:
        result = call()
    except Exception:
        record(game, step, started, 0, 0, setting("LLM_MODEL", "fake"), outcome="error")
        raise
    record(game, step, started, result["input_tokens"], result["output_tokens"], result["model"])
    return result["value"]


def bind_request(request):
    REQUEST_ID.set(request.headers.get("x-request-id") or new_request_id())
    PLAYER.set(request.headers.get("x-player-id", ""))
    parts = [part for part in request.url.path.split("/") if part]
    GAME_ID.set(parts[1] if len(parts) > 1 and parts[0] in GAME_ROUTES else "")


def bind(request_id="", player="", game_id=""):
    REQUEST_ID.set(request_id)
    PLAYER.set(player)
    GAME_ID.set(game_id)


def current():
    return {"request_id": REQUEST_ID.get(), "player": PLAYER.get(), "game_id": GAME_ID.get()}


def request_done(request, status, started):
    log_event("INFO" if status < 400 else ("ERROR" if status >= 500 else "WARNING"), "request",
              method=request.method, path=request.url.path, status=status,
              latency_ms=round((time.time() - started) * 1000), outcome="ok" if status < 400 else "rejected")
