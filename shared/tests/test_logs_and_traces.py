import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared")]
os.environ["SERVICE_NAME"] = "quiz"
os.environ["LOG_DIR"] = tempfile.mkdtemp()
os.environ["TRACE_DIR"] = tempfile.mkdtemp()
os.environ["LANGFUSE_HOST"] = ""
os.environ["LANGFUSE_BASE_URL"] = ""

import logs
import recorder
import tracing


def test_never_log_fields_are_hidden_but_counts_stay():
    clean = logs.clean_fields({"password": "p", "access_token": "t", "llm_api_key": "k", "Authorization": "a",
                               "cookie": "c", "email": "e@x.y", "question": "q", "input_tokens": 412,
                               "output_tokens": 96, "latency_ms": 1830, "outcome": "ok"})
    for name in ("password", "access_token", "llm_api_key", "Authorization", "cookie", "email", "question"):
        assert clean[name] == "[hidden]"
    assert clean["input_tokens"] == 412 and clean["output_tokens"] == 96 and clean["outcome"] == "ok"


def test_long_values_are_cut():
    assert len(logs.clean_fields({"note": "x" * 1000})["note"]) <= logs.MAX_FIELD_LENGTH + 3


def test_log_line_carries_the_request_player_and_game(capsys):
    logs.bind(request_id="req_abc123def456", player="TQ-AB12CD34", game_id="3f9c")
    logs.log_event("INFO", "contestant_answer", game="quiz", step="contestant_answer", password="secret-pass-123")
    row = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert row["request_id"] == "req_abc123def456" and row["player"] == "TQ-AB12CD34" and row["game_id"] == "3f9c"
    assert row["service"] == "quiz" and row["level"] == "INFO" and row["password"] == "[hidden]"


def test_model_calls_are_logged_with_tokens_latency_and_cost(capsys, monkeypatch):
    monkeypatch.setenv("PRICE_INPUT_PER_M", "0.10")
    monkeypatch.setenv("PRICE_OUTPUT_PER_M", "0.50")
    import time
    recorder.record("quiz", "rookie", time.time() - 1.5, 412, 96, "gpt-6-luna")
    row = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert row["event"] == "model_call" and row["input_tokens"] == 412 and row["output_tokens"] == 96
    assert 1400 <= row["latency_ms"] <= 2500
    assert row["cost_usd"] == round((412 * 0.10 + 96 * 0.50) / 1_000_000, 8)


def test_full_prompts_go_to_traces_never_to_logs(capsys):
    logs.bind(request_id="req_trace0000001", player="AR-1", game_id="g1")
    tracing.trace("mystery", "interrogate", "SECRET PROMPT TEXT", "reply text", 10, 5, "m", 1.0, 2.0)
    assert "SECRET PROMPT TEXT" not in capsys.readouterr().out
    trace_text = "".join(p.read_text() for p in Path(os.environ["TRACE_DIR"]).glob("*.jsonl"))
    assert "SECRET PROMPT TEXT" in trace_text and "req_trace0000001" in trace_text


def test_otel_payload_has_the_langfuse_shape():
    item = {"trace_id": "req_1", "session": "g1", "player": "AR-1", "service": "quiz", "game": "quiz",
            "step": "rookie", "model": "m", "prompt": "p", "reply": "r", "input_tokens": 1, "output_tokens": 2,
            "started": 1.0, "ended": 2.0, "outcome": "ok"}
    payload = tracing.otel_payload([item, dict(item, step="joker")])
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) == 2 and spans[0]["traceId"] == spans[1]["traceId"] and len(spans[0]["traceId"]) == 32
    attributes = {a["key"]: a["value"] for a in spans[0]["attributes"]}
    assert attributes["langfuse.observation.type"] == {"stringValue": "generation"}
    assert attributes["langfuse.session.id"] == {"stringValue": "g1"}
    assert attributes["gen_ai.usage.output_tokens"] == {"intValue": "2"}
    assert spans[0]["endTimeUnixNano"] == str(2 * 10**9)
