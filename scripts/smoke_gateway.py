import json
import sys
import time

import httpx

from dev_account import sign_in

GATEWAY = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8300"


def check(label, reply, expected=(200, 201, 202)):
    ok = reply.status_code in expected
    print(f"[{'ok' if ok else 'FAIL'}] {label}: {reply.status_code}")
    if not ok:
        print("      ", reply.text[:300])
        sys.exit(1)
    return reply.json() if reply.headers.get("content-type", "").startswith("application/json") else reply.text


def main():
    with httpx.Client(base_url=GATEWAY, timeout=120) as http:
        print("Games:", check("health", http.get("/health/games"))["games"])
        cookie = sign_in(http)
        check("signed-out game call is refused", http.post("/games/mystery/games"), expected=(401,))

        game = check("mystery: new case", http.post("/games/mystery/games", headers=cookie))
        check("mystery: search the study", http.post(f"/games/mystery/games/{game['id']}/search",
                                                     headers=cookie, json={"room": "r1"}))
        reply = http.post(f"/games/mystery/games/{game['id']}/ask", headers=cookie,
                          json={"suspect": "s3", "question": "Where were you at eleven?"})
        lines = [json.loads(line) for line in check("mystery: ask (streamed)", reply).splitlines() if line]
        print("       suspect said:", "".join(l["text"] for l in lines if l["type"] == "token")[:120])
        check("mystery: accuse", http.post(f"/games/mystery/games/{game['id']}/accuse", headers=cookie,
                                           json={"suspect": "s2", "weapon": "w3"}))
        check("mystery: confirm", http.post(f"/games/mystery/games/{game['id']}/confirm", headers=cookie,
                                            json={"sure": True}))

        job = check("kitchen: order", http.post("/games/kitchen/orders", headers=cookie,
                                                json={"ingredients": ["rice", "eggs", "carrot", "spring onion",
                                                                      "soy sauce"], "servings": 2}))
        job_id = job["id"]
        for _ in range(90):
            reply = http.get(f"/games/kitchen/orders/{job_id}", headers=cookie)
            if reply.status_code == 429:
                time.sleep(int(reply.headers.get("retry-after", "5")))
                continue
            job = check("kitchen: progress", reply) if reply.status_code != 200 else reply.json()
            if job["status"] != "cooking":
                break
            print("       ...", job["progress"][-1])
            time.sleep(2)
        print(f"[{'ok' if job['status'] in ('served', 'refused') else 'FAIL'}] kitchen: finished as {job['status']}")

        quiz = check("quiz: new game", http.post("/games/quiz/games", headers=cookie, json={"topic": "Space"}))
        for number in range(5):
            check(f"quiz: round {number + 1}", http.post(f"/games/quiz/games/{quiz['id']}/next", headers=cookie))
            http.post(f"/games/quiz/games/{quiz['id']}/answer", headers=cookie, json={"choice": 2})
            quiz = check(f"quiz: finish round {number + 1}",
                         http.post(f"/games/quiz/games/{quiz['id']}/finish", headers=cookie))
        print("       final scores:", quiz["scores"])

        for board in ("mystery", "kitchen", "quiz"):
            top = check(f"leaderboard {board}", http.get(f"/leaderboard/{board}", headers=cookie))
            print("       me:", top["me"])
        check("the page cannot post a score", http.post("/leaderboard/quiz", headers=cookie,
                                                        json={"points": 9999}), expected=(403, 404))
        print("\nAll three games work through the gateway.")


if __name__ == "__main__":
    main()
