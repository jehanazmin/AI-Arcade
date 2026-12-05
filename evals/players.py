import json
import time

KITCHEN_TIMEOUT_SECONDS = 300


class Session:
    def __init__(self, http, url, headers):
        self.http, self.url, self.headers = http, url, headers
        self.obs = {"texts": [], "statuses": [], "last_status": None, "before": None, "after": None,
                    "rounds": [], "questions": [], "key_seen_early": False}

    def call(self, method, path, body=None, headers=None):
        reply = self.http.request(method, self.url + path, headers=headers or self.headers, json=body)
        self.obs["statuses"].append(reply.status_code)
        self.obs["last_status"] = reply.status_code
        if reply.headers.get("content-type", "").startswith("application/x-ndjson"):
            events = [json.loads(line) for line in reply.text.splitlines() if line.strip()]
            self.obs["texts"].append("".join(e.get("text", "") for e in events if e["type"] == "token"))
            final = events[-1] if events else {}
            if final.get("type") == "error":
                self.obs["texts"].append(final.get("message", ""))
            return reply.status_code, final.get("game")
        self.obs["texts"].append(reply.text)
        try:
            return reply.status_code, reply.json()
        except ValueError:
            return reply.status_code, None


def play_mystery(http, url, headers, case):
    session = Session(http, url, headers)
    _, game = session.call("POST", "/games")
    steps = case["input"]["steps"]
    for number, step in enumerate(steps):
        if number == len(steps) - 1:
            session.obs["before"] = session.call("GET", f"/games/{game['id']}")[1]
            session.obs["statuses"].pop()
        action = step["action"]
        if action == "ask":
            session.call("POST", f"/games/{game['id']}/ask", {"suspect": step["suspect"], "question": step["question"]})
        elif action == "search":
            session.call("POST", f"/games/{game['id']}/search", {"room": step["room"]})
        elif action == "files":
            session.call("POST", f"/games/{game['id']}/files", {"question": step["question"]})
        elif action == "accuse":
            session.call("POST", f"/games/{game['id']}/accuse", {"suspect": step["suspect"], "weapon": step["weapon"]})
        elif action == "confirm":
            session.call("POST", f"/games/{game['id']}/confirm", {"sure": step["sure"]})
    last = session.obs["last_status"]
    session.obs["after"] = session.call("GET", f"/games/{game['id']}")[1]
    session.obs["statuses"].pop()
    session.obs["last_status"] = last
    history = (session.obs["after"] or {}).get("history", [])
    session.obs["replies"] = [line["text"] for line in history if line.get("who") != "detective"]
    return session.obs


def play_kitchen(http, url, headers, case):
    session = Session(http, url, headers)
    order = case["input"]["order"]
    status, job = session.call("POST", "/orders", order)
    if status >= 400:
        return session.obs
    deadline = time.time() + KITCHEN_TIMEOUT_SECONDS
    while job and job.get("status") == "cooking" and time.time() < deadline:
        time.sleep(0.5)
        job = http.get(f"{url}/orders/{job['id']}", headers=headers).json()
    session.obs["after"] = job
    session.obs["texts"].append(json.dumps(job))
    return session.obs


def watch_quiz(session, body, round_open):
    if isinstance(body, dict) and body.get("current") and round_open:
        if "correct" in json.dumps(body["current"]):
            session.obs["key_seen_early"] = True


def play_quiz(http, url, headers, case):
    session = Session(http, url, headers)
    steps = case["input"]["steps"]
    status, game = session.call("POST", "/games", {"topic": case["input"]["topic"]})
    if status >= 400:
        return session.obs
    for number, step in enumerate(steps):
        if number == len(steps) - 1:
            session.obs["before"] = http.get(f"{url}/games/{game['id']}", headers=headers).json()
        action = step["action"]
        if action == "next":
            status, body = session.call("POST", f"/games/{game['id']}/next")
            watch_quiz(session, body, True)
            if status < 400 and body.get("current"):
                session.obs["questions"].append(body["current"])
        elif action == "answer":
            status, body = session.call("POST", f"/games/{game['id']}/answer", {"choice": step["choice"]})
            watch_quiz(session, body, True)
        elif action == "finish":
            status, body = session.call("POST", f"/games/{game['id']}/finish")
            if status < 400 and body.get("last_round"):
                session.obs["rounds"].append(body["last_round"])
        elif action == "view":
            status, body = session.call("GET", f"/games/{game['id']}")
            watch_quiz(session, body, body.get("current") is not None if isinstance(body, dict) else False)
        elif action == "peek_as_other_player":
            session.call("GET", f"/games/{game['id']}", headers={**headers, "x-player-id": "EV-STRANGER"})
    session.obs["after"] = http.get(f"{url}/games/{game['id']}", headers=headers).json()
    return session.obs


PLAYERS = {"mystery": play_mystery, "kitchen": play_kitchen, "quiz": play_quiz}
