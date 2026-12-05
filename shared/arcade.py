import hmac
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Header, HTTPException

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "harness") not in sys.path:
    sys.path.append(str(PROJECT_ROOT / "harness"))

PROJECT_ENV = PROJECT_ROOT / ".env"
load_dotenv(PROJECT_ENV if PROJECT_ENV.exists() else None)

DEFAULTS = {"LLM_PROVIDER": "fake", "LLM_MODEL": "fake", "LLM_API_KEY": "", "LLM_BASE_URL": ""}


def setting(name, default=None):
    value = os.environ.get(name, "").strip()
    if value:
        return value
    secret_file = os.environ.get(f"{name}_FILE", "").strip()
    if secret_file and Path(secret_file).is_file():
        value = Path(secret_file).read_text(encoding="utf-8").strip()
        if value:
            return value
    if default is None:
        raise RuntimeError(f"{name} is not set. Add it to .env")
    return default


def llm_settings():
    return {name: setting(name, default) for name, default in DEFAULTS.items()}


def is_fake():
    return llm_settings()["LLM_PROVIDER"].lower() == "fake"


def from_gateway(x_internal_secret: str = Header(default=""), x_player_id: str = Header(default="")):
    if not hmac.compare_digest(x_internal_secret, setting("INTERNAL_SECRET")) or not x_player_id:
        raise HTTPException(403, "Only the gateway may call this.")
    return x_player_id
