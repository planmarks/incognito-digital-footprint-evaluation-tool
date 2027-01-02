"""Incognito: the web server for the page. The system blocks this program from the internet (see system/incognito.service)."""
import os
import platform
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app import auth
from app.version import VERSION

from . import business as biz
from . import assistant, claude, files, household, incognito, log, notify, reset, scanlog, vault
from .incognito_api import api

auth.AGE = 12 * 3600
WEB = Path(__file__).resolve().parent / "web"
PAGES = {"": WEB / "index.html", **{f.name: f for f in WEB.iterdir() if f.suffix in (".js", ".css")}, **{"fonts/" + f.name: f for f in (WEB / "fonts").glob("*.woff2")}}
HOSTS = {"localhost", "127.0.0.1"}
PORT = 8091


@asynccontextmanager
async def start(_):
    log.add("start", f"Incognito started: {platform.platform()}, Python {platform.python_version()}")
    scanlog.cut_off()
    threading.Thread(target=log.forever, daemon=True).start()
    threading.Thread(target=incognito.forever, daemon=True).start()
    threading.Thread(target=household.forever, daemon=True).start()
    yield
    scanlog.told_to_stop()
    log.add("start", "Incognito stopped")
    try:
        log.flush()
    except (files.Bad, OSError) as e:
        print("log:", type(e).__name__)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=start)


def token(req):
    return req.headers.get("authorization", "").removeprefix("Bearer ")


@app.middleware("http")
async def guard(req: Request, call_next):
    if (urlsplit("//" + req.headers.get("host", "")).hostname or "") not in HOSTS:
        return JSONResponse({"detail": f"Open this page on the computer at http://localhost:{PORT}"}, 403)
    if req.method not in ("GET", "HEAD", "POST"):
        return JSONResponse({"detail": "Not allowed"}, 405)
    path = req.url.path
    if path.startswith("/api/"):
        # the key travels in a header, not a cookie, so no other program on this computer can ever receive it
        if path == "/api/desktop":  # the desktop notifier, with its own key: titles, nothing else
            if not notify.allowed(req.headers.get("x-notify-key", "")):
                return JSONResponse({"detail": "Not allowed"}, 403)
        elif path in ("/api/claude/next", "/api/claude/done"):  # the helper in your desktop session that starts your Claude
            if not notify.allowed(req.headers.get("x-notify-key", "")):
                return JSONResponse({"detail": "Not allowed"}, 403)
        elif path in ("/api/assistant", "/api/assistant/tools"):  # your AI assistant, with its own key, which opens nothing else
            if not assistant.allowed(req.headers.get("x-assistant-key", "")):
                return JSONResponse({"detail": "Incognito does not accept this key. Make a new one in Settings, Assistant."}, 403)
        elif path not in ("/api/login", "/api/reset") and not auth.valid(token(req)):
            return JSONResponse({"detail": "Please log in"}, 401)
        if req.method == "POST":
            size = req.headers.get("content-length", "")
            if not size.isdigit() or int(size) > 3_000_000:
                return JSONResponse({"detail": "Too long"}, 413)
            if not req.headers.get("content-type", "").startswith("application/json"):
                return JSONResponse({"detail": "JSON only"}, 415)
    try:
        r = await call_next(req)
    except Exception as e:
        log.problem(f"{req.method} {path}", e)
        raise
    r.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; "
                                            "img-src blob: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cache-Control"] = "no-store"
    return r


@app.exception_handler(files.Bad)
async def bad(_, e):
    return JSONResponse({"detail": str(e)}, 400)


@app.exception_handler(PermissionError)
async def denied(_, e):
    return JSONResponse({"detail": "This program may not open or change that. Run the installer again to fix file permissions."}, 403)


@app.exception_handler(OSError)
async def broken(_, e):
    return JSONResponse({"detail": f"The disk refused: {e.strerror or type(e).__name__}"}, 500)


class Login(BaseModel):
    password: str = Field(max_length=500)


