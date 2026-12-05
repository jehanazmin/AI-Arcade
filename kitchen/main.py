from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
import rules
import logs
import time
from arcade import from_gateway, is_fake
import providers

if not is_fake():
    providers.resolve()  # stop at start-up with a clear message if the model settings in .env are wrong
from jobs import KitchenError, get_kitchen

ERROR_CODES = {400: "bad_input", 403: "forbidden", 404: "not_found", 409: "busy", 422: "bad_input",
               500: "server_error"}

app = FastAPI(title="Fridge Wars", docs_url=None, redoc_url=None, openapi_url=None)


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


@app.exception_handler(KitchenError)
async def kitchen_error(request: Request, exc: KitchenError):
    return error(exc.message, exc.status)


@app.exception_handler(rules.BadOrder)
async def bad_order(request: Request, exc: rules.BadOrder):
    logs.log_event("WARNING", "order_rejected", game="kitchen")
    return error(str(exc), 400)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return error(exc.detail if isinstance(exc.detail, str) else "Request refused.", exc.status_code)


@app.exception_handler(RequestValidationError)
async def bad_body(request: Request, exc: RequestValidationError):
    return error("Some fields are missing or too long.", 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    logs.log_event("ERROR", "unexpected_error", error=type(exc).__name__)
    return error("Something went wrong in the kitchen. Please try again.", 500)


class OrderBody(BaseModel):
    ingredients: list[str] = Field(max_length=40)
    allergies: list[str] = Field(default_factory=list, max_length=len(rules.ALLERGENS))
    servings: int = 2


@app.get("/health")
def health():
    return {"status": "ok", "game": "kitchen", "practice_model": is_fake()}


@app.get("/pantry")
def pantry(player: str = Depends(from_gateway)):
    return {"allergens": sorted(rules.ALLERGENS), "max_ingredients": rules.MAX_INGREDIENTS,
            "pass_score": rules.PASS_SCORE, "max_attempts": rules.MAX_ATTEMPTS,
            "min_servings": rules.MIN_SERVINGS, "max_servings": rules.MAX_SERVINGS}


@app.post("/orders", status_code=202)
def new_order(body: OrderBody, player: str = Depends(from_gateway)):
    return get_kitchen().start(player, body.ingredients, body.allergies, body.servings)


@app.get("/orders/{job_id}")
def get_order(job_id: str, player: str = Depends(from_gateway)):
    return get_kitchen().view(job_id, player)
