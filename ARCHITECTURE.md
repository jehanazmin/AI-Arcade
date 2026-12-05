# AI Arcade architecture

## The picture

```mermaid
flowchart LR
    B[Browser<br/>Nuxt 4 pages] -- "/api/... + cookie" --> N["Nuxt server :3100<br/>server/api/[...path].ts<br/>allowlist"]
    N -- "allowed paths only" --> G[Gateway<br/>FastAPI :8300<br/>accounts, JWT, limits, leaderboards]
    G <--> P[(PostgreSQL<br/>users, sessions, results)]
    G <--> R[(Redis<br/>rate-limit counters)]
    G -- "x-internal-secret<br/>x-player-id" --> M[Midnight Mansion<br/>LangGraph :8301]
    G --> K[Fridge Wars<br/>CrewAI :8302]
    G --> Q[Quiz Showdown<br/>Google ADK :8303]
    M & K & Q -- "via shared/providers.py" --> L{{"Model provider<br/>OpenAI, Anthropic, Gemini, Ollama, ..."}}
    G -. reset email .-> E[Mailpit / Gmail]
```

Only the Nuxt page is meant to be reached by the browser. The gateway and the games listen on `127.0.0.1`
(or only inside the Docker network), and the games refuse any call without the internal secret.

**Player build:** the same code with three changes. There is no Node, so `player/serve.py` serves the pages
built ahead of time and mounts the gateway under `/api` on one port. The database is SQLite in the player's data
folder. Rate-limit counters are kept in memory (`REDIS_URL=memory://`), which is fine for one process.

## One click, end to end: asking a suspect a question

The player types "Where were you at eleven?" to the cook in Midnight Mansion and clicks **Ask**.

