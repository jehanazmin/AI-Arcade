import sys

EMAIL = "dev_tester@mail.com"
USERNAME = "dev_tester"
PASSWORD = "dev-tester-password-2026"


def fail(label, reply):
    try:
        message = reply.json().get("message", reply.text)
    except ValueError:
        message = reply.text
    print(f"[FAIL] {label}: {reply.status_code} {message}")
    if reply.status_code == 429:
        print(f"       Rate limited. Try again in {reply.headers.get('retry-after', '?')} seconds.")
    sys.exit(1)


def sign_in(http):
    login = http.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    if login.status_code == 401:
        created = http.post("/auth/register", json={"email": EMAIL, "username": USERNAME,
                                                    "password": PASSWORD, "password_again": PASSWORD})
        if created.status_code not in (201, 409):
            fail("create the dev test account", created)
        login = http.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
    if login.status_code != 200:
        fail("sign in as the dev test account", login)
    print(f"[ok] signed in as {USERNAME}")
    return {"cookie": f"arcade_access={login.cookies.get('arcade_access')}"}


def must(label, reply, expected=(200, 201, 202)):
    if reply.status_code not in expected:
        fail(label, reply)
    return reply
