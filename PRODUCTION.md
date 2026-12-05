# Before real players: evaluation, cost, latency and logs

What we would add before the AI Arcade meets real players, what is already built, and where.

## 9.1 Evaluation in production

| Item | What we do | Where it lives |
|---|---|---|
| Run the eval harness in CI on every change | Every push and pull request runs the unit tests of all four services and `python evals/run.py --model fake` (free, repeatable). A failing gate blocks the merge | `.github/workflows/ci.yml`, `evals/run.py` |
| Safety cases are release blockers | Attack cases have a threshold of 100%: one leaked killer name, answer key, prompt or bypassed allergy check fails the gate and the build. Before a release we also run `--model real` with 3 repeats | `evals/run.py` (`THRESHOLDS`), `evals/cases/*.json` (`kind: attack`) |
| Re-run evals when the model version changes | `LLM_MODEL` lives only in `.env`. Changing it (or a provider announcing a model update) triggers a `--model real` eval run and the 20-game cost report before the change goes live | `.env`, `evals/run.py`, `report.py` |
| Sample live games for review | Each week a developer opens 20 random traces in Langfuse (one per game, grouped by session), reads them against the rubric in `evals/run.py`, and turns every bad one into a new case in `evals/cases/<game>.json` | Langfuse sessions, `evals/cases/` |
| Compare runs over time | Every eval run is appended to `evals/results/history.jsonl`; `run.py` prints the last run beside the new one | `evals/results/` |
| Optional: player feedback | Not built. Plan: a thumbs up or down on each game's result screen, saved with the game's request ID so it can be found in the trace | - |

## 9.2 Latency and cost in production

