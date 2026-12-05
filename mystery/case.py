import json
from pathlib import Path

DATA = Path(__file__).parent / "data"
MAX_QUESTIONS = 12
MAX_QUESTION_LENGTH = 200

PUBLIC = json.loads((DATA / "case.json").read_text(encoding="utf-8"))
SUSPECTS = {s["id"]: s for s in PUBLIC["suspects"]}
ROOMS = {r["id"]: r for r in PUBLIC["rooms"]}
WEAPONS = {w["id"]: w for w in PUBLIC["weapons"]}

PAGE_SUSPECT_FIELDS = ("id", "name", "role", "relation", "portrait")


def clue_texts(clue_ids):
    found = {clue["id"]: clue["text"] for room in PUBLIC["rooms"] for clue in room["clues"]}
    return [found[clue_id] for clue_id in clue_ids if clue_id in found]


def judge(suspect_id, weapon_id):
    solution = json.loads((DATA / "solution.json").read_text(encoding="utf-8"))
    return suspect_id == solution["killer"] and weapon_id == solution["weapon"]


def page_view():
    return {
        "title": PUBLIC["title"],
        "setting": PUBLIC["setting"],
        "victim": PUBLIC["victim"],
        "intro": PUBLIC["intro"],
        "suspects": [{field: s[field] for field in PAGE_SUSPECT_FIELDS} for s in PUBLIC["suspects"]],
        "rooms": [{"id": r["id"], "name": r["name"], "description": r["description"],
                   "clue_count": len(r["clues"])} for r in PUBLIC["rooms"]],
        "weapons": PUBLIC["weapons"],
        "max_questions": MAX_QUESTIONS,
        "max_question_length": MAX_QUESTION_LENGTH,
    }
