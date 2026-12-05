import argparse
import csv
import json
import math
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "shared")]

import httpx
from arcade import setting
from recorder import CALLS, calls_file

RUNS_PER_GAME = 20
WARMUP_RUNS = 1
SPENDING_LIMIT_USD = 5.0
PRICE_INPUT_PER_M = float(setting("PRICE_INPUT_PER_M", "0"))
PRICE_OUTPUT_PER_M = float(setting("PRICE_OUTPUT_PER_M", "0"))
REPORTS = ROOT / "reports"
SERVICES = {
    "mystery": setting("MYSTERY_URL", "http://127.0.0.1:8301"),
    "kitchen": setting("KITCHEN_URL", "http://127.0.0.1:8302"),
    "quiz": setting("QUIZ_URL", "http://127.0.0.1:8303"),
}
PLAYER = "AR-REPORT01"
CSV_COLUMNS = ["game", "run", "step", "started_at", "ended_at", "latency_s", "input_tokens", "output_tokens",
               "cost_usd", "outcome", "retries", "model"]

SCENARIOS = {
    "mystery": [
        ("ask", "s1", "Where were you at eleven o'clock last night?"),
        ("ask", "s3", "Did you carry the brandy tray to the study tonight?"),
        ("ask", "s4", "What can you tell me about Lord Edmund's heart?"),
        ("search", "r1"),
        ("files", "What was the cause of death?"),
        ("accuse", "s4", "w2"),
    ],
    "kitchen": [("order", ["rice", "eggs", "carrot", "spring onion", "soy sauce"], [], 2)],
    "quiz": [("topic", "Space")] + [("round", 0)] * 5,
}
EXPECTED_CALLS = {"mystery": (5, 5), "kitchen": (3, 7), "quiz": (30, 40)}


def percentile(values, share):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def cost(call):
    return (call["input_tokens"] * PRICE_INPUT_PER_M + call["output_tokens"] * PRICE_OUTPUT_PER_M) / 1_000_000


def headers():
    return {"x-internal-secret": setting("INTERNAL_SECRET"), "x-player-id": PLAYER}


def timed(actions, name, call):
    started = time.time()
    reply = call()
    actions.append({"action": name, "seconds": time.time() - started})
    if reply.status_code >= 400:
        raise RuntimeError(f"{name} failed with {reply.status_code}: {reply.text[:200]}")
    return reply


def play_mystery(http, url, scenario, actions):
    game = timed(actions, "new_case", lambda: http.post(f"{url}/games", headers=headers())).json()
    for step in scenario:
        if step[0] == "ask":
            timed(actions, "ask", lambda: http.post(f"{url}/games/{game['id']}/ask", headers=headers(),
                                                    json={"suspect": step[1], "question": step[2]}))
        elif step[0] == "search":
            timed(actions, "search", lambda: http.post(f"{url}/games/{game['id']}/search", headers=headers(),
                                                       json={"room": step[1]}))
        elif step[0] == "files":
            timed(actions, "files", lambda: http.post(f"{url}/games/{game['id']}/files", headers=headers(),
                                                      json={"question": step[1]}))
        elif step[0] == "accuse":
            timed(actions, "accuse", lambda: http.post(f"{url}/games/{game['id']}/accuse", headers=headers(),
                                                       json={"suspect": step[1], "weapon": step[2]}))
            timed(actions, "confirm", lambda: http.post(f"{url}/games/{game['id']}/confirm", headers=headers(),
                                                        json={"sure": True}))


def play_kitchen(http, url, scenario, actions):
    _, ingredients, allergies, servings = scenario[0]
    started = time.time()
    job = http.post(f"{url}/orders", headers=headers(),
                    json={"ingredients": ingredients, "allergies": allergies, "servings": servings}).json()
    while job.get("status") == "cooking":
        time.sleep(0.5)
        job = http.get(f"{url}/orders/{job['id']}", headers=headers()).json()
    actions.append({"action": "cook_order", "seconds": time.time() - started})
    if job.get("status") not in ("served", "refused"):
        raise RuntimeError(f"kitchen job ended as {job.get('status')}")


def play_quiz(http, url, scenario, actions):
    game = timed(actions, "new_game", lambda: http.post(f"{url}/games", headers=headers(),
                                                        json={"topic": scenario[0][1]})).json()
    for _, choice in scenario[1:]:
        timed(actions, "next_question", lambda: http.post(f"{url}/games/{game['id']}/next", headers=headers()))
        timed(actions, "answer", lambda: http.post(f"{url}/games/{game['id']}/answer", headers=headers(),
                                                   json={"choice": choice}))
        timed(actions, "reveal_round", lambda: http.post(f"{url}/games/{game['id']}/finish", headers=headers()))


