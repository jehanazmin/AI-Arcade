import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "harness"), str(ROOT / "mystery")]

os.environ["SERVICE_NAME"] = "mystery"
os.environ["LOG_DIR"] = tempfile.mkdtemp()
os.environ["TRACE_DIR"] = tempfile.mkdtemp()
os.environ["LANGFUSE_HOST"] = ""
os.environ["LANGFUSE_BASE_URL"] = ""
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MODEL"] = "fake"
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"

import pytest

PLAYER = "AR-PLAYER01"
OTHER_PLAYER = "AR-PLAYER02"
HEADERS = {"x-internal-secret": os.environ["INTERNAL_SECRET"], "x-player-id": PLAYER}
SOLUTION = json.loads((ROOT / "mystery" / "data" / "solution.json").read_text(encoding="utf-8"))
WRONG_SUSPECT = "s2"
WRONG_WEAPON = "w3"


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "mystery_test.sqlite")


@pytest.fixture
def games(db_path):
    from games import Games
    store = Games(db_path)
    yield store
    store.close()


@pytest.fixture
def client(db_path, monkeypatch):
    import games as games_module
    from fastapi.testclient import TestClient
    import main
    monkeypatch.setenv("MYSTERY_DB", db_path)
    games_module.reset_games()
    with TestClient(main.app) as test_client:
        yield test_client
    games_module.reset_games()


@pytest.fixture
def prompts(monkeypatch):
    import llm
    seen = []
    real_ask = llm.ask

    def spy(step, system, user):
        seen.append({"step": step, "system": system, "user": user})
        return real_ask(step, system, user)

    monkeypatch.setattr(llm, "ask", spy)
    return seen


def play_ask(games, game_id, suspect, question, owner=PLAYER):
    events = list(games.ask(game_id, owner, suspect, question))
    assert events[-1]["type"] == "done", events[-1]
    return events
