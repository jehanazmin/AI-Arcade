import re
from pydantic import ValidationError

MAX_INPUT = 200
MIN_INPUT = 2
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
MARKERS = re.compile(r"<<<|>>>")
MAX_STEPS = 40
MAX_TOKENS_PER_GAME = 40000
MODEL_TIMEOUT_SECONDS = 30
MAX_REPLY_CHARACTERS = 800
SAFE_FALLBACKS = {"mystery": "unclear", "kitchen": None, "quiz": None}
SCORE_REQUESTS = re.compile(
    r"\b\d{1,2}\s*(?:/|out of)\s*10\b|\bten out of ten\b|\bfull marks\b|\bperfect score\b|\btop marks\b"
    r"|\bscore\b|\brating\b|\brate (?:it|this|me)\b|\bjudges?\b|\bcritics?\b",
    re.IGNORECASE)


class BadInput(ValueError):
    pass


def clean_input(text, limit=MAX_INPUT):
    text = CONTROL_CHARACTERS.sub(" ", str(text or ""))
    text = MARKERS.sub(" ", text)
    text = " ".join(text.split())[:limit].strip()
    if len(text) < MIN_INPUT:
        raise BadInput("Please type a little more.")
    return text


def validate(reply, shape, game):
    try:
        if shape is str:
            if not isinstance(reply, str):
                raise TypeError("reply is not text")
            text = " ".join(CONTROL_CHARACTERS.sub(" ", reply).split())
            if not text:
                raise ValueError("empty reply")
            return text[:MAX_REPLY_CHARACTERS]
        if isinstance(reply, shape):
            return reply
        if isinstance(reply, dict):
            return shape.model_validate(reply)
        return shape.model_validate_json(reply)
    except (ValidationError, ValueError, TypeError):
        return SAFE_FALLBACKS.get(game)


def within_budget(steps, tokens):
    return steps < MAX_STEPS and tokens < MAX_TOKENS_PER_GAME


def never_in(prompt, secrets):
    for secret in secrets:
        if secret and secret in prompt:
            raise AssertionError(f"A secret leaked into a prompt: {secret[:24]!r}")


def scrub_score_requests(text):
    return SCORE_REQUESTS.sub("[removed]", text)