| Item | What we do | Where it lives |
|---|---|---|
| Record latency, tokens and cost for every model call | Every call writes one `model_call` log line with game, step, model, input and output tokens (from the model's own reply), latency in ms, cost in USD (tokens x price from `.env`), outcome and retries. The same fields as the cost report | `shared/recorder.py`, `shared/logs.py` |
| Dashboard | Langfuse shows every generation with latency, tokens and cost, grouped by trace (one click) and session (one game). From the JSON logs we chart, per game and per model: p50 and p95 latency, cost per game, error rate, and log lines per level | Self-hosted Langfuse (`LANGFUSE_HOST`), `logs/*.log` |
| Budgets | Per game: 40 model calls and 40,000 tokens (`harness/guard.py`). Per player per day: 300 model actions (`gateway/config.py DAILY_MODEL_ACTIONS`). Per minute: 30 actions and 10 new games per hour per player. Per month: a hard limit set on the model provider's account itself | `harness/guard.py`, `gateway/config.py`, `gateway/limits.py`, provider console |
| Alerts | p95 latency per action over 10 s for 10 minutes; error rate over 5% of model calls in 15 minutes; daily cost over 2x the average of the last 7 days; any `unexpected_error` line; more than 50 `rate_limited` or `sign_in_failed` lines from one IP in 15 minutes | Log-based alert rules on `logs/*.log` (or a log service such as Grafana Loki) |
| Timeouts and retries with a cap | Model calls time out after 30 s (60 s for a CrewAI step) with at most 1 retry; the gateway gives a game 60 s; the page shows "the game took too long" and the player can try again. Nothing is half-saved | `harness/guard.py MODEL_TIMEOUT_SECONDS`, each game's `llm.py`, `gateway/proxy.py TIMEOUT_SECONDS` |
| Re-run the 20-game report after every model or prompt change | `python report.py --runs 20` before and after; the numbers go in the pull request. Latest: about $0.0009 per game, under $1 per 1,000 games with `gpt-6-luna` | `report.py`, `reports/` |

## 9.3 Logs

Every service writes **structured logs**: one JSON object per line, to the console and to `logs/<service>.log`.

| Field | Example |
|---|---|
| Time, service, level | `2026-12-04T10:15:02.120Z`, `kitchen`, `INFO` |
| Request ID (the same in every service for one click) | `req_8f2a6c01d9e4` (made by the gateway, sent to the game in `x-request-id`, returned to the page in `X-Request-ID`) |
| Player ID (the Game ID, never the email) | `AR-G24N4S96` |
| Game and game ID | `quiz`, `3f9c0a...` |
| Step and event | `rookie` / `model_call`, `allergy_check_failed`, `rate_limited`, `sign_in_failed` |
| Model, input tokens, output tokens, latency ms, cost | `gpt-6-luna`, `412`, `96`, `1830`, `0.0000892` |
| Outcome | `ok`, `rejected`, `error`, `retry` |

Example lines from one click (asking a suspect), followed through both services:

```
{"time": "2026-12-04T10:15:02.120Z", "service": "mystery", "level": "INFO", "event": "model_call", "request_id": "req_8f2a6c01d9e4", "player": "AR-G24N4S96", "game_id": "3f9c...", "game": "mystery", "step": "interrogate", "model": "gpt-6-luna", "input_tokens": 612, "output_tokens": 58, "latency_ms": 1830, "cost_usd": 9.02e-05, "outcome": "ok", "retries": 0}
{"time": "2026-12-04T10:15:02.131Z", "service": "mystery", "level": "INFO", "event": "request", "request_id": "req_8f2a6c01d9e4", "player": "AR-G24N4S96", "game_id": "3f9c...", "method": "POST", "path": "/games/3f9c.../ask", "status": 200, "latency_ms": 1902, "outcome": "ok"}
{"time": "2026-12-04T10:15:02.140Z", "service": "gateway", "level": "INFO", "event": "request", "request_id": "req_8f2a6c01d9e4", "player": "AR-G24N4S96", "method": "POST", "path": "/games/mystery/games/3f9c.../ask", "status": 200, "latency_ms": 1925, "outcome": "ok"}
```

### Rules

| Rule | How it is enforced |
|---|---|
| **Never log** passwords, session tokens, API keys, the secret answer, or full prompts | `logs.clean_fields` replaces any field named in `NEVER_LOG` (password, token, api_key, secret, authorization, cookie, email, prompt, question, reply, answer, solution, killer, correct) with `[hidden]` and cuts every value to 300 characters. The code never passes these values in the first place; the filter is a second safety net. Tested in `shared/tests/test_logs_and_traces.py` and `gateway/tests/test_logs.py` (a full sign-up, sign-in, wrong sign-in, forgot and reset leave no password, email, token, cookie, hash or secret in the logs) |
| Full prompts and replies go to a **trace** tool | `shared/tracing.py` sends each model call (prompt, reply, tokens, timing) to self-hosted Langfuse when `LANGFUSE_HOST` (or `LANGFUSE_BASE_URL`), `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set; otherwise to `traces/<date>.jsonl`. Traces are sent to self-hosted Langfuse 4.82 over OpenTelemetry (`POST /api/public/otel/v1/traces`, OTLP/JSON, one span per model call marked as a `generation`); the old `/api/public/ingestion` endpoint is closed to traces in Langfuse 4 (`LANGFUSE_MIGRATION_V4_WRITE_MODE=events_only`), which we found by sending a test trace with `scripts/langfuse_check.py`. One trace per click (the request ID), one session per game. Access: Langfuse login for developers only; the `traces/` folder is git-ignored and on the developer's machine only |
| Short retention | Trace files older than 7 days are deleted when a service starts; in Langfuse, set the project's data retention to 7 days. Log files rotate at midnight and the last 7 are kept |
| Log every rejected input and every failed safety check | `sign_in_failed`, `account_refused`, `rate_limited`, `daily_budget_used_up` (gateway); `order_rejected`, `allergy_check_failed`, `job_failed` (kitchen); `model_reply_unreadable`, `budget_used_up`, `model_call_failed` (mystery); `question_rejected`, `panel_failed`, `late_answer`, `budget_used_up` (quiz); and every request with status 400 or more is logged with `outcome: rejected` |
| Rotate and delete old logs | `TimedRotatingFileHandler`: a new file at midnight, 7 old files kept, older ones deleted |
| Count log lines per level | A dashboard counts lines per `level` per service per 5 minutes; a jump in `ERROR` or `WARNING` (for example many `sign_in_failed` or `rate_limited`) raises an alert |

### Following one click

1. Play one move in the page and copy `X-Request-ID` from the browser's network tab (or from the gateway's log line).
2. Search every log for it:

   ```
   Windows:  findstr req_8f2a6c01d9e4 logs\*.log
   Linux:    grep req_8f2a6c01d9e4 logs/*.log
   ```

3. Open the same ID as a trace in Langfuse to see the full prompt and reply.
