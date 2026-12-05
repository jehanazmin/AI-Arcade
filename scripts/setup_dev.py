"""Developer build, step 1: set everything up on a fresh clone.

    python scripts/setup_dev.py          (Windows: py scripts\\setup_dev.py)

1. Checks Python 3.11+, Node.js and Docker are installed.
2. Makes one virtual environment per service in .venvs/ and installs its packages.
3. Installs the page's packages (npm ci).
4. Makes .env from .env.example with safe local values and random secrets (only if .env is missing).
   The model starts as the free practice model (LLM_PROVIDER=fake).
5. Starts Postgres, Redis and Mailpit in Docker (docker-compose.dev.yml).
Run it again at any time: it only does what is still missing. Add --skip-docker to leave Docker alone.
"""
import argparse
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SERVICES = ["gateway", "mystery", "kitchen", "quiz"]
WINDOWS = sys.platform == "win32"

LOCAL_VALUES = {
    "LLM_PROVIDER": "fake", "LLM_MODEL": "fake",
    "DATABASE_URL": "postgresql://arcade:{db}@127.0.0.1:15433/arcade",
    "REDIS_URL": "redis://127.0.0.1:6380/0",
    "MAILPIT_HOST": "127.0.0.1", "MAILPIT_PORT": "1025",
    "JWT_SECRET": "{jwt}", "INTERNAL_SECRET": "{internal}", "DEV_DB_PASSWORD": "{db}",
    "TRUSTED_PROXIES": "127.0.0.1", "COOKIE_SECURE": "true",
    "MYSTERY_URL": "http://127.0.0.1:8301", "KITCHEN_URL": "http://127.0.0.1:8302", "QUIZ_URL": "http://127.0.0.1:8303",
    "RECORDER_FILE": "reports/calls.jsonl",
    "CREWAI_DISABLE_TELEMETRY": "true", "CREWAI_TRACING_ENABLED": "false",
}


def step(text):
    print(f"\n== {text}", flush=True)


def run(command, **kwargs):
    print("  $", " ".join(str(c) for c in command), flush=True)
    subprocess.run([str(c) for c in command], check=True, **kwargs)


def check_tools(skip_docker):
    step("Checking tools")
    if sys.version_info < (3, 11):
        sys.exit(f"Python 3.11 or newer is needed; this is {sys.version.split()[0]}.")
    print(f"  Python {sys.version.split()[0]}")
    missing = [tool for tool in ["node", "npm"] + ([] if skip_docker else ["docker"]) if not shutil.which(tool)]
    if missing:
        sys.exit(f"Please install: {', '.join(missing)} (see DEVELOPING.md), then run this again.")


def venv_python(service):
    folder = REPO / ".venvs" / service
    return folder / ("Scripts/python.exe" if WINDOWS else "bin/python")


def make_venvs():
    for service in SERVICES:
        step(f"Python packages for {service}")
        python = venv_python(service)
        if not python.exists():
            run([sys.executable, "-m", "venv", REPO / ".venvs" / service])
        run([python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", REPO / service / "requirements.txt"])


def install_web():
    step("Page packages (npm)")
    npm = "npm.cmd" if WINDOWS else "npm"
    web = REPO / "web"
    run([npm, "ci"] if (web / "package-lock.json").exists() else [npm, "install"], cwd=web)


def make_env():
    step(".env")
    target = REPO / ".env"
    if target.exists():
        print("  .env already exists, left as it is.")
        return
    fills = {"jwt": secrets.token_urlsafe(48), "internal": secrets.token_urlsafe(48), "db": secrets.token_urlsafe(24)}
    lines = []
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        name = line.split("=", 1)[0].strip()
        if line.startswith("#") or "=" not in line or name not in LOCAL_VALUES:
            lines.append(line)
        else:
            lines.append(f"{name}={LOCAL_VALUES[name].format(**fills)}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not WINDOWS:
        os.chmod(target, 0o600)
    print("  Made .env with the practice model and random local secrets. Never commit it.")


def start_docker():
    step("Postgres, Redis and Mailpit in Docker")
    run(["docker", "compose", "-f", REPO / "docker-compose.dev.yml", "--env-file", REPO / ".env", "up", "-d", "--wait"],
        cwd=REPO)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-docker", action="store_true", help="you run Postgres and Redis yourself")
    args = parser.parse_args()
    check_tools(args.skip_docker)
    make_venvs()
    install_web()
    make_env()
    if not args.skip_docker:
        start_docker()
    starter = r"scripts\start_dev.bat" if WINDOWS else "scripts/start_dev.sh"
    print(f"\nSetup done. Start everything with:  {starter}")


if __name__ == "__main__":
    main()
