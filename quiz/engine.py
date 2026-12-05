import asyncio
import difflib
import json
import re
import logging
import threading
import time
import uuid
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ValidationError
import llm
from arcade import is_fake
import guard
import logs
import rules
from models import Answer, HostLine, Question
from quiz_agents.agent import CONTESTANTS, panel, question_writer
from recorder import CALLS

APP = "quiz_showdown"
PANEL_SIZE = 2 + len(CONTESTANTS)
OUT_OF_BUDGET = "This game has used up its AI budget, so it ends here. Your score is safe."
ENGINE_USER = "engine"
MAX_QUESTION_LENGTH = 300
MAX_OPTION_LENGTH = 80
PANEL_TRIES = 2
log = logging.getLogger("uvicorn.error")


class QuizTrouble(RuntimeError):
    pass


def clock():
    return time.time()


def read(value, shape):
    try:
        if isinstance(value, shape):
            return value
        if isinstance(value, dict):
            return shape.model_validate(value)
        if isinstance(value, str):
            text = value.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return shape.model_validate(json.loads(text))
    except (ValidationError, ValueError):
        return None
    return None


async def run_async(agent, state, session=None):
    service, session_id = session or (InMemorySessionService(), None)
    if session_id is None:
        created = await service.create_session(app_name=APP, user_id=ENGINE_USER, state=state)
        session_id = created.id
    runner = Runner(agent=agent, app_name=APP, session_service=service)
    message = types.Content(role="user", parts=[types.Part(text="Begin.")])
    async for _ in runner.run_async(user_id=ENGINE_USER, session_id=session_id, new_message=message):
        pass
    finished = await service.get_session(app_name=APP, user_id=ENGINE_USER, session_id=session_id)
    return dict(finished.state), (service, session_id)


def run_agent(agent, state, session=None):
    return asyncio.run(run_async(agent, state, session))


def fair_question(question):
    options = [" ".join(option.split()) for option in question.options]
    if not question.question.strip() or len(question.question) > MAX_QUESTION_LENGTH:
        return None
    if any(not option or len(option) > MAX_OPTION_LENGTH for option in options):
        return None
    if len({option.lower() for option in options}) != 4:
        return None
    return question.model_copy(update={"question": " ".join(question.question.split()), "options": options})


def count_usage(usage, state, calls, since):
    if usage is None:
        return
    usage["calls"] += calls
    from_state = sum(value for key, value in state.items() if key.startswith(llm.TOKEN_KEY) and isinstance(value, int))
    from_recorder = sum(call["input_tokens"] + call["output_tokens"] for call in CALLS[since:] if call["game"] == "quiz")
    usage["tokens"] += from_state or from_recorder


SAME_QUESTION = 0.8   # how alike two questions may be (0 to 1) before the second counts as a repeat


def plain_words(text):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


def asked_text(asked):
    """Earlier questions of this game, for the writer's prompt."""
    return "\n".join(f"- {question} (answer: {answer})" for question, answer in asked)


def repeats(question, asked):
    """True if this question asks again about something this game already asked: the same correct answer,
    or nearly the same wording (only the options shuffled or changed)."""
    answer = plain_words(question.options[question.correct])
    wording = plain_words(question.question)
    for earlier_question, earlier_answer in asked:
        if answer and answer == plain_words(earlier_answer):
            return True
        if difflib.SequenceMatcher(None, wording, plain_words(earlier_question)).ratio() >= SAME_QUESTION:
            return True
    return False


def write_question(topic, usage=None, asked=None):
    asked = list(asked or [])
    repeated = None
    for attempt in range(rules.QUESTION_TRIES):
        since = len(CALLS)
        try:
            state, _ = run_agent(question_writer(), {"topic": topic, "asked": asked_text(asked)})
        except Exception as exc:
            logs.log_event("WARNING", "question_writer_failed", game="quiz", attempt=attempt + 1, error=type(exc).__name__)
            count_usage(usage, {}, 1, since)
            continue
        count_usage(usage, state, 1, since)
        question = read(state.get("question_writer"), Question)
        question = fair_question(question) if question else None
        if question and asked and not is_fake() and repeats(question, asked):
            # The practice model always writes the same question, so only real models are held to this.
            logs.log_event("WARNING", "question_repeated", game="quiz", attempt=attempt + 1)
            repeated = repeated or question
            continue
        if question:
            return question
        logs.log_event("WARNING", "question_rejected", game="quiz", attempt=attempt + 1)
    if repeated is not None:
        return repeated   # better a repeat than a stuck game; it is logged above
    raise QuizTrouble("The question writer is stuck. Please try again in a moment.")


def question_card(number, question, options):
    lines = [f"Question {number}: {question}"] + [f"{index}) {option}" for index, option in enumerate(options)]
    return "\n".join(lines)


def run_panel(card, usage=None):
    for attempt in range(PANEL_TRIES):
        since = len(CALLS)
        try:
            state, _ = run_agent(panel(), {"quiz_question": card})
        except Exception as exc:
            logs.log_event("WARNING", "panel_failed", game="quiz", attempt=attempt + 1, error=type(exc).__name__)
            count_usage(usage, {}, PANEL_SIZE, since)
            continue
        count_usage(usage, state, PANEL_SIZE, since)
        return state
    raise QuizTrouble("The panel did not answer.")


