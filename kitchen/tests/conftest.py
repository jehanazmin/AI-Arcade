import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "harness"), str(ROOT / "kitchen")]

os.environ["SERVICE_NAME"] = "kitchen"
os.environ["LOG_DIR"] = tempfile.mkdtemp()
os.environ["TRACE_DIR"] = tempfile.mkdtemp()
os.environ["LANGFUSE_HOST"] = ""
os.environ["LANGFUSE_BASE_URL"] = ""
os.environ["LLM_PROVIDER"] = "fake"
os.environ["LLM_MODEL"] = "fake"
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
os.environ["PANTRY_SHORTCUT"] = "false"

import pytest

PLAYER = "AR-PLAYER01"
OTHER_PLAYER = "AR-PLAYER02"
HEADERS = {"x-internal-secret": os.environ["INTERNAL_SECRET"], "x-player-id": PLAYER}
STANDARD_FRIDGE = ["rice", "eggs", "carrot", "spring onion", "soy sauce"]


@pytest.fixture
def kitchen():
    from jobs import Kitchen
    return Kitchen()


@pytest.fixture
def client():
    import jobs
    from fastapi.testclient import TestClient
    import main
    jobs.reset_kitchen()
    with TestClient(main.app) as test_client:
        yield test_client
    jobs.reset_kitchen()


def make_dish(title="Garden Omelette", ingredients=("2 tomatoes", "1 onion"), tip="Serve with a green salad."):
    from models import Nutrition, Recipe
    return {"recipe": Recipe(title=title, ingredients=list(ingredients), steps=["Chop.", "Cook.", "Serve."]),
            "nutrition": Nutrition(calories_per_serving=350, tip=tip)}


def make_verdict(score, improvement="Season it more boldly."):
    from models import Verdict
    return Verdict(score=score, comment=f"I give it {score}.", improvement=improvement)


@pytest.fixture
def scripted_crew(monkeypatch):
    import crew
    from models import PantryReport
    script = {"usable": None, "dishes": [], "scores": [], "cook_calls": [], "judge_calls": []}

    def inspect_pantry(ingredients):
        usable = script["usable"] if script["usable"] is not None else list(ingredients)
        return PantryReport(usable=usable, rejected=[])

    def cook(ingredients, allergies, servings, feedback):
        script["cook_calls"].append({"ingredients": ingredients, "allergies": allergies, "feedback": feedback})
        dishes = script["dishes"] or [make_dish()]
        return dishes[min(len(script["cook_calls"]), len(dishes)) - 1]

    def judge(*args, **kwargs):
        script["judge_calls"].append({"args": args, "kwargs": kwargs})
        scores = script["scores"] or [8]
        return make_verdict(scores[min(len(script["judge_calls"]), len(scores)) - 1])

    monkeypatch.setattr(crew, "inspect_pantry", inspect_pantry)
    monkeypatch.setattr(crew, "cook", cook)
    monkeypatch.setattr(crew, "judge", judge)
    return script
