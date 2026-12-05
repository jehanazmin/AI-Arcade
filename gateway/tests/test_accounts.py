import logging
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import accounts
from accounts import AccountError
from db import ResetToken, User, now

EMAIL = "Alice.Tan@Mail.com"
USERNAME = "alice_t"
PASSWORD = "blue-lantern-river-42"
NEW_PASSWORD = "quiet-harbour-moon-77"


def make_alice(db):
    return accounts.register(db, EMAIL, USERNAME, PASSWORD, PASSWORD)


def latest_token(outbox):
    return outbox[-1]["token"]


class TestCreateAccount:
    def test_good_account_is_created_with_lowercase_email(self, db):
        user = make_alice(db)
        assert user.email == "alice.tan@mail.com"
        assert user.game_id.startswith("AR-") and len(user.game_id) == 11

    @pytest.mark.parametrize("weak", ["short1", "password123", "1234567890", "x" * 257, "PassWord123"])
    def test_weak_password_is_refused(self, db, weak):
        with pytest.raises(AccountError):
            accounts.register(db, EMAIL, USERNAME, weak, weak)

    def test_password_equal_to_username_is_refused(self, db):
        with pytest.raises(AccountError, match="email or username"):
            accounts.register(db, "bob@mail.com", "bob_the_builder", "Bob_The_Builder", "Bob_The_Builder")

    def test_password_equal_to_email_is_refused(self, db):
        with pytest.raises(AccountError, match="email or username"):
            accounts.register(db, "longname@mail.com", "longname", "LongName@mail.com", "LongName@mail.com")

    def test_two_password_boxes_must_match(self, db):
        with pytest.raises(AccountError, match="do not match"):
            accounts.register(db, EMAIL, USERNAME, PASSWORD, PASSWORD + "x")

    @pytest.mark.parametrize("bad", ["not-an-email", "a@", "@mail.com", "two@@mail.com"])
    def test_bad_email_is_refused(self, db, bad):
        with pytest.raises(AccountError, match="real email"):
            accounts.register(db, bad, USERNAME, PASSWORD, PASSWORD)

    @pytest.mark.parametrize("bad", ["ab", "a" * 21, "has space", "dash-name", "Admin", "ROOT", "xxpornxx"])
    def test_bad_or_reserved_username_is_refused(self, db, bad):
        with pytest.raises(AccountError):
            accounts.register(db, EMAIL, bad, PASSWORD, PASSWORD)

    def test_duplicate_email_in_other_capitals_is_refused(self, db):
        make_alice(db)
        with pytest.raises(AccountError) as caught:
            accounts.register(db, "ALICE.TAN@MAIL.COM", "someone_else", PASSWORD, PASSWORD)
        assert caught.value.status == 409

    def test_duplicate_username_in_other_capitals_is_refused(self, db):
        make_alice(db)
        with pytest.raises(AccountError) as caught:
            accounts.register(db, "other@mail.com", "ALICE_T", PASSWORD, PASSWORD)
        assert caught.value.status == 409

    def test_database_itself_refuses_duplicate_email_in_other_capitals(self, db):
        db.add(User(email="Same@Mail.com", username="first_one", game_id="AR-AAAAAAAA", password_hash="x"))
        db.commit()
        db.add(User(email="same@mail.com", username="second_one", game_id="AR-BBBBBBBB", password_hash="x"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


class TestPasswordStorage:
    def test_stored_value_is_an_argon2_hash_not_the_password(self, db):
        make_alice(db)
        stored = db.execute(text("SELECT password_hash FROM users")).scalar_one()
        assert stored.startswith("$argon2")
        assert PASSWORD not in stored
        assert stored != PASSWORD

    def test_two_accounts_with_same_password_get_different_hashes(self, db):
        make_alice(db)
        accounts.register(db, "bob@mail.com", "bob_b", PASSWORD, PASSWORD)
        hashes = db.execute(text("SELECT password_hash FROM users")).scalars().all()
        assert hashes[0] != hashes[1]

    def test_password_never_appears_anywhere_in_the_database(self, db, client, outbox):
        client.post("/auth/register", json={"email": EMAIL, "username": USERNAME,
                                            "password": PASSWORD, "password_again": PASSWORD})
        client.post("/auth/forgot", json={"email": EMAIL})
        for table in ("users", "reset_tokens"):
            for row in db.execute(text(f"SELECT * FROM {table}")).all():
                assert PASSWORD not in " ".join(str(value) for value in row)

    def test_password_and_hash_never_returned_by_any_route(self, client, outbox):
        body = {"email": EMAIL, "username": USERNAME, "password": PASSWORD, "password_again": PASSWORD}
        replies = [
            client.post("/auth/register", json=body),
            client.post("/auth/register", json=body),
            client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}),
            client.post("/auth/login", json={"email": EMAIL, "password": "wrong-password-1"}),
            client.post("/auth/register", json={"email": EMAIL}),
            client.post("/auth/forgot", json={"email": EMAIL}),
        ]
        for reply in replies:
            assert PASSWORD not in reply.text
            assert "$argon2" not in reply.text
            assert reply.headers["cache-control"] == "no-store"

    def test_password_never_written_to_logs(self, client, outbox, caplog, capsys):
        caplog.set_level(logging.DEBUG)
        client.post("/auth/register", json={"email": EMAIL, "username": USERNAME,
                                            "password": PASSWORD, "password_again": PASSWORD})
        client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        client.post("/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD})
        captured = capsys.readouterr()
        for text_seen in (caplog.text, captured.out, captured.err):
            assert PASSWORD not in text_seen
            assert NEW_PASSWORD not in text_seen


class TestSignIn:
    def test_right_password_signs_in(self, db):
        make_alice(db)
        assert accounts.login(db, "alice.tan@mail.com", PASSWORD).username == USERNAME

    def test_wrong_password_and_unknown_email_look_the_same(self, db):
        make_alice(db)
        with pytest.raises(AccountError) as wrong_password:
            accounts.login(db, EMAIL, "not-the-password-1")
        with pytest.raises(AccountError) as unknown_email:
            accounts.login(db, "nobody@mail.com", PASSWORD)
        assert wrong_password.value.message == unknown_email.value.message == accounts.LOGIN_FAILED
        assert wrong_password.value.status == unknown_email.value.status == 401

    def test_unknown_email_still_runs_a_hash_check(self, db, monkeypatch):
        checked = []
        real_check = accounts.password_matches
        monkeypatch.setattr(accounts, "password_matches", lambda h, p: checked.append(h) or real_check(h, p))
        with pytest.raises(AccountError):
            accounts.login(db, "nobody@mail.com", PASSWORD)
        assert checked == [accounts.DUMMY_HASH]

    def test_route_replies_are_identical_for_both_failures(self, client):
        client.post("/auth/register", json={"email": EMAIL, "username": USERNAME,
                                            "password": PASSWORD, "password_again": PASSWORD})
        wrong = client.post("/auth/login", json={"email": EMAIL, "password": "not-the-password-1"})
        unknown = client.post("/auth/login", json={"email": "nobody@mail.com", "password": PASSWORD})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()


class TestForgotAndReset:
    def test_reset_can_be_turned_off_for_the_player_build(self, client, outbox, monkeypatch):
        monkeypatch.setenv("PASSWORD_RESET", "off")
        assert client.get("/auth/rules").json()["password_reset"] is False
        reply = client.post("/auth/forgot", json={"email": EMAIL})
        assert reply.status_code == 503
        assert "Password reset is off" in reply.json()["message"]
        assert outbox == []

    def test_reset_is_on_by_default(self, client):
        assert client.get("/auth/rules").json()["password_reset"] is True

    def test_reset_link_uses_the_site_address(self, monkeypatch):
        import importlib
        import config
        import mailer
        monkeypatch.setenv("SITE_URL", "http://localhost:3217/")
        importlib.reload(config)
        try:
            assert mailer.reset_link("abc") == "http://localhost:3217/reset#token=abc"
        finally:
            monkeypatch.delenv("SITE_URL")
            importlib.reload(config)

    def test_forgot_reply_is_the_same_for_known_and_unknown_email(self, client, outbox):
        client.post("/auth/register", json={"email": EMAIL, "username": USERNAME,
                                            "password": PASSWORD, "password_again": PASSWORD})
        known = client.post("/auth/forgot", json={"email": EMAIL})
        unknown = client.post("/auth/forgot", json={"email": "nobody@mail.com"})
        assert known.json() == unknown.json() == {"message": accounts.RESET_REPLY}
        assert [mail["email"] for mail in outbox] == ["alice.tan@mail.com"]

    def test_only_the_token_hash_is_stored(self, db, outbox):
        make_alice(db)
        accounts.request_reset(db, EMAIL)
        token = latest_token(outbox)
        stored = db.query(ResetToken).one()
        assert stored.token_hash == accounts.digest(token)
        assert token not in stored.token_hash

    def test_reset_link_works_once_then_fails(self, db, outbox):
        make_alice(db)
        accounts.request_reset(db, EMAIL)
        token = latest_token(outbox)
        accounts.reset_password(db, token, NEW_PASSWORD)
        assert accounts.login(db, EMAIL, NEW_PASSWORD)
        with pytest.raises(AccountError, match="invalid or has expired"):
            accounts.reset_password(db, token, "another-new-pass-99")

    def test_old_password_stops_working_after_reset(self, db, outbox):
        make_alice(db)
        accounts.request_reset(db, EMAIL)
        accounts.reset_password(db, latest_token(outbox), NEW_PASSWORD)
        with pytest.raises(AccountError):
            accounts.login(db, EMAIL, PASSWORD)

    def test_expired_reset_link_fails(self, db, outbox):
        make_alice(db)
        accounts.request_reset(db, EMAIL)
        row = db.query(ResetToken).one()
        row.expires_at = now() - timedelta(minutes=1)
        db.commit()
        with pytest.raises(AccountError, match="invalid or has expired"):
            accounts.reset_password(db, latest_token(outbox), NEW_PASSWORD)

    def test_made_up_token_fails(self, db):
        make_alice(db)
        with pytest.raises(AccountError, match="invalid or has expired"):
            accounts.reset_password(db, "made-up-token", NEW_PASSWORD)

    def test_new_password_must_follow_the_rules(self, db, outbox):
        make_alice(db)
        accounts.request_reset(db, EMAIL)
        with pytest.raises(AccountError, match="at least"):
            accounts.reset_password(db, latest_token(outbox), "short")

    def test_reset_ends_every_existing_session(self, db, outbox):
        user = make_alice(db)
        version_before = user.token_version
        accounts.request_reset(db, EMAIL)
        accounts.reset_password(db, latest_token(outbox), NEW_PASSWORD)
        db.refresh(user)
        assert user.token_version == version_before + 1

    def test_reset_link_has_token_after_hash_mark_not_in_query(self):
        import mailer
        link = mailer.reset_link("abc123")
        assert "#token=abc123" in link and "?" not in link


class TestAccountChanges:
    def test_change_password_needs_current_password(self, db):
        user = make_alice(db)
        with pytest.raises(AccountError) as caught:
            accounts.change_password(db, user, "wrong-current-1", NEW_PASSWORD, NEW_PASSWORD)
        assert caught.value.status == 403
        accounts.change_password(db, user, PASSWORD, NEW_PASSWORD, NEW_PASSWORD)
        assert accounts.login(db, EMAIL, NEW_PASSWORD)

    def test_change_username_needs_current_password_and_rules(self, db):
        user = make_alice(db)
        with pytest.raises(AccountError):
            accounts.change_username(db, user, "wrong-current-1", "alice_new")
        with pytest.raises(AccountError):
            accounts.change_username(db, user, PASSWORD, "admin")
        assert accounts.change_username(db, user, PASSWORD, "alice_new").username == "alice_new"

    def test_delete_account_needs_password_and_removes_data(self, db, outbox):
        user = make_alice(db)
        accounts.request_reset(db, EMAIL)
        with pytest.raises(AccountError):
            accounts.delete_account(db, user, "wrong-current-1")
        accounts.delete_account(db, user, PASSWORD)
        assert db.query(User).count() == 0
        assert db.query(ResetToken).count() == 0
