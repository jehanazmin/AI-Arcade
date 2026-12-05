import json
import logging
import time
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
import accounts
import config
import limits
import logs
import mailer
import proxy
import results
import security
from arcade import setting
from db import Base, RefreshToken, SessionLocal, engine

log = logging.getLogger("gateway")

ERROR_CODES = {400: "bad_input", 401: "sign_in_needed", 403: "forbidden", 404: "not_found", 405: "not_allowed",
               409: "taken", 413: "too_large", 422: "bad_input", 429: "too_many", 500: "server_error",
               502: "game_error", 503: "game_offline", 504: "game_slow"}


@asynccontextmanager
async def lifespan(app):
    security.secret()
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="AI Arcade gateway", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def signed_in(request: Request, db=Depends(get_db)):
    player = security.current_player(request, db)
    request.state.player = player.game_id
    return player


def error(message, status, headers=None):
    return JSONResponse({"message": message, "code": ERROR_CODES.get(status, "error")},
                        status_code=status, headers=headers)


SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


@app.middleware("http")
async def private_by_default(request: Request, call_next):
    started = time.time()
    request.state.request_id = logs.new_request_id()
    logs.bind(request_id=request.state.request_id)
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    response.headers["X-Request-ID"] = request.state.request_id
    logs.PLAYER.set(getattr(request.state, "player", ""))
    if response.headers.get("content-type", "").startswith("application/x-ndjson"):
        streamed = response.body_iterator

        async def log_when_finished():
            try:
                async for chunk in streamed:
                    yield chunk
            finally:
                logs.request_done(request, response.status_code, started)

        response.body_iterator = log_when_finished()
        return response
    logs.request_done(request, response.status_code, started)
    return response


