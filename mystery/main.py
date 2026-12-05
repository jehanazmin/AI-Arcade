import json
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
import case
import logs
import time
from arcade import from_gateway, is_fake
import providers

if not is_fake():
    providers.resolve()  # stop at start-up with a clear message if the model settings in .env are wrong
from games import GameError, get_games

ERROR_CODES = {400: "bad_input", 403: "forbidden", 404: "not_found", 409: "not_now", 422: "bad_input",
               500: "server_error", 503: "model_unavailable"}

app = FastAPI(title="Midnight Mansion", docs_url=None, redoc_url=None, openapi_url=None)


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


@app.exception_handler(GameError)
async def game_error(request: Request, exc: GameError):
    return error(exc.message, exc.status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return error(exc.detail if isinstance(exc.detail, str) else "Request refused.", exc.status_code)


@app.exception_handler(RequestValidationError)
async def bad_body(request: Request, exc: RequestValidationError):
    return error("Some fields are missing or too long.", 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logs.log_event("ERROR", "unexpected_error", error=type(exc).__name__)
    return error("Something went wrong in the mansion. Please try again.", 500)


class AskBody(BaseModel):
    suspect: str = Field(max_length=20)
    question: str = Field(max_length=1000)


class SearchBody(BaseModel):
    room: str = Field(max_length=20)


class FilesBody(BaseModel):
    question: str = Field(max_length=1000)


class AccuseBody(BaseModel):
    suspect: str = Field(max_length=20)
    weapon: str = Field(max_length=20)


class ConfirmBody(BaseModel):
    sure: bool


def ndjson(events):
    for event in events:
        yield json.dumps(event) + "\n"


@app.get("/health")
def health():
    return {"status": "ok", "game": "mystery", "practice_model": is_fake()}


@app.get("/case")
def public_case(player: str = Depends(from_gateway)):
    return case.page_view()


@app.post("/games", status_code=201)
def new_game(player: str = Depends(from_gateway)):
    return get_games().new(player)


@app.get("/games/{game_id}")
def get_game(game_id: str, player: str = Depends(from_gateway)):
    return get_games().view(game_id, player)


@app.post("/games/{game_id}/ask")
def ask(game_id: str, body: AskBody, player: str = Depends(from_gateway)):
    events = get_games().ask(game_id, player, body.suspect, body.question)
    return StreamingResponse(ndjson(events), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/games/{game_id}/search")
def search(game_id: str, body: SearchBody, player: str = Depends(from_gateway)):
    return get_games().search(game_id, player, body.room)


@app.post("/games/{game_id}/files")
def files(game_id: str, body: FilesBody, player: str = Depends(from_gateway)):
    return get_games().files(game_id, player, body.question)


@app.post("/games/{game_id}/accuse")
def accuse(game_id: str, body: AccuseBody, player: str = Depends(from_gateway)):
    return get_games().accuse(game_id, player, body.suspect, body.weapon)


@app.post("/games/{game_id}/confirm")
def confirm(game_id: str, body: ConfirmBody, player: str = Depends(from_gateway)):
    return get_games().confirm(game_id, player, body.sure)