| # | Where | What happens |
|---|---|---|
| 1 | Browser, `useMystery.ts` | `useApi().stream()` sends `POST /api/games/mystery/games/<id>/ask` with `{"suspect":"s3","question":"..."}`. The browser adds the `arcade_access` cookie itself: same origin, `HttpOnly` so no script can read it, `Secure`, `SameSite=Lax` |
| 2 | Nuxt server, `server/api/[...path].ts` | Checks the method (GET or POST only), the path against its allowlist and the body size (16 kB). Copies only the `cookie` header (and sets `content-type`), adds `x-forwarded-for`, and passes the request to the gateway at `NUXT_GATEWAY_URL`. Anything not on the list gets a 404 here and never reaches the gateway |
| 3 | Gateway, `security.current_player` | Reads the cookie, checks the JWT (HS256 signature, expiry, `sub`), then checks the user still exists, the token's `ver` matches the user's `token_version` (bumped on password change and "sign out everywhere"), and its `jti` is not revoked. Otherwise: 401 |
| 4 | Gateway, `main.play` (its middleware has already given the request an ID) | `proxy.allowed` checks the game path. Then the limits, per player: `action` (30 per minute), plus `new_game` (10 per hour) for a new game, plus the daily model budget (300 model moves per day) for a move that calls the model. Over a limit: 429 with `Retry-After` |
| 5 | Gateway, `proxy.forward` | Calls `http://127.0.0.1:8301/games/<id>/ask` with `x-internal-secret`, `x-player-id` (the player's game ID, never their email) and `x-request-id`. Timeout 60 seconds |
| 6 | Midnight Mansion, `from_gateway` | Compares the secret in constant time, then gives the graph the player ID. Another player's game ID gives a 404 |
| 7 | Midnight Mansion, LangGraph | `clean_question` (via `harness/guard.py`) trims and checks the question. The graph resumes from its SQLite checkpoint. The suspect node builds the prompt from the case file (only what this suspect knows) and calls the model through `shared/providers.py`; `guard.validate` checks the reply never names the killer or leaks a secret. Each call is timed, counted in tokens and logged without the prompt |
| 8 | Back up | The reply streams back as NDJSON (one JSON object per line: words as they come, then the updated page view). The gateway passes the stream through and logs the request when it ends. If the game reports a finished case, the gateway records the result for the leaderboard |
| 9 | Nuxt server | Passes the stream and the `retry-after`, `x-request-id` and `cache-control: no-store` headers back, and adds security headers |
| 10 | Browser | Shows the cook's words as they arrive, then updates the notebook and the question counter |

The same request ID appears in every service's log line for this click, so one search finds the whole path.

## Front end to back end connection

**Where the browser asks Nuxt.** Every call in the app goes through `web/app/composables/useApi.ts` to a
relative `/api/...` address, so the browser only ever talks to the page's own origin. `call()` is for normal
JSON replies and `stream()` for the NDJSON replies of the AI moves.

**How Nuxt passes allowed paths to the gateway.** `web/server/api/[...path].ts` is the only server route. It holds
a list of patterns (health, `auth/*`, `account/*`, `me`, the three leaderboards, `games/<mystery|kitchen|quiz>/...`).
Anything else, any method other than GET and POST, any `..`, and any body over 16 kB is refused with 404 or 413.
Allowed requests are sent to the gateway with only the headers it needs.

**How the cookie travels.** On sign-in the gateway answers with two `Set-Cookie` headers: `arcade_access` (15
minutes) and `arcade_refresh` (7 days). Nuxt passes each `Set-Cookie` back
unchanged, so the browser stores them for the page's own address. From then on the browser sends them with every
`/api` call; Nuxt copies the `cookie` header to the gateway. The page's JavaScript never sees a token. When the
access token runs out, `useApi` gets a 401, calls `/api/auth/refresh` once (the refresh token is rotated: the old
one stops working, and reusing it signs that whole session family out), then repeats the request.

**How the gateway checks the JWT and the rate limit.** See steps 3 and 4 above. Sign-in, sign-up and forgot
password are limited by IP address (taken from `X-Forwarded-For` only when the request comes from a trusted proxy,
`TRUSTED_PROXIES`); game moves are limited per player. Counters live in Redis so every gateway worker shares them.

**How it forwards the player to the right game.** The first part of the path picks the game from `SERVICES`
(`MYSTERY_URL`, `KITCHEN_URL`, `QUIZ_URL`); the rest must match that game's `ALLOWED_PATHS`. The gateway sends the
player's game ID, never the email or the token, and the internal secret.

**What comes back.** The game's JSON or NDJSON, passed through with `cache-control: no-store`. Game replies hold
only what the page shows: the quiz answer arrives only at the reveal; the killer only after a winning accusation.

### When something goes wrong

| What happened | Status | Where it is decided | What the player sees |
|---|---|---|---|
| Not signed in, or the session was revoked | 401 | Gateway | `useApi` tries one refresh; if that fails, the login page, then back to the same page after signing in |
| A limit hit (too many moves, sign-ins, new games, or the daily budget) | 429 + `Retry-After` | Gateway | "Too many tries. Try again in N seconds." The game screen keeps its state |
| The model is slow | Game: 30 s per model call. Gateway: 60 s per request (504) | Game first, then gateway | Usually the game's own safe reply in character (see `HARNESS.md`). If the whole request takes over 60 seconds: "The game took too long to answer. Please try again." |
| The model answers something unsafe or broken | (200) | Game, `guard.validate` | A safe fallback reply; the bad text is never shown. Fridge Wars refuses the dish after its redos run out |
| The game is not running | 503 | Gateway | "This game is not running right now. Please try again later." The home page shows the game as offline (`/api/health/games`) |
| The game crashed or sent something unreadable | 502 | Gateway | "The game sent back something unreadable. Please try again." The details go to the log with the request ID, not to the browser |
| A path that is not allowed | 404 | Nuxt or gateway | "Not found." |
| Password reset is off (Player build with no email) | 503 | Gateway | The login page says "Password reset is off" instead of the link |

## Endpoints

### Through the page (browser to `/api/...`, Nuxt to the gateway)

| Method | Path | Sign-in | Limit | What it does |
|---|---|---|---|---|
| GET | `/api/health` | no | | Gateway is up |
| GET | `/api/health/games` | no | | Which games are up |
| GET | `/api/auth/rules` | no | | Password and username rules; whether password reset is on |
| POST | `/api/auth/register` | no | 5 per hour per IP | `email`, `username`, `password`, `password_again` |
| POST | `/api/auth/login` | no | 5 per 15 min per IP | `email`, `password`; sets the cookies |
| POST | `/api/auth/refresh` | refresh cookie | | New pair of cookies (rotation) |
| POST | `/api/auth/logout` | cookie if any | | Ends this session and clears the cookies |
| POST | `/api/auth/logout-all` | yes | | Ends every session (bumps `token_version`) |
| POST | `/api/auth/forgot` | no | 3 per hour per IP | `email`; the same answer whether or not the email exists |
| POST | `/api/auth/reset` | no | | `token`, `password`, `password_again`; the link works once, 30 minutes |
| GET | `/api/me` | yes | | Username and game ID |
| POST | `/api/account/password` | yes | | `current_password`, `password`, `password_again`; signs out other sessions |
| POST | `/api/account/username` | yes | | `current_password`, `username` |
| POST | `/api/account/delete` | yes | | `password`; deletes the account and its results |
| GET | `/api/leaderboard/{mystery,kitchen,quiz}` | yes | 60 per min | Top players, your row, the ranking rule. Scores cannot be posted |
| GET | `/api/games/mystery/case` | yes | view | Suspects, rooms, weapons (no secrets) |
| POST | `/api/games/mystery/games` | yes | new game | New case |
| GET | `/api/games/mystery/games/{id}` | yes | view | The page view of a case |
| POST | `/api/games/mystery/games/{id}/ask` | yes | model | `suspect`, `question`; streamed |
| POST | `/api/games/mystery/games/{id}/search` | yes | model | `room` |
| POST | `/api/games/mystery/games/{id}/files` | yes | model | `question` about the case files |
| POST | `/api/games/mystery/games/{id}/accuse` | yes | action | `suspect`, `weapon`; asks to confirm |
| POST | `/api/games/mystery/games/{id}/confirm` | yes | action | `sure`; ends the case |
| GET | `/api/games/kitchen/pantry` | yes | view | Ingredients and allergens to pick from |
| POST | `/api/games/kitchen/orders` | yes | new game + model | `ingredients`, `allergies`, `servings`; starts the crew (202) |
| GET | `/api/games/kitchen/orders/{id}` | yes | view | Progress, then the dish or the refusal |
| GET | `/api/games/quiz/topics` | yes | view | Suggested topics |
| POST | `/api/games/quiz/games` | yes | new game | `topic` |
| GET | `/api/games/quiz/games/{id}` | yes | view | Scoreboard and the open question (never its answer) |
| POST | `/api/games/quiz/games/{id}/next` | yes | model | Next question, with the server's deadline |
| POST | `/api/games/quiz/games/{id}/answer` | yes | action | `choice` 0 to 3 |
| POST | `/api/games/quiz/games/{id}/finish` | yes | model | Reveal: the panel, the fact checker, the points |

"view" is 120 per minute, "action" 30 per minute, "new game" 10 per hour, and "model" also counts against the 300
model moves a day. All per player.

### Inside (gateway to game only)

Each game also has `GET /health`. Its other routes are the same as above without `/api/games/<game>`, and every one
needs the `x-internal-secret` and `x-player-id` headers.

## Where things are kept

| Data | Developer build | Player build |
|---|---|---|
| Accounts, sessions, results | PostgreSQL | SQLite file in the data folder |
| Rate-limit counters | Redis | Memory |
| Mystery game state | SQLite checkpoints (`MYSTERY_DB`) | SQLite file in the data folder |
| Fridge Wars and Quiz games in progress | Memory of their service | Memory of their service |
| Secrets | `.env` | `secrets.json` in the data folder, made on first run |
| Model settings | `.env` | `settings.json` in the data folder |
| Logs | `logs/` (JSON lines, no secrets or prompts) | `logs/` in the data folder |
