# Security: keeping the traffic private

This file covers section 4.4 of the brief: nothing important may travel between the page and the
server as readable text, and no reply may carry a secret. It holds the HTTP versus HTTPS capture,
the HTTPS checks, the response-scan result, and what was found in the advisories, `pip-audit` and
`npm audit`.

Advisories last read: **4 December 2026**. Read them again on hand-in day and update the tables.

## 1. The rules and where each one is met

| Rule (brief 4.4) | How AI Arcade meets it | Evidence |
|---|---|---|
| HTTPS for anything that crosses a network | Caddy sits in front of the page at `https://arcade.localhost` and proxies to the page on `127.0.0.1:3100`. Day-to-day coding uses `http://localhost:3100`, which never leaves the computer | Section 3 capture, `scripts/https_check.py` |
| Redirect HTTP to HTTPS | Caddy's automatic HTTPS sends `http://arcade.localhost` to `https://` with a permanent redirect (308). No extra directive is needed | `https_check.py`: "plain HTTP is redirected to HTTPS" |
| Send HSTS | The page (`web/server/middleware/security.ts`) and the gateway (`gateway/main.py`) both send `Strict-Transport-Security: max-age=31536000; includeSubDomains`. Browsers only obey it when it arrives over HTTPS, so plain `localhost` development is not affected | `https_check.py`: "HSTS header on the page", "API replies send HSTS too"; `gateway/tests/test_gateway_games.py::TestPrivateTraffic` |
| Safe cookies | `arcade_access` and `arcade_refresh` are `Secure`, `HttpOnly`, `SameSite=Lax`. The page's JavaScript cannot read them | `https_check.py` cookie checks; `gateway/tests/test_sessions.py` |
| Nothing secret in an address | Passwords, emails and tokens go in JSON bodies or cookies. The reset link carries its token after `#` (`/reset#token=…`), so the token is never sent to any server or written to a server log | `gateway/mailer.py`, `web/app/pages/reset.vue` |
| Replies carry only what the page needs | The gateway has one error handler for everything (no stack traces). The mystery page view leaves out the solution and what suspects hide. The quiz never sends the answer before the reveal | Section 5 response scan; `gateway/tests/test_gateway_games.py::test_no_reply_leaks_secrets`; `mystery/tests`, `quiz/tests` |
| No caching of private data | Every `/api` reply is `Cache-Control: no-store` (set by the page and by the gateway) | `response_scan.py` checks every reply |
| Between services | The games listen on `127.0.0.1` only and refuse any call without the internal secret (constant-time compare) | `shared/arcade.py::from_gateway`; each game's tests |
| No home-made encryption | None. TLS only | This file |
| Know the limit | A player can read their own traffic in the browser's developer tools. That is why the killer, the quiz answer and the hidden suspect facts are never sent at all | Section 5 |

## 2. The HTTPS front door (Caddy)

### Version: Caddy 2.11.9, pinned