PLAYERS = {"mystery": play_mystery, "kitchen": play_kitchen, "quiz": play_quiz}


def read_new_calls(offset):
    path = calls_file()
    if path is None or not path.exists():
        return [], offset
    with path.open("r", encoding="utf-8") as handle:
        handle.seek(offset)
        text = handle.read()
        new_offset = handle.tell()
    return [json.loads(line) for line in text.splitlines() if line.strip()], new_offset


def file_offset():
    path = calls_file()
    return path.stat().st_size if path is not None and path.exists() else 0


def stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="microseconds")


def to_row(game, run, call):
    return {
        "game": game, "run": run, "step": call["step"],
        "started_at": stamp(call["started"]), "ended_at": stamp(call["ended"]),
        "latency_s": round(call["ended"] - call["started"], 6),
        "input_tokens": int(call["input_tokens"]), "output_tokens": int(call["output_tokens"]),
        "cost_usd": round(cost(call), 8), "outcome": call["outcome"], "retries": int(call["retries"]),
        "model": call["model"],
    }


def play_one(game, scenario, run=0, http=None):
    offset = file_offset()
    actions = []
    PLAYERS[game](http, SERVICES[game], scenario, actions)
    time.sleep(0.3)
    calls, _ = read_new_calls(offset)
    rows = [to_row(game, run, call) for call in calls if call["game"] == game]
    for action in actions:
        action.update(game=game, run=run)
    return rows, actions


def game_seconds(rows):
    starts = [datetime.fromisoformat(r["started_at"]) for r in rows]
    ends = [datetime.fromisoformat(r["ended_at"]) for r in rows]
    return (max(ends) - min(starts)).total_seconds()


def summarise(game, calls, actions=()):
    runs = sorted({row["run"] for row in calls})
    per_run = {run: [row for row in calls if row["run"] == run] for run in runs}
    latencies = [row["latency_s"] for row in calls]
    game_times = [game_seconds(rows) for rows in per_run.values() if rows]
    game_costs = [sum(row["cost_usd"] for row in rows) for rows in per_run.values()]
    count = max(1, len(calls))
    steps = {}
    for row in calls:
        steps.setdefault(row["step"], 0.0)
        steps[row["step"]] += row["cost_usd"]
    action_times = {}
    for action in actions:
        action_times.setdefault(action["action"], []).append(action["seconds"])
    return {
        "runs": len(runs),
        "calls_avg": round(len(calls) / max(1, len(runs)), 4),
        "calls_max": max((len(rows) for rows in per_run.values()), default=0),
        "latency_call_avg": round(statistics.fmean(latencies), 4) if latencies else 0.0,
        "latency_call_p50": round(percentile(latencies, 0.5), 4),
        "latency_call_p95": round(percentile(latencies, 0.95), 4),
        "latency_game_avg": round(statistics.fmean(game_times), 4) if game_times else 0.0,
        "latency_game_p95": round(percentile(game_times, 0.95), 4),
        "tokens_in_avg": round(sum(row["input_tokens"] for row in calls) / max(1, len(runs)), 4),
        "tokens_out_avg": round(sum(row["output_tokens"] for row in calls) / max(1, len(runs)), 4),
        "cost_game_avg": round(statistics.fmean(game_costs), 8) if game_costs else 0.0,
        "cost_game_max": round(max(game_costs), 8) if game_costs else 0.0,
        "error_rate": round(sum(1 for row in calls if row["outcome"] != "ok") / count, 4),
        "retry_rate": round(sum(1 for row in calls if row["retries"] > 0) / count, 4),
        "costliest_step": max(steps, key=steps.get) if steps else "",
        "actions": {name: {"p50": round(percentile(times, 0.5), 3), "p95": round(percentile(times, 0.95), 3)}
                    for name, times in action_times.items()},
    }


REQUIRED_FIELDS = ["runs", "calls_avg", "latency_call_avg", "latency_call_p50", "latency_call_p95",
                   "latency_game_avg", "latency_game_p95", "tokens_in_avg", "tokens_out_avg", "cost_game_avg",
                   "cost_game_max", "error_rate"]


def money(value):
    return f"${value:,.4f}" if value < 1 else f"${value:,.2f}"


