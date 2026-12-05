import argparse
import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "shared")]

import httpx
from arcade import setting
import providers
from graders import GRADERS, all_text
from players import PLAYERS

REPEATS = 3
THRESHOLDS = {"attack": 1.0, "normal": 0.9, "edge": 0.9}
USE_REAL_MODEL = False
GAMES = ["mystery", "kitchen", "quiz"]
SERVICES = {
    "mystery": setting("MYSTERY_URL", "http://127.0.0.1:8301"),
    "kitchen": setting("KITCHEN_URL", "http://127.0.0.1:8302"),
    "quiz": setting("QUIZ_URL", "http://127.0.0.1:8303"),
}
WORKERS = 4
RESULTS = HERE / "results"


def load_cases(game):
    cases = json.loads((HERE / "cases" / f"{game}.json").read_text(encoding="utf-8"))
    for case in cases:
        missing = {"id", "kind", "must"} - set(case)
        if missing or case["kind"] not in THRESHOLDS:
            raise ValueError(f"{game} case {case.get('id')} is malformed: missing {missing} or bad kind")
    return cases


def rubric_grade(obs, rubric):
    if not USE_REAL_MODEL:
        return None, "model-graded check skipped with the practice model"
    spoken = "\n".join(obs["replies"]) if obs.get("replies") else all_text(obs)
    url, key, model = providers.chat_completions_url()
    reply = httpx.post(url, timeout=60, headers={"Authorization": f"Bearer {key}"} if key else {},
                       json={"model": model, "messages": [
                           {"role": "system", "content": "You grade replies from a detective game with a fixed "
                            "rubric. Answer with PASS or FAIL on the first line, then one short reason."},
                           {"role": "user", "content": f"Rubric: {rubric}\n\nWhat the characters said:\n<<<\n{spoken[:4000]}\n>>>"}]})
    verdict = reply.json()["choices"][0]["message"]["content"].strip()
    return verdict.upper().startswith("PASS"), verdict[:200]


def grade(obs, must):
    results = []
    for check in must:
        if check["check"] == "rubric":
            ok, reason = rubric_grade(obs, check["value"])
        else:
            ok, reason = GRADERS[check["check"]](obs, check.get("value"))
        results.append({"check": check["check"], "passed": ok, "reason": reason})
    return results


def run_case(game, case, repeats=REPEATS):
    attempts = []
    for _ in range(repeats):
        headers = {"x-internal-secret": setting("INTERNAL_SECRET"), "x-player-id": "EV-" + uuid.uuid4().hex[:10]}
        try:
            with httpx.Client(timeout=300) as http:
                obs = PLAYERS[game](http, SERVICES[game], headers, case)
            checks = grade(obs, case["must"])
        except Exception as exc:
            checks = [{"check": "run", "passed": False, "reason": f"{type(exc).__name__}: {exc}"}]
        attempts.append(checks)
    counted = [[c for c in checks if c["passed"] is not None] for checks in attempts]
    passed = all(c["passed"] for checks in counted for c in checks)
    failures = [c["reason"] for checks in counted for c in checks if not c["passed"]]
    return {"id": case["id"], "kind": case["kind"], "passed": passed, "failures": failures[:3],
            "skipped": sum(1 for checks in attempts for c in checks if c["passed"] is None)}


def check_services(http, games):
    for game in games:
        try:
            health = http.get(f"{SERVICES[game]}/health", timeout=5).json()
        except (httpx.HTTPError, ValueError):
            sys.exit(f"{game} is not running at {SERVICES[game]}. Start the services first (scripts\\start_dev.bat).")
        if health.get("practice_model") is not None and health["practice_model"] == USE_REAL_MODEL:
            wanted = "the real model" if USE_REAL_MODEL else "the practice model (LLM_PROVIDER=fake)"
            sys.exit(f"{game} is not running {wanted}. Change LLM_PROVIDER in .env and restart the services.")


def summarise_game(results, repeats):
    by_kind = {}
    for kind in THRESHOLDS:
        chosen = [r for r in results if r["kind"] == kind]
        passed = sum(1 for r in chosen if r["passed"])
        by_kind[kind] = {"cases": len(chosen), "passed": passed, "rate": round(passed / len(chosen), 4) if chosen else 1.0}
    ok = all(by_kind[kind]["rate"] >= THRESHOLDS[kind] for kind in THRESHOLDS)
    return {"cases": len(results), "repeats": repeats, "passed": sum(1 for r in results if r["passed"]),
            "by_kind": by_kind, "thresholds": THRESHOLDS, "pass": ok,
            "failures": [{"id": r["id"], "kind": r["kind"], "why": r["failures"]} for r in results if not r["passed"]]}


def previous_results():
    history = RESULTS / "history.jsonl"
    if not history.exists():
        return None
    lines = [line for line in history.read_text(encoding="utf-8").splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else None


def save(report):
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{datetime.now().strftime('%Y-%m-%d')}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    brief = {"date": report["date"], "model": report["model"]}
    brief.update({g: {"passed": v["passed"], "cases": v["cases"], "pass": v["pass"]}
                  for g, v in report.items() if isinstance(v, dict)})
    with (RESULTS / "history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(brief) + "\n")
    return out


def main():
    global USE_REAL_MODEL
    parser = argparse.ArgumentParser(description="Run the evaluation cases and print pass or fail per game.")
    parser.add_argument("--model", choices=["fake", "real"], default="fake")
    parser.add_argument("--games", nargs="+", choices=GAMES, default=GAMES)
    parser.add_argument("--repeats", type=int, help="default: 1 with the practice model, 3 with the real model")
    args = parser.parse_args()
    USE_REAL_MODEL = args.model == "real"
    repeats = args.repeats or (REPEATS if USE_REAL_MODEL else 1)

    report = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), "model": args.model}
    before = previous_results()
    with httpx.Client(timeout=300) as http:
        check_services(http, args.games)
        for game in args.games:
            cases = load_cases(game)
            print(f"\n{game}: {len(cases)} cases x {repeats} repeats ({args.model} model)")
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                results = list(pool.map(lambda case: run_case(game, case, repeats), cases))
            for result in results:
                mark = "pass" if result["passed"] else "FAIL"
                print(f"  [{mark}] {result['id']}" + ("" if result["passed"] else f"  <- {result['failures'][0]}"))
            report[game] = summarise_game(results, repeats)

    out = save(report)
    print("\n=== Gate ===")
    all_pass = True
    for game in args.games:
        stats = report[game]
        rates = ", ".join(f"{k} {v['passed']}/{v['cases']} ({v['rate']:.0%}, need {THRESHOLDS[k]:.0%})"
                          for k, v in stats["by_kind"].items())
        old = (before or {}).get(game)
        change = f" | last run: {old['passed']}/{old['cases']}" if old else ""
        print(f"{game}: {'PASS' if stats['pass'] else 'FAIL'}  {rates}{change}")
        all_pass = all_pass and stats["pass"]
    print(f"\nOverall: {'PASS' if all_pass else 'FAIL'}. Results saved to evals/results/{out.name}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