The brief asks for Caddy 2.11.9 or newer, using only `reverse_proxy`. **Pinned version: 2.11.9** (released
5 November 2026). Check it with `caddy version`. Why this version, after reading
[Caddy's advisories](https://github.com/caddyserver/caddy/security/advisories):

| Published | Problem | Fixed in | Does it touch AI Arcade? |
|---|---|---|---|
| 2026-06-08 | CVE-2026-52844: on Windows, `file_server` could serve blocked files via an encoded backslash | 2.11.4 | No. We do not use `file_server`. We do run on Windows, so this would have mattered if we had |
| 2026-10-13 | CVE-2026-55458: hop-by-hop headers leaked through the proxy | 2.11.5 | **Yes.** This is in `reverse_proxy`, the one directive we use. 2.11.9 includes the fix |
| 2026-11-04 | Five advisories: `file_server`, `rewrite`, `file` matcher and `php_fastcgi` path-rule bypasses; private keys exposed by `file_server` when the data folder fell back to `./caddy` | 2.11.8 | No. None of those directives are used. Caddy's data folder stays in the user profile (`%AppData%\Caddy`), never in the project folder, and `.gitignore` also ignores a `caddy/` folder in case it ever falls back |

### The Caddyfile

```
arcade.localhost {
	reverse_proxy 127.0.0.1:3100
}
```

That is the whole file. Caddy gives `arcade.localhost` a certificate from its own local certificate
authority (names ending in `.localhost` never use a public one), and turns on the HTTP-to-HTTPS
redirect by itself. HSTS comes from the app, so the Caddyfile needs nothing but `reverse_proxy`.

Behind Caddy every request reaches the page from `127.0.0.1`. To keep per-player rate limits, the
page trusts the last `X-Forwarded-For` entry (the one Caddy wrote) **only** when
`NUXT_TRUST_PROXY=true` and the request came from this computer. `scripts/start_dev.bat` sets it.

### Run it

```bat
caddy version
caddy run
```

Run `caddy run` from the project folder. The **first** time, run it from a terminal opened with
"Run as administrator", and click **Yes** when Windows asks to install the "Caddy Local Authority"
certificate. After that a normal terminal is fine. Open `https://arcade.localhost`.

### HTTPS check result

`python scripts\https_check.py` (Caddy, the page, the gateway, Postgres and Redis running):

```
PASTE THE OUTPUT OF scripts\https_check.py HERE
```

## 3. Proof: a sign-in captured over HTTP and over HTTPS

Tool: Wireshark with Npcap ("Support loopback traffic" ticked), interface
**Adapter for loopback traffic capture**. The account is a throwaway (`wire_demo`) with a test
password made only for this capture. It is not the dev test account and not a real password.

### Over HTTP (`http://localhost:3100`): the password is readable

Capture filter `tcp port 3100`. Display filter `http.request.method == "POST"`. Follow, HTTP Stream on
`POST /api/auth/login`.

![Sign-in over HTTP: the email and password are readable in the request body](docs/security/http-signin.png)

What the screenshot shows: the JSON body `{"email": "...", "password": "..."}` in plain text. Anyone
on the same network path could read it.

### Over HTTPS (`https://arcade.localhost`): the password is not readable

Capture filter `port 443` (TCP and QUIC, in case the browser upgrades to HTTP/3). Display filter
`tls || quic`. Then Edit, Find Packet, String, Packet bytes, searching for the test password.

![Sign-in over HTTPS: only TLS Application Data, and the search for the password finds nothing](docs/security/https-signin.png)

What the screenshot shows: the TLS handshake (TLS 1.3) and then only "Application Data" records. The
search for the password finds no packet.

### Sophos on the test laptop

The laptop used for this capture runs Sophos Endpoint (managed by IT) with HTTPS inspection on. Sophos
decrypts HTTPS inside the computer to scan it, then encrypts it again with its own certificate. Sophos does
not trust Caddy's local certificate authority, so the browser shows "Not secure" for `https://arcade.localhost`
even though the connection is encrypted. This does not change what crosses port 443: the capture still shows
only TLS 1.3 records, and the password search still finds nothing. An exception for `arcade.localhost` has been
requested from IT; with it, the browser sees Caddy's certificate directly.

### Why the HTTPS capture listens only on port 443

Behind Caddy there are two more hops: Caddy to the page (`127.0.0.1:3100`) and the page to the
gateway (`127.0.0.1:8300`). Both are plain HTTP, but they never leave the computer; they exist only
inside the loopback adapter, which no other machine can tap. The brief allows `localhost` for this.
The part that crosses a network (browser to server) is the part on 443, and that part is encrypted.
In a real deployment on several machines, those inner hops would need TLS too (brief 4.4,
"Between services").

## 4. Redirect and HSTS seen in the browser

![Typing http://arcade.localhost lands on https:// with a padlock; DevTools shows 308 and the Strict-Transport-Security header](docs/security/redirect-hsts.png)

## 5. Response scan

Two layers, both looking for: the password, password hashes (`$argon2`), token values and token
hashes, the internal secret, the JWT secret, the model key, the Langfuse and Gmail secrets, the
killer and what the suspects hide, the quiz answer before the reveal, another player's email,
stack traces, and missing `Cache-Control: no-store`.

**Unit level (no network).** `gateway/tests/test_gateway_games.py::TestPrivateTraffic::test_no_reply_leaks_secrets`
signs up two players and scans every reply for the other player's email, the real password hashes and
token hashes from the database, the secrets and `Traceback`. The mystery and quiz tests check the page
views never hold the solution or the answer.

```
PASTE: python -m pytest gateway/tests -k "PrivateTraffic" -v
```

**Live, through HTTPS.** `scripts/response_scan.py` signs in as the dev test account at
`https://arcade.localhost`, plays a short piece of all three games (including a wrong accusation and
a prompt-injection question), sends broken and refused requests, and scans every reply. It reads the
secret values from `.env` to search for them, and never prints them.

```
PASTE THE OUTPUT OF python scripts\response_scan.py HERE
```

## 6. Advisories read, per tool

| Tool | Version floor | Advisories that matter (read 2026-12-04) | Does it touch AI Arcade? | What we did |
|---|---|---|---|---|
| Caddy | 2.11.9 (pinned) | See section 2 | Hop-by-hop leak in `reverse_proxy` | Pinned 2.11.9 |
| Nuxt | `^4.6.2` | July 2026 batch: server-island remote code execution, route-rule bypass, DevTools remote code execution, dev-server path disclosure. October 2026: server islands render `useHeadSafe` input unsanitised (fixed 4.6.2); dev server exposes the generated app secret through Vite file serving | Mostly no: `ssr: false`, no server islands, no route rules, DevTools turned off, dev server bound to `127.0.0.1` | Raised the floor to `^4.6.2` in `web/package.json` |
| Starlette (under FastAPI) | `>=1.1.0` | CVE-2026-48710: a bad Host header poisons `request.url.path` and bypasses path-based checks (fixed 1.0.1). CVE-2026-48818: SSRF through UNC paths in `StaticFiles` on Windows (fixed 1.1.0). CVE-2026-48817, CVE-2026-54282, CVE-2026-54283 | **Yes for 48710**: the gateway decides rate-limit rules from the path. Only the page talks to the gateway, and it builds its own Host, so outside clients cannot send a bad Host, but we still upgrade. 48818: no `StaticFiles`. The Player build serves its pages with its own handler (`player/serve.py`), which refuses drive letters, backslashes, `..` and network paths before touching the disk | Added `starlette>=1.1.0` to every service's `requirements.txt` |
| LangGraph | `langgraph>=1.0.10`, `langgraph-checkpoint>=4.1.1`, `langgraph-checkpoint-sqlite>=3.0.1` | CVE-2025-67644 (SQL injection in the SQLite checkpointer), CVE-2026-28277 (unsafe msgpack loading), CVE-2026-48775 (JsonPlusSerializer rebuilds objects from checkpoint data, fixed 4.1.1) | **Yes**: Midnight Mansion uses `SqliteSaver`. All need write access to the checkpoint file, which only the mystery service has | Raised all three floors in `mystery/requirements.txt` |
| CrewAI | `>=1.0` | March 2026: CodeInterpreter sandbox fallback, RAG-tool SSRF, JSON loader file read. October 2026: CVE-2026-92206 unsafe reflection in agent loading | No: Fridge Wars uses no tools, no code interpreter and no agent files from outside | Kept; `pip-audit` decides if a newer floor is needed |
| Google ADK | `>=2.7.0` | CVE-2026-4810 (ADK Web code injection), CVE-2026-79707 (builder path traversal), the 2.7.0 batch (tool-confirmation forgery and others) | No: we never run `adk web` or the builder; the quiz calls ADK from our own FastAPI app | Raised the floor to 2.7.0 (we use 2.16) |
| LiteLLM | `>=1.83.9` | **March 2026 supply-chain attack**: 1.82.7 and 1.82.8 on PyPI stole credentials. Proxy CVEs (SQL injection, RBAC bypass, SSRF) fixed by 1.83.9 | We use only the LiteLLM SDK inside ADK, not the LiteLLM proxy. The supply-chain attack would have hit us if installed on 24 March 2026 | Floor 1.83.9. Checked `pip show litellm` is not 1.82.7 or 1.82.8 |
| FastAPI | `>=0.115` | No FastAPI-specific advisory; its risk is Starlette (above) | | Covered by the Starlette floor |

## 7. `pip-audit` and `npm audit`

Run in each conda environment, from the project folder:

```bat
python -m pip install pip-audit
python -m pip_audit -r gateway\requirements.txt
python -m pip_audit -r mystery\requirements.txt
python -m pip_audit -r kitchen\requirements.txt
python -m pip_audit -r quiz\requirements.txt
cd web && npm audit --omit=dev
```

| Where | Findings | What we did |
|---|---|---|
| gateway | PASTE | PASTE |
| mystery | PASTE | PASTE |
| kitchen | PASTE | PASTE |
| quiz | PASTE | PASTE |
| web (`npm audit`) | PASTE | PASTE |

## 8. Limits we know about

- The Player build talks over `localhost` on one computer, so it has no TLS. Nothing crosses a network.
  The rule about not returning secrets still applies, and the response scan covers it.
- The Caddy root certificate is trusted only on this computer. Another device on the network would see
  a certificate warning; a real deployment would use a public certificate on a real domain.
- On a computer whose antivirus inspects HTTPS (Sophos on the test laptop), the browser shows the antivirus's
  certificate, not Caddy's, until `arcade.localhost` is excluded. The traffic on the wire stays encrypted.
- HSTS is set for one year on `arcade.localhost`. To undo it in Chrome or Edge, open
  `chrome://net-internals/#hsts` and delete the domain.