@app.post("/api/login")
def login(b: Login, req: Request):
    try:
        t = auth.login(b.password, req.client.host)
    except PermissionError:
        raise HTTPException(429, "Too many wrong tries. Wait 5 minutes.")
    if not t:
        raise HTTPException(401, "Wrong password")
    return {"token": t}


class StartOver(BaseModel):
    sure: Literal["RESET"]  # what you typed
    password: str = Field(max_length=500)


@app.post("/api/reset")
def start_over(b: StartOver, req: Request):
    """From the sign-in page, so without a password: who sits at this computer may delete everything, but sees nothing of it."""
    try:
        left = reset.reset(b.password)
    except ValueError as e:
        raise files.Bad(str(e))
    return {"token": auth.login(b.password, req.client.host), "left": left}


class Wipe(BaseModel):
    sure: Literal["DELETE"]  # what you typed


@app.post("/api/wipe")
def wipe(_: Wipe, req: Request):
    """From Settings: the same, but your password stays."""
    try:
        left = reset.reset()
    except files.Bad:
        auth.again(token(req))  # it did not work: you are still signed in
        raise
    return {"token": auth.session(), "left": left}


@app.post("/api/logout")
def logout(req: Request):
    auth.logout(token(req))
    vault.lock()
    return {"ok": True}


# ---------- your own details

class Company(BaseModel):
    name: str = Field("", max_length=300)
    website: str = Field("", max_length=300)
    email: str = Field("", max_length=300)
    registration: str = Field("", max_length=100)
    vat: str = Field("", max_length=100)
    phone: str = Field("", max_length=100)
    address: str = Field("", max_length=300)
    industry: str = Field("", max_length=200)


class Me(BaseModel):
    name: str = Field("", max_length=300)
    email: str = Field("", max_length=300)
    phone: str = Field("", max_length=300)
    address: str = Field("", max_length=300)
    other_emails: list[str] = Field([], max_length=50)
    other_phones: list[str] = Field([], max_length=50)
    usernames: list[str] = Field([], max_length=80)
    other_links: list[str] = Field([], max_length=60)
    known: list[str] = Field([], max_length=50)
    social: dict[str, str] = {}
    companies: list[Company] = Field([], max_length=50)


@app.get("/api/me")
def me():
    return {**biz.me(), "social_names": biz.SOCIAL}


@app.post("/api/me")
def me_save(b: Me):
    biz.save_me(b.model_dump(exclude_unset=True))
    return {"ok": True}


# ---------- the bell and the desktop notifier

class Id(BaseModel):
    id: str = Field(max_length=40)


class Snooze(Id):
    minutes: int = Field(0, ge=0, le=7 * 24 * 60)
    tomorrow: bool = False


class Nothing(BaseModel):
    pass


class Show(BaseModel):
    desktop: Literal["titles", "plain", "off"]


@app.get("/api/notifications")
def notifications():
    return {"items": notify.refresh(), "desktop": notify.running() and notify.settings()["desktop"] != "off"}


@app.get("/api/desktop")
def for_the_desktop():
    return {"items": notify.desktop()}


@app.post("/api/notification/done")
def notification_done(b: Id):
    notify.done(b.id)
    return {"items": notify.refresh()}


@app.post("/api/notification/snooze")
def notification_snooze(b: Snooze):
    notify.snooze(b.id, b.minutes, b.tomorrow)
    return {"items": notify.refresh()}


@app.post("/api/notifications/done")
def notifications_done(_: Nothing):
    notify.done_all()
    return {"items": notify.refresh()}


@app.get("/api/notify/settings")
def notify_settings():
    return {**notify.settings(), "running": notify.running()}


@app.post("/api/notify/settings")
def notify_settings_save(b: Show):
    return {**notify.save_settings(b.desktop), "running": notify.running()}


# ---------- turning Incognito off, where Windows or macOS runs it as a service (app/service.py)

@app.get("/api/power")
def power():
    return {"can": bool(os.environ.get("INCOGNITO_SERVICE")), "where": "Applications" if sys.platform == "darwin" else "the Start menu"}


