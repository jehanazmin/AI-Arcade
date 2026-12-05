"""Runs once when docker compose starts: makes random secrets if they do not exist yet.

They live only in the arcade-secrets Docker volume, never in the repository. Each is made once
and kept, so players stay signed in across restarts. `docker compose down -v` deletes them.
"""
import secrets
from pathlib import Path

FOLDER = Path("/run/arcade-secrets")


def write_once(name, value):
    path = FOLDER / name
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        path.write_text(value, encoding="utf-8")
        path.chmod(0o644)  # the Postgres container runs as a different user and must read db_password
        print(f"made {name}")
    return path.read_text(encoding="utf-8").strip()


FOLDER.mkdir(parents=True, exist_ok=True)
write_once("jwt_secret", secrets.token_urlsafe(48))
write_once("internal_secret", secrets.token_urlsafe(48))
password = write_once("db_password", secrets.token_urlsafe(24))
write_once("database_url", f"postgresql://arcade:{password}@postgres:5432/arcade")
print("secrets ready")
