import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "gateway")]

os.environ["SERVICE_NAME"] = "gateway"
os.environ["LOG_DIR"] = tempfile.mkdtemp()
os.environ["TRACE_DIR"] = tempfile.mkdtemp()
os.environ["LANGFUSE_HOST"] = ""
os.environ["LANGFUSE_BASE_URL"] = ""
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["GMAIL_ADDRESS"] = ""
os.environ["GMAIL_APP_PASSWORD"] = ""
os.environ["JWT_SECRET"] = "test-only-secret-that-is-long-enough-0123456789"
os.environ["REDIS_URL"] = "memory://"
os.environ["COOKIE_SECURE"] = "true"
os.environ["TRUSTED_PROXIES"] = "127.0.0.1"
os.environ["INTERNAL_SECRET"] = "test-internal-secret-0123456789abcdef"

import pytest
from db import Base, SessionLocal, engine

EMAIL = "Alice.Tan@Mail.com"
USERNAME = "alice_t"
PASSWORD = "blue-lantern-river-42"


import results


def offline(request):
    import httpx
    raise httpx.ConnectError("service not running", request=request)


@pytest.fixture(autouse=True)
def fresh_database(monkeypatch):
    import httpx
    import limits
    import proxy
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limits.client.clear()
    results.forget_cache()
    monkeypatch.setattr(proxy, "TRANSPORT", httpx.MockTransport(offline))
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def outbox(monkeypatch):
    import mailer
    sent = []
    monkeypatch.setattr(mailer, "send_reset_link", lambda email, token: sent.append({"email": email, "token": token}))
    return sent


def new_client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app, base_url="https://testserver")


@pytest.fixture
def client():
    with new_client() as test_client:
        yield test_client


@pytest.fixture
def second_client():
    with new_client() as test_client:
        yield test_client


def sign_up(client, email=EMAIL, username=USERNAME, password=PASSWORD):
    reply = client.post("/auth/register", json={"email": email, "username": username,
                                                "password": password, "password_again": password})
    assert reply.status_code == 201, reply.text
    return reply


def sign_in(client, email=EMAIL, password=PASSWORD):
    reply = client.post("/auth/login", json={"email": email, "password": password})
    assert reply.status_code == 200, reply.text
    return reply
