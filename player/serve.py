"""Player build: the gateway and the built Nuxt 4 pages on one local address.

In the Developer build, Nuxt's server passes allowed /api paths to the gateway. The Player build
has no Node, so the pages are built ahead of time (`nuxi generate`, the app is ssr:false) and this
small server does both jobs: the pages at /, the gateway at /api. The browser only ever sees one
origin, so the sign-in cookies work exactly as in development.

    python serve.py --port 3100 --pages <folder with index.html>
"""
import argparse
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP / "gateway"), str(APP / "shared")]

import uvicorn  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

import main as gateway  # noqa: E402  (the gateway's own FastAPI app)

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": "; ".join([
        "default-src 'self'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:", "font-src 'self' data:", "connect-src 'self'", "frame-ancestors 'none'",
        "base-uri 'self'", "form-action 'self'", "object-src 'none'",
    ]),
}


def build(pages: Path) -> FastAPI:
    pages = pages.resolve()
    shell = pages / "200.html" if (pages / "200.html").is_file() else pages / "index.html"
    # Starlette does not run a mounted app's start-up code, so the outer app runs the gateway's.
    site = FastAPI(lifespan=gateway.app.router.lifespan_context, docs_url=None, redoc_url=None, openapi_url=None)

    @site.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    site.mount("/api", gateway.app)

    @site.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"message": "Not found.", "code": "not_found"}, status_code=404)
        # Never let a path reach the disk as a drive letter, a network share or a backslash path
        # (the Windows UNC problem in Starlette's StaticFiles, CVE-2026-48818, is why this is checked first).
        if ":" in path or "\\" in path or path.startswith("/") or ".." in path.split("/"):
            return JSONResponse({"message": "Not found.", "code": "not_found"}, status_code=404)
        target = (pages / path).resolve()
        if path and target.is_file() and pages in target.parents:
            return FileResponse(target)
        if "." in path.rsplit("/", 1)[-1]:   # a missing file such as /_nuxt/old.js: no page shell
            return JSONResponse({"message": "Not found.", "code": "not_found"}, status_code=404)
        return FileResponse(shell, headers={"Cache-Control": "no-cache"})

    return site


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3100)
    parser.add_argument("--pages", type=Path, required=True)
    args = parser.parse_args()
    uvicorn.run(build(args.pages), host="127.0.0.1", port=args.port, log_level="warning",
                server_header=False, proxy_headers=False)


if __name__ == "__main__":
    main()