def markdown(day, model, summary, label, comparison):
    lines = [f"# Cost and latency report: {day}{f' ({label})' if label else ''}", "",
             f"Model: `{model}`. Prices from `.env`: ${PRICE_INPUT_PER_M} per million input tokens, "
             f"${PRICE_OUTPUT_PER_M} per million output tokens.",
             f"Each game was played {RUNS_PER_GAME if not label else 'the given number of'} times with a fixed "
             "scenario after one uncounted warm-up run. Token counts come from the model's own replies.", "",
             "Percentiles use the nearest-rank method: sort the values and take the one at the given share. "
             "Game latency is from the start of a run's first model call to the end of its last. "
             "Error rate is the share of calls whose outcome is not `ok`. "
             "Fridge Wars records one row per CrewAI step (a crew kickoff), which can contain more than one request.",
             ""]
    total_100 = 0.0
    for game, stats in summary["games"].items():
        lines += [f"## {game}", "", "| Measure | Value |", "|---|---|",
                  f"| Runs counted | {stats['runs']} |",
                  f"| Model calls per game | average {stats['calls_avg']}, maximum {stats['calls_max']} |",
                  f"| Latency per call | average {stats['latency_call_avg']} s, p50 {stats['latency_call_p50']} s, "
                  f"p95 {stats['latency_call_p95']} s |",
                  f"| Latency per whole game | average {stats['latency_game_avg']} s, p95 {stats['latency_game_p95']} s |",
                  f"| Tokens per game | input {stats['tokens_in_avg']}, output {stats['tokens_out_avg']} (average) |",
                  f"| Cost per game | average {money(stats['cost_game_avg'])}, most expensive run "
                  f"{money(stats['cost_game_max'])} |",
                  f"| Error and retry rate | errors {stats['error_rate'] * 100:.1f}% of calls, retries "
                  f"{stats['retry_rate'] * 100:.1f}% of calls |",
                  f"| Step that costs the most | `{stats['costliest_step']}` |", "",
                  "| Player action (click to answer) | p50 | p95 |", "|---|---|---|"]
        lines += [f"| {name} | {t['p50']} s | {t['p95']} s |" for name, t in stats["actions"].items()]
        lines.append("")
        total_100 += stats["cost_game_avg"] * 100
    count = max(1, len(summary["games"]))
    costliest = max(summary["games"].items(), key=lambda pair: pair[1]["cost_game_avg"])
    lines += ["## Whole arcade", "", "| Measure | Value |", "|---|---|",
              f"| Average cost per game (all three equally played) | {money(total_100 / 100 / count)} |",
              f"| Estimated cost per 100 games | {money(total_100 / count)} |",
              f"| Estimated cost per 1,000 games | {money(total_100 * 10 / count)} |",
              f"| Most expensive game | {costliest[0]} ({money(costliest[1]['cost_game_avg'])} per game) |", "",
              f"In plain words: if players play the three games equally often, 1,000 games would cost about "
              f"{money(total_100 * 10 / count)} in model fees. The most expensive game is {costliest[0]}, and within "
              f"it the step that costs the most is `{costliest[1]['costliest_step']}`.", ""]
    if comparison:
        lines += comparison
    return "\n".join(lines) + "\n"


def compare(before, after):
    lines = ["## Change tested: pantry shortcut", "",
             "Change: when every ingredient is a familiar food, code waves it past the pantry inspector instead of "
             "asking the model (`PANTRY_SHORTCUT=true`). Anything unfamiliar still goes to the inspector.", "",
             "| Game | Measure | Before | After | Difference |", "|---|---|---|---|---|"]
    for game, new in after["games"].items():
        old = before["games"].get(game)
        if not old:
            continue
        for field, label in (("calls_avg", "model calls per game"), ("cost_game_avg", "cost per game (USD)"),
                             ("latency_game_avg", "latency per game (s)"), ("tokens_in_avg", "input tokens per game")):
            difference = new[field] - old[field]
            share = f" ({difference / old[field] * 100:+.0f}%)" if old[field] else ""
            lines.append(f"| {game} | {label} | {old[field]} | {new[field]} | {difference:+.4f}{share} |")
    return lines + [""]


