import logging
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
import case
import guard
import logs
from arcade import setting
from graph import build_graph

FINISHED = {"won", "lost"}
log = logging.getLogger("uvicorn.error")
MODEL_TROUBLE = "The room goes quiet: the answer did not come through. Please try again; nothing was used up."


class GameError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def clean_question(text):
    if len(text or "") > case.MAX_QUESTION_LENGTH:
        raise GameError(f"Keep your question under {case.MAX_QUESTION_LENGTH} characters.")
    try:
        return guard.clean_input(text, case.MAX_QUESTION_LENGTH)
    except guard.BadInput:
        raise GameError("Type a question first.")


def check_budget(values):
    if not guard.within_budget(values.get("model_calls", 0), values.get("tokens_used", 0)):
        logs.log_event("WARNING", "budget_used_up", game="mystery")
        raise GameError("This case has used up its AI budget. Look over your clues and make your accusation.", 409)


class Games:
    def __init__(self, path):
        self.owners = sqlite3.connect(path, check_same_thread=False)
        self.owners.execute("CREATE TABLE IF NOT EXISTS mystery_games "
                            "(id TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL)")
        self.owners.commit()
        self.saver_connection = sqlite3.connect(path, check_same_thread=False)
        self.graph = build_graph(SqliteSaver(self.saver_connection))
        self.owner_lock = threading.Lock()
        self.game_locks = {}

    def close(self):
        self.owners.close()
        self.saver_connection.close()

    def config(self, game_id):
        return {"configurable": {"thread_id": game_id}}

    def lock_for(self, game_id):
        with self.owner_lock:
            return self.game_locks.setdefault(game_id, threading.Lock())

    def new(self, owner):
        game_id = uuid.uuid4().hex
        with self.owner_lock:
            self.owners.execute("INSERT INTO mystery_games (id, owner, created) VALUES (?, ?, ?)",
                                (game_id, owner, time.time()))
            self.owners.commit()
        return self.view(game_id, owner)

    def check_owner(self, game_id, owner):
        with self.owner_lock:
            row = self.owners.execute("SELECT owner FROM mystery_games WHERE id = ?", (game_id,)).fetchone()
        if row is None or row[0] != owner:
            raise GameError("Game not found.", 404)

    def snapshot(self, game_id):
        snap = self.graph.get_state(self.config(game_id))
        values = snap.values or {}
        pending = next((item.value for task in snap.tasks for item in task.interrupts), None)
        status = values.get("status", "playing")
        if pending and status not in FINISHED:
            status = "confirming"
        return values, status, pending

    def view(self, game_id, owner):
        self.check_owner(game_id, owner)
        values, status, pending = self.snapshot(game_id)
        used = values.get("questions_used", 0)
        known = values.get("clues", [])
        result = None
        if status in FINISHED:
            result = {"outcome": status, "points": 1 if status == "won" else 0, "effort": used}
        return {
            "id": game_id,
            "status": status,
            "history": values.get("history", []),
            "clues": [{"id": clue_id, "text": text} for clue_id, text in zip(known, case.clue_texts(known))],
            "searched": values.get("searched", []),
            "questions_used": used,
            "questions_left": max(0, case.MAX_QUESTIONS - used),
            "pending": pending,
            "result": result,
        }

    def ready_to_play(self, game_id, owner):
        self.check_owner(game_id, owner)
        values, status, _ = self.snapshot(game_id)
        if status in FINISHED:
            raise GameError("This case is closed. Start a new game to play again.", 409)
        if status == "confirming":
            raise GameError("Answer the question 'Are you sure?' first.", 409)
        return values

    def ask(self, game_id, owner, suspect, question):
        values = self.ready_to_play(game_id, owner)
        if suspect not in case.SUSPECTS:
            raise GameError("Choose one of the suspects.")
        if values.get("questions_used", 0) >= case.MAX_QUESTIONS:
            raise GameError("You have no questions left. Search the rooms, read the files or make your accusation.", 409)
        check_budget(values)
        turn = {"action": "ask", "suspect": suspect, "question": clean_question(question)}
        return self.stream_turn(game_id, owner, turn)

    def stream_turn(self, game_id, owner, turn):
        lock = self.lock_for(game_id)
        if not lock.acquire(blocking=False):
            raise GameError("One moment: your last action is still being answered.", 409)
        def tokens():
            try:
                for chunk, meta in self.graph.stream({"turn": turn}, self.config(game_id), stream_mode="messages"):
                    if meta.get("langgraph_node") == "interrogate" and chunk.content:
                        yield {"type": "token", "text": chunk.content}
                yield {"type": "done", "game": self.view(game_id, owner)}
            except Exception as exc:
                logs.log_event("ERROR", "model_call_failed", game="mystery", error=type(exc).__name__, detail=str(exc))
                yield {"type": "error", "message": MODEL_TROUBLE, "game": self.view(game_id, owner)}
            finally:
                lock.release()
        return tokens()

    def run_turn(self, game_id, owner, graph_input):
        lock = self.lock_for(game_id)
        if not lock.acquire(blocking=False):
            raise GameError("One moment: your last action is still being answered.", 409)
        try:
            self.graph.invoke(graph_input, self.config(game_id))
        except Exception as exc:
            logs.log_event("ERROR", "model_call_failed", game="mystery", error=type(exc).__name__, detail=str(exc))
            raise GameError(MODEL_TROUBLE, 503)
        finally:
            lock.release()
        return self.view(game_id, owner)

    def search(self, game_id, owner, room):
        check_budget(self.ready_to_play(game_id, owner))
        if room not in case.ROOMS:
            raise GameError("Choose one of the rooms.")
        return self.run_turn(game_id, owner, {"turn": {"action": "search", "room": room}})

    def files(self, game_id, owner, question):
        check_budget(self.ready_to_play(game_id, owner))
        return self.run_turn(game_id, owner, {"turn": {"action": "files", "question": clean_question(question)}})

    def accuse(self, game_id, owner, suspect, weapon):
        self.ready_to_play(game_id, owner)
        if suspect not in case.SUSPECTS or weapon not in case.WEAPONS:
            raise GameError("Choose one suspect and one weapon.")
        return self.run_turn(game_id, owner, {"turn": {"action": "accuse", "suspect": suspect, "weapon": weapon}})

    def confirm(self, game_id, owner, sure):
        self.check_owner(game_id, owner)
        _, status, _ = self.snapshot(game_id)
        if status != "confirming":
            raise GameError("There is no accusation waiting for an answer.", 409)
        return self.run_turn(game_id, owner, Command(resume=sure is True))


_games = None


def get_games():
    global _games
    if _games is None:
        default = Path(__file__).parent / "mystery_games.sqlite"
        _games = Games(setting("MYSTERY_DB", str(default)))
    return _games


def reset_games():
    global _games
    if _games is not None:
        _games.close()
    _games = None
