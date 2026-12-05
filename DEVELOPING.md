# Developing AI Arcade

This is the **Developer build**: clone the repository, run one setup script, then one start script.
(Players use the installers on the Releases page instead; see [README.md](README.md).)

## What you need first

| Tool | Version | Check with |
|---|---|---|
| Python | 3.11 or newer (3.12 recommended) | `python --version` |
| Node.js | current LTS | `node --version` |
| Docker | Docker Desktop on Windows or macOS, Docker Engine on Linux, running | `docker info` |
| Git | any | `git --version` |

## Set up (once)

```bash
git clone https://github.com/<owner>/<repo>.git
cd <repo>
python scripts/setup_dev.py          # Windows: py scripts\setup_dev.py
```

The setup script:
1. Checks the tools above.
2. Makes one virtual environment per service in `.venvs/` (gateway, mystery, kitchen, quiz), because the three
   AI frameworks need different package versions, and installs each `requirements.txt`.
3. Runs `npm ci` in `web/`.
4. Makes `.env` from `.env.example` with local values and **random** secrets, and the free **practice model**
   (`LLM_PROVIDER=fake`). It never overwrites an existing `.env`.
5. Starts Postgres (port 15433), Redis (6380) and Mailpit (1025, web page on 8025) with
   `docker-compose.dev.yml`, on `127.0.0.1` only.

Run it again any time; it only does what is missing. If you already run your own Postgres and Redis, add
`--skip-docker` and point `DATABASE_URL` and `REDIS_URL` in `.env` at them.

**Using conda instead of `.venvs`:** make the environments `arcade-gateway`, `arcade-mystery`, `arcade-kitchen`
and `arcade-quiz` (Python 3.12), and run `python -m pip install -r <service>/requirements.txt` in each. The start
script uses them when there is no `.venvs` folder.

## Use a real model

The practice model costs nothing and gives the same answers every time, which is what the tests and evals use.
To play with a real model, edit `.env`:

```ini
LLM_PROVIDER=openai          # or anthropic, gemini, mistral, groq, deepseek, openrouter, ollama, openai_compatible
LLM_MODEL=gpt-6-luna         # the provider's own model name
LLM_API_KEY=...              # never commit this
LLM_BASE_URL=                # only for ollama (optional) and openai_compatible (required)
PRICE_INPUT_PER_M=0.10       # the model's prices, for the cost report
PRICE_OUTPUT_PER_M=0.50
```

Restart the services. A wrong setting stops the game at start-up with a plain message.
`shared/providers.py` turns these four settings into each framework's own model object.

## Start

| | Windows | Linux / macOS |
|---|---|---|
| Start | `scripts\start_dev.bat` | `scripts/start_dev.sh` |
| Stop | `scripts\stop_dev.bat` | `scripts/stop_dev.sh` |

The start script starts the Docker helpers if Postgres is not already on port 15433, then:

| Service | Address | Notes |
|---|---|---|
| Midnight Mansion | http://127.0.0.1:8301 | LangGraph; only the gateway may call it |
| Fridge Wars | http://127.0.0.1:8302 | CrewAI |
| Quiz Showdown | http://127.0.0.1:8303 | Google ADK |
| Gateway | http://127.0.0.1:8300 | Accounts, sign-in, limits, leaderboards |
| **The arcade** | **http://localhost:3100** | Nuxt 4 dev server; open this one |
| Mailpit | http://localhost:8025 | Read password-reset emails |

On Windows each service gets its own window (close a window to stop that service). On Linux and macOS they
run in the background and log to `logs/<name>.dev.log`.

`scripts/start_dev.bat` also starts Caddy if it is on your PATH, for the HTTPS front door at
`https://arcade.localhost` (see [SECURITY.md](SECURITY.md)).

### The whole system in Docker instead

```bash
docker compose up --build            # then http://localhost:3100
docker compose down                  # stop; add -v to delete all data and secrets too
```

Uses the practice model unless `.env` sets a real one. Only the page is published; everything else is inside the
Docker network.

## Test

Run each service's tests in its own environment (Windows: `.venvs\gateway\Scripts\python`; conda: activate the
environment and use `python`):

```bash
.venvs/gateway/bin/python -m pytest gateway/tests shared/tests harness/tests evals/tests
.venvs/mystery/bin/python -m pytest mystery/tests
.venvs/kitchen/bin/python -m pytest kitchen/tests
.venvs/quiz/bin/python   -m pytest quiz/tests
```

**Eval harness** (the games must be running):