@app.exception_handler(accounts.AccountError)
async def account_error(request: Request, exc: accounts.AccountError):
    event = "sign_in_failed" if request.url.path == "/auth/login" else "account_refused"
    logs.log_event("WARNING", event, status=exc.status, code=ERROR_CODES.get(exc.status, "error"))
    return error(exc.message, exc.status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    message = exc.detail if isinstance(exc.detail, str) else "Request refused."
    return error(message, exc.status_code, exc.headers)


@app.exception_handler(RequestValidationError)
async def bad_body(request: Request, exc: RequestValidationError):
    return error("Some fields are missing or too long.", 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logs.log_event("ERROR", "unexpected_error", error=type(exc).__name__)
    return error("Something went wrong. Please try again.", 500)


def cookie_options():
    return {"httponly": True, "secure": setting("COOKIE_SECURE", "true").lower() != "false",
            "samesite": config.COOKIE_SAMESITE, "path": "/"}


def set_session_cookies(response, db, user, refresh=None):
    refresh = refresh or security.make_refresh_token(db, user)
    response.set_cookie(config.ACCESS_COOKIE, security.make_access_token(user),
                        max_age=config.ACCESS_MINUTES * 60, **cookie_options())
    response.set_cookie(config.REFRESH_COOKIE, refresh, max_age=config.REFRESH_DAYS * 86400, **cookie_options())


def clear_session_cookies(response):
    for name in (config.ACCESS_COOKIE, config.REFRESH_COOKIE):
        response.delete_cookie(name, **cookie_options())


class RegisterBody(BaseModel):
    email: str = Field(max_length=320)
    username: str = Field(max_length=64)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class LoginBody(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class ForgotBody(BaseModel):
    email: str = Field(max_length=320)


class ResetBody(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class ChangePasswordBody(BaseModel):
    current_password: str = Field(max_length=1024)
    password: str = Field(max_length=1024)
    password_again: str = Field(max_length=1024)


class ChangeUsernameBody(BaseModel):
    current_password: str = Field(max_length=1024)
    username: str = Field(max_length=64)


class DeleteBody(BaseModel):
    password: str = Field(max_length=1024)


def public(user):
    return {"username": user.username, "game_id": user.game_id}


def send_reset_in_background(email):
    db = SessionLocal()
    try:
        accounts.request_reset(db, email)
    except Exception as exc:
        logs.log_event("ERROR", "reset_mail_failed", error=type(exc).__name__)
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/auth/rules")
def rules():
    return {
        "password_reset": mailer.reset_enabled(),
        "password_min": config.MIN_PASSWORD,
        "password_max": config.MAX_PASSWORD,
        "username": "3 to 20 characters: letters, numbers or underscore",
        "password": [
            f"At least {config.MIN_PASSWORD} characters",
            f"At most {config.MAX_PASSWORD} characters",
            "Not the same as your email or username",
            "Not a common password",
        ],
    }


@app.post("/auth/register", status_code=201)
def register(body: RegisterBody, request: Request, db=Depends(get_db)):
    limits.take("register", limits.client_ip(request))
    user = accounts.register(db, body.email, body.username, body.password, body.password_again)
    logs.log_event("INFO", "account_created", player=user.game_id)
    return {"message": "Account created. You can sign in now.", "player": public(user)}


@app.post("/auth/login")
def login(body: LoginBody, request: Request, response: Response, db=Depends(get_db)):
    limits.take("login", f"{limits.client_ip(request)}|{body.email.strip().lower()}")
    user = accounts.login(db, body.email, body.password)
    set_session_cookies(response, db, user)
    return {"message": "Signed in.", "player": public(user)}


@app.post("/auth/refresh")
def refresh(request: Request, response: Response, db=Depends(get_db)):
    user, new_refresh = security.rotate_refresh_token(db, request.cookies.get(config.REFRESH_COOKIE, ""))
    set_session_cookies(response, db, user, new_refresh)
    return {"message": "Session renewed.", "player": public(user)}


@app.post("/auth/logout")
def logout(request: Request, response: Response, db=Depends(get_db)):
    access = request.cookies.get(config.ACCESS_COOKIE)
    if access:
        try:
            security.revoke_access(db, security.read_token(access))
        except HTTPException:
            pass
    refresh_cookie = request.cookies.get(config.REFRESH_COOKIE)
    if refresh_cookie:
        row = db.get(RefreshToken, security.digest(refresh_cookie))
        if row is not None:
            security.revoke_family(db, row.family)
    clear_session_cookies(response)
    return {"message": "Signed out."}


@app.post("/auth/logout-all")
def logout_all(response: Response, player=Depends(signed_in), db=Depends(get_db)):
    security.revoke_player(db, player.id)
    clear_session_cookies(response)
    return {"message": "Signed out on every device."}


@app.post("/auth/forgot")
def forgot(body: ForgotBody, request: Request, background: BackgroundTasks):
    if not mailer.reset_enabled():
        raise HTTPException(503, "Password reset is off. Ask whoever set up this arcade to add an email account.")
    limits.take("forgot", limits.client_ip(request))
    background.add_task(send_reset_in_background, body.email)
    logs.log_event("INFO", "reset_requested")
    return {"message": accounts.RESET_REPLY}


@app.post("/auth/reset")
def reset(body: ResetBody, db=Depends(get_db)):
    if body.password != body.password_again:
        raise accounts.AccountError("The two passwords do not match.")
    accounts.reset_password(db, body.token, body.password)
    return {"message": "Password changed. Please sign in again."}


@app.get("/me")
def me(player=Depends(signed_in)):
    return {"player": public(player)}


@app.post("/account/password")
def change_password(body: ChangePasswordBody, player=Depends(signed_in), db=Depends(get_db)):
    accounts.change_password(db, player, body.current_password, body.password, body.password_again)
    return {"message": "Password changed."}


@app.post("/account/username")
def change_username(body: ChangeUsernameBody, player=Depends(signed_in), db=Depends(get_db)):
    user = accounts.change_username(db, player, body.current_password, body.username)
    return {"message": "Username changed.", "player": public(user)}


@app.post("/account/delete")
def delete_account(body: DeleteBody, response: Response, player=Depends(signed_in), db=Depends(get_db)):
    accounts.delete_account(db, player, body.password)
    clear_session_cookies(response)
    return {"message": "Your account and its data have been deleted."}


async def read_body(request):
    if request.method != "POST":
        return None
    raw = await request.body()
    if len(raw) > proxy.MAX_BODY_BYTES:
        raise HTTPException(413, "That request is too large.")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        raise HTTPException(400, "The request body must be JSON.")


def record_if_finished(game, player_id, data):
    finished = proxy.finished_result(game, data)
    if finished is None:
        return
    db = SessionLocal()
    try:
        results.record_result(db, player_id, game, **finished)
    finally:
        db.close()


@app.api_route("/games/{game}/{path:path}", methods=["GET", "POST"])
async def play(game: str, path: str, request: Request, player=Depends(signed_in)):
    if not proxy.allowed(game, path):
        raise HTTPException(404, "Not found.")
    limits.take("action" if request.method == "POST" else "view", player.id)
    if request.method == "POST" and proxy.matches(path, proxy.NEW_GAME_PATHS[game]):
        limits.take("new_game", player.id)
    if request.method == "POST" and proxy.matches(path, proxy.MODEL_PATHS[game]):
        limits.take_daily_model_action(player.id)
    body = await read_body(request)
    response, data = await proxy.forward(game, path, request.method, player, body, request.state.request_id)
    if data is not None:
        await run_in_threadpool(record_if_finished, game, player.id, data)
    return response


@app.get("/leaderboard/{game}")
def leaderboard(game: str, player=Depends(signed_in), db=Depends(get_db)):
    if game not in results.GAMES:
        raise HTTPException(404, "Not found.")
    limits.take("board", player.id)
    return results.board(db, game, player.id)


@app.api_route("/leaderboard/{game}", methods=["POST", "PUT", "PATCH", "DELETE"])
@app.api_route("/results", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@app.api_route("/results/{anything:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def no_scores_from_the_page(request: Request, game: str = "", anything: str = ""):
    raise HTTPException(403, "Scores come only from the games themselves.")


@app.get("/health/games")
async def games_health():
    return {"games": await proxy.health()}