@app.post("/api/power/off")
def power_off(_: Nothing):
    if not os.environ.get("INCOGNITO_SERVICE"):
        raise HTTPException(404, "Not here")
    if sys.platform == "darwin":
        from app import mac
        if not os.access(mac.SWITCH / "page", os.W_OK):
            raise files.Bad("It could not be turned off. Open “Incognito Setup” in Applications, Utilities, and press Update.")
        log.add("start", "You turned Incognito off")
        threading.Timer(0.7, mac.want, ["off"]).start()  # after this answer has arrived
        return {"ok": True}
    from app import win
    if any([win.stop(name) for name in ("IncognitoCheck", "IncognitoLan")]):
        raise files.Bad("Windows did not allow it. Open Incognito-Setup.exe again, or use “Shut down Incognito” in the Start menu.")
    log.add("start", "You turned Incognito off")
    threading.Timer(0.7, win.stop, ["Incognito"]).start()  # after this answer has arrived
    return {"ok": True}


# ---------- your AI assistant

class Use(BaseModel):
    tool: str = Field(max_length=50)
    args: dict = {}


@app.get("/api/assistant/tools")
def assistant_tools(req: Request):
    return assistant.tools(req.headers.get("x-assistant-key", ""))


@app.post("/api/assistant")
def assistant_use(b: Use, req: Request):
    key = req.headers.get("x-assistant-key", "")
    if b.tool not in assistant.may(key):
        raise HTTPException(404, f"Unknown tool: {b.tool}")
    return {"result": assistant.use(b.tool, b.args, key)}


class Can(BaseModel):
    pages: bool = False
    letters: bool = False
    newsletters: bool = False
    mails: bool = False
    brokers: bool = False
    requests: bool = False


@app.get("/api/assistant/settings")
def assistant_settings():
    return assistant.settings()


@app.post("/api/assistant/settings")
def assistant_save(b: Can):
    return assistant.save(b.model_dump())


@app.post("/api/assistant/connect")
def assistant_connect():
    return assistant.connect()


@app.post("/api/assistant/disconnect")
def assistant_disconnect():
    return assistant.disconnect()


# ---------- your own Claude, started from the page

class On(BaseModel):
    on: bool


class Kind(BaseModel):
    kind: Literal["mail", "pages", "letters", "write"]


class Heard(BaseModel):
    found: bool
    signed_in: bool
    version: str = Field("", max_length=100)
    running: str = Field("", max_length=20)


class Over(BaseModel):
    id: str = Field(max_length=20)
    ok: bool
    said: str = Field("", max_length=1000)


@app.get("/api/claude")
def claude_state():
    return claude.state()


@app.post("/api/claude/settings")
def claude_switch(b: On):
    return claude.switch(b.on)


@app.post("/api/claude/look")
def claude_look(_: Nothing):
    claude.look()
    return {"ok": True}


@app.post("/api/claude/start")
def claude_start(b: Kind):
    return claude.start(b.kind)


@app.post("/api/claude/stop")
def claude_stop(_: Nothing):
    claude.stop()
    return claude.state()


@app.post("/api/claude/next")
def claude_next(b: Heard):
    return claude.hear(b.found, b.signed_in, b.version, b.running)


@app.post("/api/claude/done")
def claude_done(b: Over):
    claude.finished(b.id, b.ok, b.said)
    return {"ok": True}


# ---------- the logs in Settings

class Which(BaseModel):
    what: Literal["system", "requests"]


@app.get("/api/log/{what}")
def log_rows(what: Literal["system", "requests"], problems: bool = False, find: str = "", most: int = 200):
    up = log.flush(collect=True)
    more = {"version": VERSION, "services": log.services(up), "programs": log.programs()} if what == "system" else {}
    return {**log.rows(what, problems, find[:100], min(max(most, 1), 5000)), "days": log.DAYS, **more}


@app.get("/api/log/{what}/export")
def log_export(what: Literal["system", "requests"]):
    return log.export(what)


@app.post("/api/log/clear")
def log_clear(b: Which):
    log.clear(b.what)
    return {"ok": True}


app.include_router(api)


@app.get("/{name:path}")
def page(name: str):
    if name not in PAGES:
        raise HTTPException(404, "Not found")
    return FileResponse(PAGES[name])
