import time
import uuid

import jwt
import pytest

import accounts
import config
import security
from conftest import EMAIL, PASSWORD, sign_in, sign_up

SECRET = "test-only-secret-that-is-long-enough-0123456789"
NEW_PASSWORD = "quiet-harbour-moon-77"
GAME_PATHS = ["/games/mystery/games", "/games/mystery/games/abc/ask", "/games/kitchen/orders", "/games/quiz/games"]


def cookie_from(reply, name):
    value = reply.cookies.get(name)
    assert value, f"{name} cookie was not set"
    return value


def me_with(client, access):
    client.cookies.clear()
    return client.get("/me", headers={"cookie": f"{config.ACCESS_COOKIE}={access}"})


def refresh_with(client, refresh):
    client.cookies.clear()
    return client.post("/auth/refresh", headers={"cookie": f"{config.REFRESH_COOKIE}={refresh}"})


def signed_in_access(client):
    sign_up(client)
    return cookie_from(sign_in(client), config.ACCESS_COOKIE)


class TestCookies:
    def test_sign_in_sets_two_safe_cookies(self, client):
        sign_up(client)
        reply = sign_in(client)
        set_cookies = reply.headers.get_list("set-cookie")
        assert len(set_cookies) == 2
        for header in set_cookies:
            lowered = header.lower()
            assert "httponly" in lowered
            assert "secure" in lowered
            assert "samesite=lax" in lowered

    def test_token_is_not_in_the_reply_body(self, client):
        sign_up(client)
        reply = sign_in(client)
        assert cookie_from(reply, config.ACCESS_COOKIE) not in reply.text
        assert cookie_from(reply, config.REFRESH_COOKIE) not in reply.text

    def test_me_works_when_signed_in_and_fails_when_not(self, client):
        sign_up(client)
        sign_in(client)
        assert client.get("/me").json()["player"]["username"] == "alice_t"
        client.cookies.clear()
        reply = client.get("/me")
        assert reply.status_code == 401
        assert reply.json()["code"] == "sign_in_needed"


