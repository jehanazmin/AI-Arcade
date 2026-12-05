import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "quiz")]
os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("INTERNAL_SECRET", "x" * 32)

import google.adk
import engine
import llm
from models import Question
from quiz_agents import agent as quiz_agent


def rookie_saw():
    texts = [seen["text"] for seen in llm.SEEN if seen["agent"] == "rookie"]
    return texts[0] if texts else "(the rookie was never called)"


print("google-adk version:", google.adk.__version__)
writer_state, writer_session = engine.run_agent(quiz_agent.question_writer(), {"topic": "Space"})

llm.SEEN.clear()
engine.run_agent(quiz_agent.panel(source="question_writer"), {}, session=writer_session)
print("\n===== LEAK: contestants read the question from the writer's session =====")
print(rookie_saw())

llm.SEEN.clear()
question = engine.read(writer_state["question_writer"], Question)
engine.run_agent(quiz_agent.panel(), {"quiz_question": engine.question_card(1, question.question, question.options)})
print("\n===== FIXED: code strips the key and the panel gets a fresh session =====")
print(rookie_saw())
