import re
import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from arcade import setting

SERVICES = {
    "mystery": setting("MYSTERY_URL", "http://127.0.0.1:8301"),
    "kitchen": setting("KITCHEN_URL", "http://127.0.0.1:8302"),
    "quiz": setting("QUIZ_URL", "http://127.0.0.1:8303"),
}
INTERNAL_SECRET = setting("INTERNAL_SECRET")
TIMEOUT_SECONDS = 60
HEALTH_TIMEOUT_SECONDS = 2
MAX_BODY_BYTES = 16_000

ALLOWED_PATHS = {
    "mystery": ["case", "games", "games/{id}", "games/{id}/ask", "games/{id}/search", "games/{id}/files",
                "games/{id}/accuse", "games/{id}/confirm"],
    "kitchen": ["pantry", "orders", "orders/{id}"],
    "quiz": ["topics", "games", "games/{id}", "games/{id}/next", "games/{id}/answer", "games/{id}/finish"],
}
NEW_GAME_PATHS = {"mystery": ["games"], "kitchen": ["orders"], "quiz": ["games"]}
MODEL_PATHS = {
    "mystery": ["games/{id}/ask", "games/{id}/search", "games/{id}/files"],
    "kitchen": ["orders"],
    "quiz": ["games/{id}/next", "games/{id}/finish"],
}
ID_PATTERN = r"[A-Za-z0-9]{1,64}"
OFFLINE = "This game is not running right now. Please try again later."
TOO_SLOW = "The game took too long to answer. Please try again."
UNREADABLE = "The game sent back something unreadable. Please try again."

TRANSPORT = None


def pattern(template):
    return re.compile(re.escape(template).replace(re.escape("{id}"), ID_PATTERN))


def matches(path, templates):
    return any(pattern(template).fullmatch(path) for template in templates)


def allowed(game, path):
    return game in ALLOWED_PATHS and matches(path, ALLOWED_PATHS[game])


def make_client(timeout=TIMEOUT_SECONDS):
    return httpx.AsyncClient(transport=TRANSPORT, timeout=timeout)


def service_headers(player, request_id):
    return {"x-internal-secret": INTERNAL_SECRET, "x-player-id": player.game_id, "x-request-id": request_id}


def error_reply(status, data):
    message = data.get("message") if isinstance(data, dict) else None
    code = data.get("code") if isinstance(data, dict) else None
    return JSONResponse({"message": message if isinstance(message, str) else "The game refused that move.",
                         "code": code if isinstance(code, str) else "game_error"}, status_code=status)


async def forward(game, path, method, player, body, request_id=""):
    if not allowed(game, path):
        raise HTTPException(404, "Not found.")
    client = make_client()
    try:
        request = client.build_request(method, f"{SERVICES[game]}/{path}", headers=service_headers(player, request_id),
                                       json=body if method == "POST" else None)
        response = await client.send(request, stream=True)
    except httpx.TimeoutException:
        await client.aclose()
        raise HTTPException(504, TOO_SLOW)
    except httpx.TransportError:
        await client.aclose()
        raise HTTPException(503, OFFLINE)

    if response.status_code == 200 and response.headers.get("content-type", "").startswith("application/x-ndjson"):
        async def relay():
            try:
                if response.is_stream_consumed:
                    yield response.content
                else:
                    async for chunk in response.aiter_raw():
                        yield chunk
            finally:
                await response.aclose()
                await client.aclose()
        return StreamingResponse(relay(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}), None

    try:
        await response.aread()
    except httpx.TimeoutException:
        raise HTTPException(504, TOO_SLOW)
    finally:
        await response.aclose()
        await client.aclose()
    try:
        data = response.json()
    except ValueError:
        raise HTTPException(502, UNREADABLE)
    if response.status_code >= 400:
        return error_reply(response.status_code, data), None
    return JSONResponse(data, status_code=response.status_code), data


async def health():
    states = {}
    async with make_client(HEALTH_TIMEOUT_SECONDS) as client:
        for game, address in SERVICES.items():
            try:
                reply = await client.get(f"{address}/health")
                states[game] = "up" if reply.status_code == 200 else "down"
            except httpx.HTTPError:
                states[game] = "down"
    return states


def finished_result(game, data):
    if not isinstance(data, dict) or not isinstance(data.get("id"), str):
        return None
    result = data.get("result")
    if game == "kitchen":
        if data.get("status") not in ("served", "refused") or not isinstance(result, dict):
            return None
        result = result.get("result")
    if not isinstance(result, dict):
        return None
    outcome, points, effort = result.get("outcome"), result.get("points"), result.get("effort")
    if not isinstance(outcome, str) or not isinstance(points, int) or not isinstance(effort, int):
        return None
    return {"game_ref": f"{game}:{data['id']}", "outcome": outcome[:10],
            "points": max(0, min(points, 10_000)), "effort": max(0, min(effort, 10_000))}
