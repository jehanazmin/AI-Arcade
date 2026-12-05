import os
import uuid

import pytest
from fastapi import HTTPException

import config
import limits
from conftest import EMAIL, PASSWORD, sign_in, sign_up

WRONG = "not-the-password-1"


@pytest.fixture
def frozen_clock(monkeypatch):
    moment = [1_800_000_000.0]
    monkeypatch.setattr(limits, "clock", lambda: moment[0])
    return moment


def wrong_login(client, email=EMAIL, headers=None):
    return client.post("/auth/login", json={"email": email, "password": WRONG}, headers=headers or {})


class TestSignInLimit:
    def test_sixth_wrong_password_gets_429_then_works_after_the_wait(self, client, frozen_clock):
        sign_up(client)
        for _ in range(5):
            assert wrong_login(client).status_code == 401
        sixth = wrong_login(client)
        assert sixth.status_code == 429
        assert sixth.json()["code"] == "too_many"
        wait = int(sixth.headers["retry-after"])
        assert 1 <= wait <= 900
        frozen_clock[0] += wait + 1
        assert sign_in(client).status_code == 200

    def test_still_blocked_just_before_the_wait_ends(self, client, frozen_clock):
        sign_up(client)
        for _ in range(5):
            wrong_login(client)
        wait = int(wrong_login(client).headers["retry-after"])
        frozen_clock[0] += wait - 5
        assert wrong_login(client).status_code == 429

    def test_limit_is_per_ip_and_email_together(self, client, frozen_clock):
        sign_up(client)
        sign_up(client, email="bob@mail.com", username="bob_b")
        for _ in range(6):
            wrong_login(client)
        assert sign_in(client, email="bob@mail.com").status_code == 200

    def test_fake_forwarded_for_from_a_stranger_is_ignored(self, client, frozen_clock):
        sign_up(client)
        for number in range(5):
            wrong_login(client, headers={"x-forwarded-for": f"10.0.0.{number}"})
        assert wrong_login(client, headers={"x-forwarded-for": "10.0.0.99"}).status_code == 429

    def test_forwarded_for_from_our_own_proxy_is_used(self, client, frozen_clock, monkeypatch):
        monkeypatch.setenv("TRUSTED_PROXIES", "testclient")
        sign_up(client)
        for _ in range(5):
            wrong_login(client, headers={"x-forwarded-for": "10.0.0.1"})
        assert wrong_login(client, headers={"x-forwarded-for": "10.0.0.1"}).status_code == 429
        assert wrong_login(client, headers={"x-forwarded-for": "10.0.0.2"}).status_code == 401


class TestOtherLimits:
    def test_sign_up_is_limited_by_ip(self, client, frozen_clock):
        body = {"email": "x@mail.com", "username": "xx_user", "password": "short", "password_again": "short"}
        for _ in range(config.LIMITS["register"][0]):
            assert client.post("/auth/register", json=body).status_code == 400
        assert client.post("/auth/register", json=body).status_code == 429

    def test_forgot_password_is_limited_by_ip(self, client, frozen_clock, outbox):
        for _ in range(config.LIMITS["forgot"][0]):
            assert client.post("/auth/forgot", json={"email": EMAIL}).status_code == 200
        reply = client.post("/auth/forgot", json={"email": "other@mail.com"})
        assert reply.status_code == 429
        assert "retry-after" in reply.headers

    def test_game_actions_are_limited_per_player(self, client, second_client, frozen_clock):
        sign_up(client)
        sign_in(client)
        answer = {"choice": 1}
        for _ in range(config.LIMITS["action"][0]):
            assert client.post("/games/quiz/games/abc/answer", json=answer).status_code == 503
        assert client.post("/games/quiz/games/abc/answer", json=answer).status_code == 429
        assert client.get("/games/quiz/games/abc").status_code == 503
        sign_up(second_client, email="bob@mail.com", username="bob_b")
        sign_in(second_client, email="bob@mail.com")
        assert second_client.post("/games/quiz/games/abc/answer", json=answer).status_code == 503

    def test_checking_on_a_game_has_its_own_looser_limit(self, client, frozen_clock):
        sign_up(client)
        sign_in(client)
        for _ in range(config.LIMITS["view"][0]):
            assert client.get("/games/kitchen/orders/abc").status_code == 503
        assert client.get("/games/kitchen/orders/abc").status_code == 429
        assert client.post("/games/quiz/games/abc/answer", json={"choice": 1}).status_code == 503

    def test_new_games_are_limited_per_player(self, client, frozen_clock):
        sign_up(client)
        sign_in(client)
        for _ in range(config.LIMITS["new_game"][0]):
            assert client.post("/games/quiz/games", json={"topic": "Space"}).status_code == 503
        assert client.post("/games/quiz/games", json={"topic": "Space"}).status_code == 429

    def test_daily_model_budget(self, monkeypatch, frozen_clock):
        monkeypatch.setattr(config, "DAILY_MODEL_ACTIONS", 2)
        limits.take_daily_model_action(7)
        limits.take_daily_model_action(7)
        with pytest.raises(HTTPException) as caught:
            limits.take_daily_model_action(7)
        assert caught.value.status_code == 429
        assert int(caught.value.headers["Retry-After"]) <= 86400
        limits.take_daily_model_action(8)


class TestWindows:
    def test_memory_window_slides(self):
        window = limits.MemoryWindow()
        assert window.hit("k", 2, 10, 100.0) == 0
        assert window.hit("k", 2, 10, 105.0) == 0
        assert window.hit("k", 2, 10, 106.0) == pytest.approx(4.0)
        assert window.hit("k", 2, 10, 110.5) == 0

    def test_key_never_contains_the_email(self):
        assert EMAIL.lower() not in limits.key_for("login", f"1.2.3.4|{EMAIL}")

    def test_redis_count_is_shared_by_two_gateway_workers(self):
        url = os.environ.get("REDIS_TEST_URL", "redis://127.0.0.1:6379/15")
        try:
            worker_one, worker_two = limits.RedisWindow(url), limits.RedisWindow(url)
            worker_one.redis.ping()
        except Exception:
            pytest.skip("Redis is not running; start it with docker to run this test")
        key = "test:" + uuid.uuid4().hex
        assert worker_one.hit(key, 2, 60, 1000.0) == 0
        assert worker_two.hit(key, 2, 60, 1001.0) == 0
        assert worker_one.hit(key, 2, 60, 1002.0) > 0
        worker_one.redis.delete(key)