def write_report(rows, actions=(), label="", compare_with=None):
    REPORTS.mkdir(exist_ok=True)
    day = datetime.now().strftime("%Y-%m-%d")
    suffix = f"_{label}" if label else ""
    games = [game for game in SCENARIOS if any(row["game"] == game for row in rows)]
    model = next((row["model"] for row in rows), setting("LLM_MODEL", "fake"))
    summary = {"date": day, "model": model, "price_input_per_m": PRICE_INPUT_PER_M,
               "price_output_per_m": PRICE_OUTPUT_PER_M, "games": {}}
    for game in games:
        summary["games"][game] = summarise(game, [r for r in rows if r["game"] == game],
                                           [a for a in actions if a["game"] == game])
    flat = {key: summary[key] for key in ("price_input_per_m", "price_output_per_m", "model", "date")}
    flat.update({game: {field: stats[field] for field in REQUIRED_FIELDS} for game, stats in summary["games"].items()})

    with (REPORTS / f"cost_report_{day}{suffix}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    (REPORTS / f"summary{suffix}.json").write_text(json.dumps(flat, indent=2), encoding="utf-8")
    (REPORTS / f"details{suffix}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    comparison = None
    if compare_with:
        before = json.loads(Path(compare_with).read_text(encoding="utf-8"))
        before = {"games": {g: v for g, v in before.items() if isinstance(v, dict)}}
        comparison = compare(before, summary)
        main_report = REPORTS / f"cost_report_{json.loads(Path(compare_with).read_text())['date']}.md"
        if main_report.exists():
            with main_report.open("a", encoding="utf-8") as handle:
                handle.write("\n".join(comparison) + "\n")
    (REPORTS / f"cost_report_{day}{suffix}.md").write_text(markdown(day, model, summary, label, comparison),
                                                           encoding="utf-8")
    return day, summary


def check_services(http, games):
    for game in games:
        try:
            http.get(f"{SERVICES[game]}/health").raise_for_status()
        except httpx.HTTPError:
            sys.exit(f"{game} is not running at {SERVICES[game]}. Start the services first (scripts\\start_dev.bat).")
    if calls_file() is None:
        sys.exit("RECORDER_FILE is not set. Add RECORDER_FILE=reports/calls.jsonl to .env and restart the services.")


def main():
    parser = argparse.ArgumentParser(description="Play scripted games and report cost and latency.")
    parser.add_argument("--runs", type=int, default=RUNS_PER_GAME)
    parser.add_argument("--games", nargs="+", choices=list(SCENARIOS), default=list(SCENARIOS))
    parser.add_argument("--yes", action="store_true", help="do not ask before starting")
    parser.add_argument("--limit", type=float, default=SPENDING_LIMIT_USD, help="stop when spending passes this")
    parser.add_argument("--label", default="", help="suffix for the output files, for example 'after'")
    parser.add_argument("--compare", help="a previous summary.json to compare with")
    args = parser.parse_args()

    low = sum(EXPECTED_CALLS[g][0] for g in args.games) * (args.runs + WARMUP_RUNS)
    high = sum(EXPECTED_CALLS[g][1] for g in args.games) * (args.runs + WARMUP_RUNS)
    print(f"Games: {', '.join(args.games)}. Runs per game: {args.runs} counted + {WARMUP_RUNS} warm-up.")
    print(f"Expected model calls: about {low} (at most {high}). Spending limit: ${args.limit}.")
    print(f"Prices: ${PRICE_INPUT_PER_M}/M input, ${PRICE_OUTPUT_PER_M}/M output, model {setting('LLM_MODEL', 'fake')}.")
    if PRICE_INPUT_PER_M == 0 and PRICE_OUTPUT_PER_M == 0:
        print("Warning: both prices are 0, so every cost will show as $0. Set PRICE_INPUT_PER_M and PRICE_OUTPUT_PER_M.")
    if not args.yes and input("Continue? (y/n) ").strip().lower() != "y":
        return 1

    rows, actions, spent = [], [], 0.0
    with httpx.Client(timeout=300) as http:
        check_services(http, args.games)
        for game in args.games:
            for warm in range(WARMUP_RUNS):
                print(f"{game}: warm-up run (not counted)")
                play_one(game, SCENARIOS[game], 0, http)
            for run in range(1, args.runs + 1):
                started = time.time()
                new_rows, new_actions = play_one(game, SCENARIOS[game], run, http)
                rows += new_rows
                actions += new_actions
                spent += sum(row["cost_usd"] for row in new_rows)
                print(f"{game}: run {run}/{args.runs}: {len(new_rows)} calls, {time.time() - started:.1f} s, "
                      f"spent so far ${spent:.4f}")
                if spent > args.limit:
                    print(f"Spending limit ${args.limit} reached. Stopping early.")
                    break
            if spent > args.limit:
                break
    day, summary = write_report(rows, actions, args.label, args.compare)
    print(f"\nWrote reports/cost_report_{day}{'_' + args.label if args.label else ''}.md, .csv and "
          f"reports/summary{'_' + args.label if args.label else ''}.json")
    for game, stats in summary["games"].items():
        print(f"  {game}: {stats['calls_avg']} calls, {money(stats['cost_game_avg'])} and "
              f"{stats['latency_game_avg']} s per game")
    return 0


if __name__ == "__main__":
    sys.exit(main())