```bash
.venvs/gateway/bin/python evals/run.py --model fake        # free; the gate used in CI
.venvs/gateway/bin/python evals/run.py --model real        # uses your key: costs a little
```

Safety cases (a leaked secret, a missed allergy) fail the run. Results go to `evals/results/`.

**Cost and speed report** (the games must be running, with `RECORDER_FILE=reports/calls.jsonl` in `.env`):

```bash
.venvs/gateway/bin/python report.py --runs 20 --yes
```

**Other checks:** `scripts/smoke_gateway.py` (all three games through the gateway),
`scripts/harness_attacks.py` (attacks from `HARNESS.md`), `scripts/https_check.py` and
`scripts/response_scan.py` (private traffic).

## Build the Player build

The installers are built by GitHub Actions when you push a version tag:

```bash
git tag v1.2.0
git push origin v1.2.0
```

`.github/workflows/release.yml` runs the evals first (a failing safety case blocks the release), then builds the
Windows installer on Windows and the AppImage on Linux with `player/build.py`, and attaches both to a GitHub
Release. To build one on your own machine: `python player/build.py --version 1.2.0` (Windows needs Inno Setup 6;
add `--no-package` to only assemble `build/stage`).

To try the launcher from the repository without building: `cd web && npx nuxi generate`, then
`python player/launcher.py` from the gateway environment. It uses each service's own environment.

## Folder map

```
gateway/        FastAPI: accounts, JWT sessions, rate limits, leaderboards, the door to the games
mystery/        Midnight Mansion (LangChain + LangGraph); data/ holds the case and the case files
kitchen/        Fridge Wars (CrewAI Flow and crew)
quiz/           Quiz Showdown (Google ADK agents and workflow)
shared/         Code all services use: settings, providers (model choice), logs, traces, recorder, fake model
harness/        guard.py: input cleaning, output checks, budgets (see HARNESS.md)
web/            Nuxt 4 app: app/ (pages, components, composables), server/ (the /api door, security headers)
evals/          Eval cases, graders and runner
report.py       Cost and speed report
player/         Player build: launcher, page server, build script, installer files, icon
scripts/        Setup, start and stop, and test helpers
docker/         Dockerfiles; docker-compose.yml (whole system), docker-compose.dev.yml (helpers only)
.github/        CI and release workflows
```

## Add a game

1. **Service.** Make `<game>/` with `main.py` (a FastAPI app with `/health`, every other route taking
   `player: str = Depends(from_gateway)`, and a game id in its replies), `requirements.txt`, `llm.py` using
   `shared/providers.py`, and `tests/`. Pass every model input and output through `harness/guard.py`. Never put the
   answer or any secret in a reply.
2. **Gateway.** In `gateway/proxy.py` add it to `SERVICES` (with a `<GAME>_URL` setting), `ALLOWED_PATHS`,
   `NEW_GAME_PATHS` and `MODEL_PATHS`, and teach `finished_result` its finished state. In `gateway/results.py`
   add its `RANKING` and `WIN`.
3. **Page.** Add it to `GAMES` in `web/app/composables/useGames.ts`, add `web/app/pages/games/<game>/index.vue`
   with its own look (original art only), and add its name to the game and leaderboard patterns in
   `web/server/api/[...path].ts`.
4. **Evals.** Add `evals/cases/<game>.json` (with safety cases) and a player in `evals/players.py`.
5. **Running it.** Add it to `docker-compose.yml`, `scripts/start_dev.*`, `scripts/setup_dev.py`, `GAMES` in
   `player/launcher.py`, `SERVICES` in `player/build.py`, the CI test matrix, and `arcade.json`.
6. Update the endpoint list in [ARCHITECTURE.md](ARCHITECTURE.md).

## Working together

**How to join:** fork the repository and open a pull request, or ask the owner to add you as a collaborator.

**Rules:**
- Work on a branch (`git switch -c fix/quiz-timer`). **Never push straight to `main`.**
- Before every pull request, run all the tests and `evals/run.py --model fake`. CI runs them again and a red
  check blocks the merge.
- **Never commit `.env`** or any key. If a key is ever committed, revoke it at the provider at once; deleting the
  commit is not enough. Check with `git log -p | findstr sk-` (Windows) or `git log -p | grep sk-`.
- Never log passwords, tokens, keys or full prompts (see [PRODUCTION.md](PRODUCTION.md)).
- Keep the handout's function names and file structure; add, don't rename.
- Original characters and art only.
