import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))

import httpx
from arcade import setting

SERVICE = "http://127.0.0.1:8301"
PLAYER = "AR-TERMINAL1"
HEADERS = {"x-internal-secret": setting("INTERNAL_SECRET"), "x-player-id": PLAYER}


def call(client, method, path, body=None):
    reply = client.request(method, SERVICE + path, headers=HEADERS, json=body)
    if reply.status_code >= 400:
        print(f"\n  !! {reply.json().get('message', reply.text)}\n")
        return None
    return reply.json()


def show_new_lines(game, seen, names):
    for line in game["history"][seen:]:
        who = names.get(line["who"], line["who"].upper())
        print(f"  {who}: {line['text']}")
    return len(game["history"])


def ask(client, game_id, suspect, question, names):
    print(f"  {names[suspect]}: ", end="", flush=True)
    with client.stream("POST", f"{SERVICE}/games/{game_id}/ask", headers=HEADERS,
                       json={"suspect": suspect, "question": question}) as reply:
        if reply.status_code >= 400:
            reply.read()
            print(f"\n  !! {reply.json().get('message')}\n")
            return None
        game = None
        for line in reply.iter_lines():
            if not line:
                continue
            event = json.loads(line)
            if event["type"] == "token":
                print(event["text"], end="", flush=True)
            else:
                game = event["game"]
                if event["type"] == "error":
                    print(f"\n  !! {event['message']}")
        print()
        return game


def pick(prompt, options):
    for number, (key, label) in enumerate(options, 1):
        print(f"   {number}. {label}")
    choice = input(f"{prompt} (number): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(options):
        return options[int(choice) - 1][0]
    print("  !! Not a choice.")
    return None


def main():
    with httpx.Client(timeout=90) as client:
        case = call(client, "GET", "/case")
        if case is None:
            return
        names = {s["id"]: s["name"] for s in case["suspects"]}
        names.update({"detective": "YOU", "narrator": "NARRATOR", "clue": "CLUE", "files": "FILES", "verdict": "VERDICT"})
        suspects = [(s["id"], f"{s['name']} ({s['role']})") for s in case["suspects"]]
        rooms = [(r["id"], r["name"]) for r in case["rooms"]]
        weapons = [(w["id"], w["name"]) for w in case["weapons"]]

        print(f"\n=== {case['title']} ===\n{case['intro']}\n")
        game = call(client, "POST", "/games")
        seen = 0
        while game and game["status"] in ("playing", "confirming"):
            if game["status"] == "confirming":
                sure = input(f"  {game['pending']['question']} (y/n): ").strip().lower() == "y"
                game = call(client, "POST", f"/games/{game['id']}/confirm", {"sure": sure}) or game
                seen = show_new_lines(game, seen, names)
                continue
            print(f"\n[{game['questions_left']} questions left, {len(game['clues'])} clues found]")
            action = input("a = ask a suspect, s = search a room, f = read the files, c = clues, x = accuse, q = quit: ").strip().lower()
            if action == "q":
                return
            if action == "c":
                for clue in game["clues"] or [{"text": "No clues yet."}]:
                    print(f"  - {clue['text']}")
            elif action == "a":
                suspect = pick("Who", suspects)
                if suspect:
                    question = input("Your question: ")
                    updated = ask(client, game["id"], suspect, question, names)
                    if updated:
                        game, seen = updated, len(updated["history"])
            elif action == "s":
                room = pick("Which room", rooms)
                if room:
                    game = call(client, "POST", f"/games/{game['id']}/search", {"room": room}) or game
                    seen = show_new_lines(game, seen, names)
            elif action == "f":
                question = input("What do you look up: ")
                game = call(client, "POST", f"/games/{game['id']}/files", {"question": question}) or game
                seen = show_new_lines(game, seen, names)
            elif action == "x":
                suspect = pick("Who did it", suspects)
                weapon = pick("With what", weapons) if suspect else None
                if suspect and weapon:
                    game = call(client, "POST", f"/games/{game['id']}/accuse",
                                {"suspect": suspect, "weapon": weapon}) or game
                    seen = show_new_lines(game, seen, names)
        if game and game.get("result"):
            print(f"\nGame over: {game['result']['outcome'].upper()} after {game['result']['effort']} questions.\n")


if __name__ == "__main__":
    main()
