"""Shared helpers for the HTTPS checks: reach https://arcade.localhost through Caddy.

Caddy signs arcade.localhost with its own local certificate authority. These helpers
find that authority's root certificate so Python can check the certificate properly,
and they point arcade.localhost at 127.0.0.1 (browsers do this by themselves, but
Python on Windows does not always).
"""
import os
import socket
import sys
from pathlib import Path

HOST = "arcade.localhost"
HTTPS_BASE = f"https://{HOST}"
HTTP_BASE = f"http://{HOST}"
PROJECT_ROOT = Path(__file__).resolve().parents[1]

_real_getaddrinfo = socket.getaddrinfo


def _getaddrinfo(host, *args, **kwargs):
    if isinstance(host, str) and (host == "localhost" or host.endswith(".localhost")):
        host = "127.0.0.1"
    return _real_getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _getaddrinfo


def caddy_root_certificate(given=None):
    """The root certificate of Caddy's local authority, or None if it cannot be found."""
    if given:
        return given if Path(given).is_file() else None
    places = []
    if os.environ.get("CADDY_ROOT_CA"):
        places.append(Path(os.environ["CADDY_ROOT_CA"]))
    if os.environ.get("APPDATA"):
        places.append(Path(os.environ["APPDATA"]) / "Caddy")
    if os.environ.get("XDG_DATA_HOME"):
        places.append(Path(os.environ["XDG_DATA_HOME"]) / "caddy")
    places.append(Path.home() / ".local" / "share" / "caddy")
    places.append(Path.home() / "Library" / "Application Support" / "Caddy")
    for place in places:
        file = place if place.suffix == ".crt" else place / "pki" / "authorities" / "local" / "root.crt"
        if file.is_file():
            return str(file)
    return None


def verify_setting(given=None):
    root = caddy_root_certificate(given)
    if root is None:
        print("[FAIL] Could not find Caddy's local root certificate (root.crt).")
        print("       Start Caddy once with 'caddy run' in the project folder, or pass --ca <path to root.crt>.")
        sys.exit(1)
    return root


def read_env():
    """Values from the project's .env, so the scan can look for them in replies. Never printed."""
    values = {}
    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                if value.strip():
                    values[name.strip()] = value.strip().strip('"').strip("'")
    return values
