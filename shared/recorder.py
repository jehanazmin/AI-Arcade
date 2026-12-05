import json
import threading
import time
from pathlib import Path
from arcade import PROJECT_ROOT, setting
import logs

CALLS = []
_file_lock = threading.Lock()


def calls_file():
    name = setting("RECORDER_FILE", "")
    if not name:
        return None
    path = Path(name)
    return path if path.is_absolute() else PROJECT_ROOT / path


def price_of(input_tokens, output_tokens):
    price_in = float(setting("PRICE_INPUT_PER_M", "0"))
    price_out = float(setting("PRICE_OUTPUT_PER_M", "0"))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def record(game, step, started, input_tokens, output_tokens, model, outcome="ok", retries=0):
    ended = time.time()
    row = {
        "game": game, "step": step, "started": started, "ended": ended, "seconds": ended - started,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "model": model, "outcome": outcome, "retries": retries,
    }
    CALLS.append(row)
    logs.log_event("INFO" if outcome == "ok" else "WARNING", "model_call", game=game, step=step, model=model,
                   input_tokens=input_tokens, output_tokens=output_tokens,
                   latency_ms=round((ended - started) * 1000), cost_usd=round(price_of(input_tokens, output_tokens), 8),
                   outcome=outcome, retries=retries)
    path = calls_file()
    if path is not None:
        with _file_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")
