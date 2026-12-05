import json

from conftest import EMAIL, PASSWORD, sign_in, sign_up

JWT_SECRET = "test-only-secret-that-is-long-enough-0123456789"


def log_lines(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]


def test_every_line_is_one_json_object_with_the_required_fields(client, capsys):
    sign_up(client)
    sign_in(client)
    client.get("/me")
    rows = log_lines(capsys)
    assert rows
    for row in rows:
        assert {"time", "service", "level", "event"} <= set(row)
        assert row["service"] == "gateway"
        assert row["time"].endswith("Z")


def test_one_click_has_one_request_id(client, capsys):
    sign_up(client)
    sign_in(client)
    capsys.readouterr()
    reply = client.get("/me")
    rows = [row for row in log_lines(capsys) if row.get("request_id") == reply.headers["x-request-id"]]
    assert rows and rows[-1]["event"] == "request" and rows[-1]["status"] == 200
    assert rows[-1]["player"].startswith("AR-")


def test_no_password_email_token_or_secret_in_the_logs(client, capsys, outbox):
    sign_up(client)
    login = sign_in(client)
    client.post("/auth/login", json={"email": EMAIL, "password": "wrong-password-9"})
    client.post("/auth/forgot", json={"email": EMAIL})
    client.post("/auth/reset", json={"token": outbox[-1]["token"], "password": "brand-new-pass-77",
                                     "password_again": "brand-new-pass-77"})
    text = capsys.readouterr().out
    secrets = [PASSWORD, "brand-new-pass-77", "wrong-password-9", EMAIL, EMAIL.lower(), "$argon2", JWT_SECRET,
               outbox[-1]["token"], login.cookies.get("arcade_access"), login.cookies.get("arcade_refresh")]
    for secret in secrets:
        assert secret not in text


def test_refusals_are_logged_so_attacks_show_up(client, capsys):
    sign_up(client)
    for _ in range(6):
        client.post("/auth/login", json={"email": EMAIL, "password": "wrong-password-9"})
    events = [row["event"] for row in log_lines(capsys)]
    assert events.count("sign_in_failed") == 5
    assert "rate_limited" in events
