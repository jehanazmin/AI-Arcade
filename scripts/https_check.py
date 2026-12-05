"""Check the HTTPS front door: redirect, HSTS, TLS version, safe cookies, no caching.

Needs Caddy, the Nuxt page, the gateway and Postgres/Redis running.
    python scripts\\https_check.py
    python scripts\\https_check.py --ca C:\\path\\to\\root.crt
"""
import argparse
import sys

import httpx

import front_door
from dev_account import EMAIL, PASSWORD, sign_in

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append((label, ok, detail))
    print(f"[{'ok' if ok else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))


def cookie_flags(set_cookie_lines, name):
    for line in set_cookie_lines:
        if line.startswith(f"{name}="):
            return {part.strip().split("=")[0].lower(): part.strip() for part in line.split(";")[1:]}
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ca", help="path to Caddy's local root.crt")
    args = parser.parse_args()
    root = front_door.verify_setting(args.ca)

    with httpx.Client(timeout=15) as plain:
        reply = plain.get(f"{front_door.HTTP_BASE}/login", follow_redirects=False)
        location = reply.headers.get("location", "")
        check("plain HTTP is redirected to HTTPS",
              reply.status_code in (301, 302, 307, 308) and location.startswith(front_door.HTTPS_BASE),
              f"{reply.status_code} -> {location}")

    with httpx.Client(base_url=front_door.HTTPS_BASE, verify=root, timeout=30) as http:
        page = http.get("/login")
        try:
            tls = page.extensions["network_stream"].get_extra_info("ssl_object").version()
        except (KeyError, AttributeError):
            tls = "unknown"
        check("the page loads over HTTPS with a valid certificate", page.status_code == 200, f"{page.status_code}")
        check("TLS 1.2 or newer", tls in ("TLSv1.2", "TLSv1.3"), tls)
        hsts = page.headers.get("strict-transport-security", "")
        check("HSTS header on the page", hsts.startswith("max-age=") and int(hsts.split("=")[1].split(";")[0]) >= 31536000,
              hsts or "missing")

        api = httpx.Client(base_url=f"{front_door.HTTPS_BASE}/api", verify=root, timeout=30)
        check("signed-out /api/me is refused", api.get("/me").status_code == 401)
        login = api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        if login.status_code == 401:
            sign_in(api)
            login = api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        check("dev test account signs in over HTTPS", login.status_code == 200, f"{login.status_code}")
        lines = login.headers.get_list("set-cookie")
        for name in ("arcade_access", "arcade_refresh"):
            flags = cookie_flags(lines, name)
            ok = bool(flags) and "secure" in flags and "httponly" in flags and flags.get("samesite", "").lower() in (
                "samesite=lax", "samesite=strict")
            check(f"{name} cookie is Secure, HttpOnly and SameSite", ok,
                  ", ".join(v for k, v in (flags or {}).items() if k in ("secure", "httponly", "samesite", "path")))
        check("sign-in reply is not cached", login.headers.get("cache-control") == "no-store")
        check("the password is not in the sign-in reply", PASSWORD not in login.text)
        me = api.get("/me")
        check("/api/me works with the cookie and is not cached",
              me.status_code == 200 and me.headers.get("cache-control") == "no-store",
              f"{me.status_code}, cache-control={me.headers.get('cache-control')}")
        check("API replies send HSTS too", me.headers.get("strict-transport-security", "").startswith("max-age="))
        api.post("/auth/logout")
        api.close()

    failed = [label for label, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} HTTPS checks passed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
