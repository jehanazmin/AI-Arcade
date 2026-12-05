import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "harness"), str(ROOT / "quiz")]

os.environ["SERVICE_NAME"] = "quiz"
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
FAKE_CORRECT = 2
PANEL_AGENTS = {"fact_checker", "host", "rookie", "professor", "joker"}
CONTESTANTS = {"rookie", "professor", "joker"}


@pytest.fixture(autouse=True)
def fresh_seen():
    import llm
    llm.SEEN.clear()
    yield


@pytest.fixture
def no_shuffle(monkeypatch):
    import rules
    monkeypatch.setattr(rules, "shuffled", lambda question: question)


@pytest.fixture
def frozen_clock(monkeypatch):
    import engine
    moment = [1_800_000_000.0]
    monkeypatch.setattr(engine, "clock", lambda: moment[0])
    return moment


@pytest.fixture
def client():
    import engine
    from fastapi.testclient import TestClient
    import main
    engine.reset_games()
    with TestClient(main.app) as test_client:
        yield test_client
    engine.reset_games()
