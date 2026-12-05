import random
import re

ROUNDS = 5
ANSWER_SECONDS = 30
GRACE_SECONDS = 2
POINTS = 10
QUESTION_TRIES = 3
TOPIC_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 &'\-]{1,39}")
TOPICS = ["Space", "World geography", "Animals", "Food and cooking", "Science", "History", "Sports", "Music"]


class BadMove(ValueError):
    pass


def clean_topic(topic):
    text = " ".join(str(topic or "").split())
    if not TOPIC_PATTERN.fullmatch(text):
        raise BadMove("Pick a topic of 2 to 40 characters: letters, numbers, spaces, &, ' or -.")
    return text


def shuffled(question):
    order = list(range(len(question.options)))
    random.shuffle(order)
    return question.model_copy(update={"options": [question.options[i] for i in order],
                                       "correct": order.index(question.correct)})


def in_time(asked_at, now):
    return 0 <= now - asked_at <= ANSWER_SECONDS + GRACE_SECONDS


def score(scores, correct, choices):
    new_scores = dict(scores)
    for player, choice in choices.items():
        if choice is not None and not isinstance(choice, bool) and choice == correct:
            new_scores[player] = new_scores.get(player, 0) + POINTS
    return new_scores