class Game:
    def __init__(self, topic, players):
        self.id = uuid.uuid4().hex
        self.topic = rules.clean_topic(topic)
        self.players = list(players)
        self.contestants = list(CONTESTANTS)
        self.scores = {name: 0 for name in self.players + self.contestants}
        self.round_number = 0
        self.rounds = []
        self.asked = []     # (question, correct answer) of each round, so the writer never repeats itself
        self.current = None
        self._correct = None
        self.finished = False
        self.usage = {"calls": 0, "tokens": 0}
        self.lock = threading.Lock()

    def next_round(self):
        if self.finished:
            raise rules.BadMove("The game is over. Start a new game to play again.")
        if self.current is not None:
            raise rules.BadMove("Finish this round first.")
        if not guard.within_budget(self.usage["calls"], self.usage["tokens"]):
            logs.log_event("WARNING", "budget_used_up", game="quiz", calls=self.usage["calls"], tokens=self.usage["tokens"])
            self.finished = True
            raise rules.BadMove(OUT_OF_BUDGET)
        written = write_question(self.topic, self.usage, self.asked)
        self.asked.append((written.question, written.options[written.correct]))
        question = rules.shuffled(written)
        self.round_number += 1
        self._correct = question.correct
        self.current = {"number": self.round_number, "question": question.question,
                        "options": question.options, "asked_at": clock(), "answers": {}}
        return self.view()

    def answer(self, player, choice):
        if self.current is None:
            raise rules.BadMove("There is no question open right now.")
        if player not in self.players:
            raise rules.BadMove("Only players in this game can answer.")
        if player in self.current["answers"]:
            raise rules.BadMove("You already answered this question.")
        if isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice <= 3:
            raise rules.BadMove("Pick one of the four answers.")
        if not rules.in_time(self.current["asked_at"], clock()):
            logs.log_event("WARNING", "late_answer", game="quiz")
            self.current["answers"][player] = None
            raise rules.BadMove("Time is up! That answer came too late and scores nothing.")
        self.current["answers"][player] = choice
        return self.view()

    def finish_round(self):
        if self.current is None:
            raise rules.BadMove("There is no question open right now.")
        picks = {player: self.current["answers"].get(player) for player in self.players}
        reasons, host_line, fact_check = {}, "", "unavailable"
        card = question_card(self.current["number"], self.current["question"], self.current["options"])
        try:
            state = run_panel(card, self.usage)
            for name in self.contestants:
                answer = read(state.get(name), Answer)
                picks[name] = answer.choice if answer else None
                reasons[name] = answer.reason if answer else "No answer."
            host = read(state.get("host"), HostLine)
            host_line = host.line if host else ""
            checker = read(state.get("fact_checker"), Answer)
            if checker:
                fact_check = "agrees" if checker.choice == self._correct else "disagrees"
        except QuizTrouble:
            for name in self.contestants:
                picks[name] = None
                reasons[name] = "The contestant's buzzer failed this round."
        self.scores = rules.score(self.scores, self._correct, picks)
        result = {"number": self.current["number"], "question": self.current["question"],
                  "options": self.current["options"], "correct": self._correct, "picks": picks,
                  "reasons": reasons, "host": host_line, "fact_check": fact_check,
                  "points": {name: rules.POINTS if pick == self._correct else 0 for name, pick in picks.items()}}
        self.rounds.append(result)
        self.current = None
        self._correct = None
        if self.round_number >= rules.ROUNDS:
            self.finished = True
        return self.view()

    def view(self):
        current = None
        if self.current is not None:
            left = rules.ANSWER_SECONDS - (clock() - self.current["asked_at"])
            current = {"number": self.current["number"], "question": self.current["question"],
                       "options": self.current["options"], "seconds_left": max(0, round(left)),
                       "answered": sorted(self.current["answers"])}
        ranking = sorted(self.scores.items(), key=lambda pair: pair[1], reverse=True)
        result = None
        if self.finished:
            human = self.players[0]
            right = sum(1 for r in self.rounds if r["picks"].get(human) == r["correct"])
            result = {"outcome": "finished", "points": self.scores[human], "effort": right}
        return {"id": self.id, "topic": self.topic, "status": "finished" if self.finished else "playing",
                "round": self.round_number, "rounds_total": rules.ROUNDS, "answer_seconds": rules.ANSWER_SECONDS,
                "scores": self.scores, "ranking": [{"name": n, "score": s} for n, s in ranking],
                "current": current, "last_round": self.rounds[-1] if self.rounds else None,
                "result": result}


class Games:
    def __init__(self):
        self.games = {}
        self.lock = threading.Lock()

    def new(self, owner, topic):
        game = Game(topic, [owner])
        with self.lock:
            self.games[game.id] = (owner, game)
        return game.view()

    def get(self, game_id, owner):
        with self.lock:
            found = self.games.get(game_id)
        if found is None or found[0] != owner:
            raise LookupError("Game not found.")
        return found[1]

    def act(self, game_id, owner, action, *args):
        game = self.get(game_id, owner)
        if not game.lock.acquire(blocking=False):
            raise rules.BadMove("One moment: the last move is still being processed.")
        try:
            return getattr(game, action)(*args)
        finally:
            game.lock.release()


_games = None


def get_games():
    global _games
    if _games is None:
        _games = Games()
    return _games


def reset_games():
    global _games
    _games = None
