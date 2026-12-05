from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt
from starlette.exceptions import HTTPException as StarletteHTTPException
import rules
import logs
import time
from arcade import from_gateway, is_fake
import providers

if not is_fake():
    providers.resolve()  # stop at start-up with a clear message if the model settings in .env are wrong
from engine import QuizTrouble, get_games

ERROR_CODES = {400: "bad_input", 403: "forbidden", 404: "not_found", 409: "not_now", 422: "bad_input",
               500: "server_error", 503: "model_unavailable"}

app = FastAPI(title="Quiz Showdown", docs_url=None, redoc_url=None, openapi_url=None)


def error(message, status):
    return JSONResponse({"message": message, "code": ERROR_CODES.get(status, "error")}, status_code=status)


@app.middleware("http")
async def private_by_default(request: Request, call_next):
    started = time.time()
    logs.bind_request(request)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    logs.request_done(request, response.status_code, started)
    return response


@app.exception_handler(rules.BadMove)
async def bad_move(request: Request, exc: rules.BadMove):
    return error(str(exc), 400)


@app.exception_handler(QuizTrouble)
async def quiz_trouble(request: Request, exc: QuizTrouble):
    return error(str(exc), 503)


@app.exception_handler(LookupError)
async def not_found(request: Request, exc: LookupError):
    return error("Game not found.", 404)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return error(exc.detail if isinstance(exc.detail, str) else "Request refused.", exc.status_code)


@app.exception_handler(RequestValidationError)
async def bad_body(request: Request, exc: RequestValidationError):
    return error("Some fields are missing or too long.", 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logs.log_event("ERROR", "unexpected_error", error=type(exc).__name__)
    return error("Something went wrong at the quiz show. Please try again.", 500)


class NewGameBody(BaseModel):
    topic: str = Field(max_length=60)


class AnswerBody(BaseModel):
    choice: StrictInt


@app.get("/health")
def health():
    return {"status": "ok", "game": "quiz", "practice_model": is_fake()}


@app.get("/topics")
def topics(player: str = Depends(from_gateway)):
    return {"topics": rules.TOPICS, "rounds": rules.ROUNDS, "answer_seconds": rules.ANSWER_SECONDS,
            "points": rules.POINTS}


@app.post("/games", status_code=201)
def new_game(body: NewGameBody, player: str = Depends(from_gateway)):
    return get_games().new(player, body.topic)


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return get_games().get(game_id, player).view()


@app.post("/games/{game_id}/next")
def next_round(game_id: str, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, "next_round")


@app.post("/games/{game_id}/answer")
def answer(game_id: str, body: AnswerBody, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, "answer", player, body.choice)


@app.post("/games/{game_id}/finish")
def finish_round(game_id: str, player: str = Depends(from_gateway)):
    return get_games().act(game_id, player, "finish_round")