class TestTokenContents:
    def test_claims_are_the_required_ones_and_nothing_private(self, client):
        access = signed_in_access(client)
        claims = jwt.decode(access, options={"verify_signature": False})
        assert set(claims) == {"sub", "iat", "exp", "jti", "role", "ver"}
        assert claims["role"] == "player"
        assert claims["exp"] - claims["iat"] == config.ACCESS_MINUTES * 60
        assert "@" not in str(claims)
        assert PASSWORD not in str(claims)

    def test_short_secret_is_refused_at_start(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET", "too-short")
        with pytest.raises(RuntimeError, match="at least 32"):
            security.secret()


class TestRefusedTokens:
    def test_tampered_token_is_refused(self, client):
        access = signed_in_access(client)
        header, payload, signature = access.split(".")
        claims = jwt.decode(access, options={"verify_signature": False})
        claims["role"] = "admin"
        forged_payload = jwt.encode(claims, "x" * 40, algorithm="HS256").split(".")[1]
        assert me_with(client, f"{header}.{forged_payload}.{signature}").status_code == 401

    def test_token_signed_with_another_secret_is_refused(self, client):
        access = signed_in_access(client)
        claims = jwt.decode(access, options={"verify_signature": False})
        forged = jwt.encode(claims, "another-secret-that-is-also-long-0123456789", algorithm="HS256")
        assert me_with(client, forged).status_code == 401

    def test_unsigned_none_token_is_refused(self, client):
        access = signed_in_access(client)
        claims = jwt.decode(access, options={"verify_signature": False})
        unsigned = jwt.encode(claims, "", algorithm="none")
        assert me_with(client, unsigned).status_code == 401

    def test_token_five_minutes_after_expiry_is_refused(self, client):
        access = signed_in_access(client)
        claims = jwt.decode(access, options={"verify_signature": False})
        claims["iat"] = int(time.time()) - 20 * 60
        claims["exp"] = int(time.time()) - 5 * 60
        expired = jwt.encode(claims, SECRET, algorithm="HS256")
        assert me_with(client, expired).status_code == 401

    def test_token_without_jti_is_refused(self, client):
        access = signed_in_access(client)
        claims = jwt.decode(access, options={"verify_signature": False})
        del claims["jti"]
        assert me_with(client, jwt.encode(claims, SECRET, algorithm="HS256")).status_code == 401

    def test_garbage_cookie_is_refused(self, client):
        assert me_with(client, "not-a-token").status_code == 401


class TestCancelledTokens:
    def test_token_is_refused_after_sign_out(self, client):
        access = signed_in_access(client)
        assert client.post("/auth/logout").status_code == 200
        assert me_with(client, access).status_code == 401

    def test_sign_out_clears_the_cookies(self, client):
        signed_in_access(client)
        reply = client.post("/auth/logout")
        assert all("max-age=0" in header.lower() for header in reply.headers.get_list("set-cookie"))

    def test_sign_out_everywhere_ends_other_devices(self, client, second_client):
        signed_in_access(client)
        other_device = cookie_from(sign_in(second_client), config.ACCESS_COOKIE)
        assert client.post("/auth/logout-all").status_code == 200
        assert me_with(second_client, other_device).status_code == 401

    def test_old_session_dies_after_password_reset(self, client, db, outbox):
        access = signed_in_access(client)
        accounts.request_reset(db, EMAIL)
        reply = client.post("/auth/reset", json={"token": outbox[-1]["token"],
                                                 "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
        assert reply.status_code == 200
        assert me_with(client, access).status_code == 401


class TestRefreshRotation:
    def test_refresh_gives_new_tokens(self, client):
        sign_up(client)
        first = cookie_from(sign_in(client), config.REFRESH_COOKIE)
        reply = refresh_with(client, first)
        assert reply.status_code == 200
        assert cookie_from(reply, config.REFRESH_COOKIE) != first
        assert me_with(client, cookie_from(reply, config.ACCESS_COOKIE)).status_code == 200

    def test_reused_refresh_token_is_treated_as_theft(self, client):
        sign_up(client)
        stolen = cookie_from(sign_in(client), config.REFRESH_COOKIE)
        newer = cookie_from(refresh_with(client, stolen), config.REFRESH_COOKIE)
        assert refresh_with(client, stolen).status_code == 401
        assert refresh_with(client, newer).status_code == 401

    def test_refresh_dies_after_sign_out_everywhere(self, client):
        sign_up(client)
        refresh = cookie_from(sign_in(client), config.REFRESH_COOKIE)
        client.post("/auth/logout-all")
        assert refresh_with(client, refresh).status_code == 401

    def test_made_up_refresh_token_is_refused(self, client):
        assert refresh_with(client, uuid.uuid4().hex).status_code == 401


class TestSignedOutGames:
    @pytest.mark.parametrize("path", GAME_PATHS)
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_signed_out_call_to_any_game_path_is_401(self, client, path, method):
        reply = getattr(client, method)(path)
        assert reply.status_code == 401

    def test_signed_in_call_reaches_the_game_route(self, client):
        signed_in_access(client)
        assert client.post("/games/mystery/games").status_code == 503


class TestAccountRoutes:
    def test_account_routes_need_sign_in(self, client):
        assert client.post("/account/password", json={"current_password": PASSWORD, "password": NEW_PASSWORD,
                                                      "password_again": NEW_PASSWORD}).status_code == 401
        assert client.post("/account/delete", json={"password": PASSWORD}).status_code == 401

    def test_change_password_with_current_password(self, client):
        signed_in_access(client)
        wrong = client.post("/account/password", json={"current_password": "wrong-current-1",
                                                       "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
        assert wrong.status_code == 403
        right = client.post("/account/password", json={"current_password": PASSWORD,
                                                       "password": NEW_PASSWORD, "password_again": NEW_PASSWORD})
        assert right.status_code == 200

    def test_change_username(self, client):
        signed_in_access(client)
        reply = client.post("/account/username", json={"current_password": PASSWORD, "username": "alice_new"})
        assert reply.json()["player"]["username"] == "alice_new"

    def test_delete_account_signs_out_and_removes_player(self, client):
        access = signed_in_access(client)
        assert client.post("/account/delete", json={"password": PASSWORD}).status_code == 200
        assert me_with(client, access).status_code == 401
        client.cookies.clear()
        assert client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 401
