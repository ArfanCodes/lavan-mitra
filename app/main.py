"""SaltSense web app: serves the portal and the JSON API from one origin."""
from __future__ import annotations

import json
import logging
import os
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import config, db, security
from app.routes import auth, market, public, soil, staff, tiles, voice

log = logging.getLogger("saltsense")

app = FastAPI(title="SaltSense", docs_url=None if config.IS_PROD else "/api/docs", redoc_url=None,
              openapi_url=None if config.IS_PROD else "/api/openapi.json")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://tile.openstreetmap.org; "
       "media-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
       "form-action 'self'; object-src 'none'")
MAX_BODY = 64 * 1024
MAX_AUDIO_BODY = 3 * 1024 * 1024
MAX_CARD_BODY = 9 * 1024 * 1024  # Soil Health Card photos and PDFs


class BodyLimit:
    """Reject request bodies over the limit, even when the client sends no Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        limit = (MAX_AUDIO_BODY if path.startswith("/api/voice/stt") else
                 MAX_CARD_BODY if path in ("/api/soil/read-card", "/api/officer/soil/read-card") else MAX_BODY)
        headers = dict(scope.get("headers") or [])
        cl = headers.get(b"content-length")
        if cl is not None and cl.isdigit() and int(cl) > limit:
            return await _too_large(send)
        seen = 0

        async def limited_receive():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await _too_large(send)


class _BodyTooLarge(Exception):
    pass


async def _too_large(send):
    body = json.dumps({"detail": "Request is too large."}).encode()
    await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


app.add_middleware(BodyLimit)
app.add_middleware(GZipMiddleware, minimum_size=800)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    h = response.headers
    h["Content-Security-Policy"] = CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(self), payment=(), usb=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Cross-Origin-Resource-Policy"] = "same-origin"
    if config.IS_PROD:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        h["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/tiles/"):
        pass  # tile route sets its own long cache headers
    elif request.url.path.startswith("/static/"):
        h["Cache-Control"] = "public, max-age=604800"
    if "server" in h:
        del h["server"]
    response.headers["Server-Timing"] = f"app;dur={(time.time() - start) * 1000:.0f}"
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse({"detail": exc.detail if isinstance(exc.detail, str) else "Request failed."}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    msg = first.get("msg", "Check the form and try again.")
    msg = msg.replace("Value error, ", "")
    field = ".".join(str(x) for x in first.get("loc", [])[1:])
    return JSONResponse({"detail": msg, "field": field}, status_code=422)


@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on our side. Try again."}, status_code=500)


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(staff.router)
app.include_router(market.router)
app.include_router(voice.router)
app.include_router(soil.router)
app.include_router(tiles.router)


@app.get("/api/health")
def health():
    db.query_one("SELECT 1")
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


@app.api_route("/", methods=["GET", "HEAD"])
def index():
    return FileResponse(str(config.STATIC_DIR / "index.html"), headers={"Cache-Control": "no-cache"})




DEMO_USERS = [
    ("admin", "Portal Admin", "admin", None),
    ("officer.krishna", "KVK Officer, Krishna", "officer", "krishna"),
    ("officer.wgodavari", "KVK Officer, West Godavari", "officer", "wgodavari"),
    ("officer.ramnad", "KVK Officer, Ramanathapuram", "officer", "ramnad"),
    ("officer.s24pgs", "KVK Officer, South 24 Parganas", "officer", "s24pgs"),
    ("officer.kachchh", "KVK Officer, Kachchh", "officer", "kachchh"),
    ("planner", "District Planning Cell", "planner", None),
    ("nutrition", "Nutrition Programme Lead", "nutrition", None),
]


def bootstrap_users() -> None:
    """Create the first accounts once. Passwords come from the DEMO_ACCOUNTS setting (JSON) or are generated
    and written to a local, git-ignored file. They are never in the code or the repository."""
    if db.query_one("SELECT COUNT(*) AS n FROM users")["n"] > 0:
        return
    supplied = {}
    if os.environ.get("DEMO_ACCOUNTS"):
        supplied = json.loads(os.environ["DEMO_ACCOUNTS"])
    lines = []
    for username, name, role, district in DEMO_USERS:
        pw = supplied.get(username) or security.generate_password()
        db.execute("INSERT INTO users (username, display_name, password_hash, role, district_id, active, created_at) VALUES (?,?,?,?,?,1,?)",
                   (username, name, security.hash_password(pw), role, district, time.time()))
        lines.append(f"{username}\t{pw}\t{role}\t{district or ''}")
    if not supplied:
        path = config.BASE_DIR / "DEMO_ACCOUNTS.local.txt"
        path.write_text("username\tpassword\trole\tdistrict\n" + "\n".join(lines) + "\n", encoding="utf-8")


# Create tables and first accounts at import time (idempotent), so every worker starts ready.
db.init()
bootstrap_users()
