"""The online checks for Incognito, as a small program of its own.

The page has no internet, by design. This program has internet but no files: it cannot open
your details or results. The page sends it one thing at a time (an email, a username, a search) and keeps the answers.
Passwords never come here: only the first 5 letters of a password's SHA-1 fingerprint, as Have I Been Pwned asks.

Only Incognito knows the key, so other programs on the computer cannot use this one.
"""
import contextvars
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qs, quote, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import mac, maigretlog, watch, win
from .netguard import FetchError, fetch

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def key():
    """From systemd (LoadCredential), or from the environment when testing."""
    d = os.environ.get("CREDENTIALS_DIRECTORY")
    if d and (Path(d) / "check-key").is_file():
        return (Path(d) / "check-key").read_text().strip()
    return os.environ.get("INCOGNITO_CHECK_KEY", "")


@app.middleware("http")
async def guard(req: Request, call_next):
    k = key()
    if len(k) < 32 or not hmac.compare_digest(req.headers.get("x-check-key", ""), k):
        return JSONResponse({"detail": "Not allowed"}, 403)
    if req.method != "POST" or not req.headers.get("content-type", "").startswith("application/json"):
        return JSONResponse({"detail": "JSON only"}, 415)
    watch.check.set(req.url.path.strip("/"))
    how = {"ok": 0, "lost": 0}
    watch.reach.set(how)
    r = await call_next(req)
    if req.headers.get("x-scan") and r.status_code != 409 and (how["lost"] > how["ok"] or r.status_code in (502, 504)) and not await run_in_threadpool(maigretlog.online):
        return JSONResponse({"detail": "There is no internet."}, 503, {"x-no-internet": "1"})  # the scan waits and asks again
    return r


class Nothing(BaseModel):
    pass


class Since(BaseModel):
    boot: str = Field("", max_length=20)
    after: int = Field(0, ge=0)


@app.post("/pulse")
def pulse(_: Nothing):
    """How this program is and what is at work now, for the System log during a long scan."""
    now = time.time()
    return {"memory": watch.memory(), "running": [{"name": n, "seconds": round(now - t), "note": _answers(d)} for n, t, d in list(_work.values())]}


@app.post("/online")
def online(_: Nothing):
    """Is the internet there? A scan that waits for it asks this."""
    return {"online": maigretlog.online()}


@app.post("/log")
def log(b: Since):
    """What this program did since then, for the logs in Settings. See watch.py for what is noted."""
    return watch.since(b.boot, b.after)


def _get(url, headers=None, kinds=("text/", "xml", "json")):
    """(status, bytes). 200 and 404 are answers; anything else means the site did not say."""
    try:
        return 200, fetch(url, headers=headers, kinds=kinds, seconds=20, max_bytes=2_000_000)[0]
    except FetchError as e:
        return e.status or 0, b""


def _json(url, headers=None):
    s, raw = _get(url, {"Accept": "application/json", **(headers or {})})
    try:
        return s, json.loads(raw) if s == 200 else None
    except ValueError:
        return 0, None


# ---------- passwords: only 5 letters of each fingerprint leave the computer

class Prefixes(BaseModel):
    prefixes: list[str] = Field(max_length=500)


@app.post("/pwned-range")
def pwned_range(b: Prefixes):
    out = {}
    for p in dict.fromkeys(x.upper() for x in b.prefixes):
        if not re.fullmatch(r"[0-9A-F]{5}", p):
            raise HTTPException(400, "Bad prefix")
        s, raw = _get(f"https://api.pwnedpasswords.com/range/{p}", {"Add-Padding": "true"})
        if s != 200:
            raise HTTPException(502, "Have I Been Pwned did not answer. Try again later.")
        out[p] = {line.split(":")[0]: int(line.split(":")[1]) for line in raw.decode().split() if ":" in line and not line.endswith(":0")}
    return out


# ---------- emails

class Email(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    hibp_key: str = Field("", max_length=100)


@app.post("/email-breaches")
def email_breaches(b: Email):
    """Known leaks that held this email. Have I Been Pwned if there is a key (paid), else XposedOrNot (free)."""
    e = b.email.strip().lower()
    if b.hibp_key:
        s, d = _json(f"https://haveibeenpwned.com/api/v3/breachedaccount/{quote(e)}?truncateResponse=false", {"hibp-api-key": b.hibp_key})
        if s == 404:
            return {"source": "Have I Been Pwned", "breaches": []}
        if s == 200 and isinstance(d, list):
            return {"source": "Have I Been Pwned", "breaches": [
                {"name": x.get("Title") or x.get("Name", ""), "domain": x.get("Domain", ""), "date": x.get("BreachDate", ""),
                 "data": x.get("DataClasses", [])[:20]} for x in d]}
        raise HTTPException(502, "Have I Been Pwned did not answer" + (" (check the key)" if s == 401 else "") + ".")
    s, d = _json(f"https://api.xposedornot.com/v1/breach-analytics?email={quote(e)}")
    if s == 404:
        return {"source": "XposedOrNot", "breaches": []}
    if s == 200 and isinstance(d, dict):
        rows = ((d.get("ExposedBreaches") or {}).get("breaches_details")) or []
        return {"source": "XposedOrNot", "breaches": [
            {"name": x.get("breach", ""), "domain": x.get("domain", ""), "date": str(x.get("xposed_date", "")),
             "data": [y.strip() for y in str(x.get("xposed_data", "")).split(";") if y.strip()][:20]} for x in rows if isinstance(x, dict)]}
    s, d = _json(f"https://api.xposedornot.com/v1/check-email/{quote(e)}")
    if s == 404:
        return {"source": "XposedOrNot", "breaches": []}
    if s == 200 and isinstance(d, dict):
        names = [n for group in d.get("breaches") or [] for n in (group if isinstance(group, list) else [group])]
        return {"source": "XposedOrNot", "breaches": [{"name": str(n), "domain": "", "date": "", "data": []} for n in names]}
    raise HTTPException(502, "XposedOrNot did not answer. Try again later.")


@app.post("/email-accounts")
def email_accounts(b: Email):
    """Public places that show this email. Signing-in or password-reset pages are never used: that would send you
    emails and is against those sites' rules."""
    e = b.email.strip().lower()
    out = []
    s, _ = _get(f"https://www.gravatar.com/avatar/{hashlib.md5(e.encode()).hexdigest()}?d=404&s=40", kinds=("image",))
    out.append({"site": "Gravatar (profile picture used on many sites)", "found": {200: True, 404: False}.get(s),
                "url": f"https://gravatar.com/{hashlib.sha256(e.encode()).hexdigest()}"})
    s, d = _json(f"https://api.github.com/search/commits?q=author-email:{quote(e)}&per_page=1",
                 {"Accept": "application/vnd.github+json"})
    n = d.get("total_count") if s == 200 and isinstance(d, dict) else None
    out.append({"site": "GitHub (public code commits with this email)", "found": None if n is None else n > 0,
                "count": n, "url": f"https://github.com/search?q=author-email%3A{quote(e)}&type=commits"})
    return {"accounts": out}


# ---------- usernames: public profile pages and open APIs only

# a page that only asks if you are a robot also answers 200. It says nothing about the account
ROBOT = re.compile(rb"/_fs-ch-|<title>\s*(?:Client Challenge|Just a moment|Attention Required|Checking your browser)", re.I)


def _status(url):
    s, raw = _get(url)
    if s == 200 and len(raw) < 50_000 and ROBOT.search(raw):
        return None
    return {200: True, 404: False, 410: False}.get(s)


def _api(url, test, headers=None):
    s, d = _json(url, headers)
    if s == 404:
        return False
    return None if s != 200 or d is None else bool(test(d))


def _text(url, yes, no):
    s, raw = _get(url)
    if s == 404:
        return False
    if s != 200:
        return None
    return True if yes.encode() in raw else False if no.encode() in raw else None


# (name, profile address, how to check). The address has {u} for the username.
SITES = [
    ("GitHub", "https://github.com/{u}", lambda u: _api(f"https://api.github.com/users/{u}", lambda d: d.get("login"))),
    ("GitLab", "https://gitlab.com/{u}", lambda u: _api(f"https://gitlab.com/api/v4/users?username={u}", lambda d: len(d) > 0)),
    ("Codeberg", "https://codeberg.org/{u}", lambda u: _api(f"https://codeberg.org/api/v1/users/{u}", lambda d: d.get("login"))),
    ("Hacker News", "https://news.ycombinator.com/user?id={u}", lambda u: _api(f"https://hacker-news.firebaseio.com/v0/user/{u}.json", lambda d: d)),
    ("Keybase", "https://keybase.io/{u}", lambda u: _api(f"https://keybase.io/_/api/1.0/user/lookup.json?usernames={u}", lambda d: any(d.get("them") or []))),
    ("Docker Hub", "https://hub.docker.com/u/{u}", lambda u: _api(f"https://hub.docker.com/v2/users/{u}/", lambda d: d.get("username"))),
    ("npm", "https://www.npmjs.com/~{u}", lambda u: _api(f"https://registry.npmjs.org/-/v1/search?text=maintainer:{u}&size=1", lambda d: d.get("total")) or None),  # finds only who published something
    ("Dev.to", "https://dev.to/{u}", lambda u: _api(f"https://dev.to/api/users/by_username?url={u}", lambda d: d.get("username"))),
    ("Hugging Face", "https://huggingface.co/{u}", lambda u: _status(f"https://huggingface.co/api/users/{u}/overview")),
    ("Mastodon (mastodon.social)", "https://mastodon.social/@{u}", lambda u: _api(f"https://mastodon.social/api/v1/accounts/lookup?acct={u}", lambda d: d.get("id"))),
    ("Bluesky", "https://bsky.app/profile/{u}.bsky.social",
     lambda u: {200: True, 400: False}.get(_get(f"https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={u}.bsky.social")[0])),  # 400: no such profile
    ("Telegram", "https://t.me/{u}", lambda u: _text(f"https://t.me/{u}", "tgme_page_title", "tgme_page")),
    ("Steam", "https://steamcommunity.com/id/{u}", lambda u: _text(f"https://steamcommunity.com/id/{u}", "profile_header", "could not be found")),
    ("Chess.com", "https://www.chess.com/member/{u}", lambda u: _api(f"https://api.chess.com/pub/player/{u.lower()}", lambda d: d.get("username"))),
    ("Lichess", "https://lichess.org/@/{u}", lambda u: _api(f"https://lichess.org/api/user/{u}", lambda d: d.get("id") and not d.get("disabled"))),
    ("Speedrun.com", "https://www.speedrun.com/users/{u}", lambda u: _api(f"https://www.speedrun.com/api/v1/users?lookup={u}", lambda d: d.get("data"))),
    ("Duolingo", "https://www.duolingo.com/profile/{u}",
     lambda u: _api(f"https://www.duolingo.com/2017-06-30/users?username={u}&fields=username", lambda d: d.get("users"))),
    ("Minecraft", "https://namemc.com/profile/{u}", lambda u: _api(f"https://api.mojang.com/users/profiles/minecraft/{u}", lambda d: d.get("id"))),
    ("Linktree", "https://linktr.ee/{u}", lambda u: _status(f"https://linktr.ee/{u}")),
    ("SoundCloud", "https://soundcloud.com/{u}", lambda u: _status(f"https://soundcloud.com/{u}")),
    ("Vimeo", "https://vimeo.com/{u}", lambda u: _status(f"https://vimeo.com/{u}")),
    ("Flickr", "https://www.flickr.com/people/{u}", lambda u: _status(f"https://www.flickr.com/people/{u}")),
    ("Dribbble", "https://dribbble.com/{u}", lambda u: _status(f"https://dribbble.com/{u}")),
    ("Kaggle", "https://www.kaggle.com/{u}", lambda u: _status(f"https://www.kaggle.com/{u}")),
    ("About.me", "https://about.me/{u}", lambda u: _status(f"https://about.me/{u}")),
    ("Disqus", "https://disqus.com/by/{u}/", lambda u: _status(f"https://disqus.com/by/{u}/")),
    ("itch.io", "https://{u}.itch.io", lambda u: _status(f"https://{u.lower()}.itch.io")),
    ("Tumblr", "https://{u}.tumblr.com", lambda u: _status(f"https://{u.lower()}.tumblr.com")),
]
# these block automatic checks, so the page gives a link to look yourself
BY_HAND = [("Instagram", "https://www.instagram.com/{u}/"), ("Facebook", "https://www.facebook.com/{u}"), ("X (Twitter)", "https://x.com/{u}"),
           ("TikTok", "https://www.tiktok.com/@{u}"), ("YouTube", "https://www.youtube.com/@{u}"), ("Threads", "https://www.threads.net/@{u}"),
           ("LinkedIn", "https://www.linkedin.com/in/{u}"), ("Pinterest", "https://www.pinterest.com/{u}/"), ("Snapchat", "https://www.snapchat.com/add/{u}"),
           ("Twitch", "https://www.twitch.tv/{u}"), ("Behance", "https://www.behance.net/{u}"), ("Patreon", "https://www.patreon.com/{u}"),
           ("Reddit", "https://www.reddit.com/user/{u}"), ("Wikipedia", "https://en.wikipedia.org/wiki/User:{u}"), ("Medium", "https://medium.com/@{u}"), ("Letterboxd", "https://letterboxd.com/{u}/"),
           ("PyPI", "https://pypi.org/user/{u}/"), ("Last.fm", "https://www.last.fm/user/{u}")]


class Username(BaseModel):
    username: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9._-]+$")


@app.post("/username")
def username(b: Username):
    u = b.username

    def one(site):
        name, page, test = site
        try:
            found = test(u)
        except Exception:  # one odd site must not stop the rest
            found = None
        return {"site": name, "url": page.format(u=u), "found": found}
    here = [contextvars.copy_context() for _ in SITES]  # so that the log knows which check these belong to
    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(lambda c, s: c.run(one, s), here, SITES))
    return {"sites": rows, "by_hand": [{"site": n, "url": p.format(u=u)} for n, p in BY_HAND]}


# ---------- what the web shows

REGIONS = ("wt-wt", "ee-et", "lv-lv", "lt-lt", "fi-fi", "se-sv", "ru-ru", "de-de", "uk-en", "us-en")


class Query(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    region: str = Field("wt-wt", pattern="^(" + "|".join(REGIONS) + ")$")
    service: str = Field("duckduckgo", pattern="^(duckduckgo|brave|serper|tavily)$")
    key: str = Field("", max_length=200, pattern=r"^[\x21-\x7E]*$")  # any printable key, no spaces or newlines (it goes in a request header)


def _real(url):
    """The page behind one of Google's own links. Such a link is another one each time, so a mark on it would be lost."""
    own = lambda x: re.fullmatch(r"(www\.)?google\.[a-z.]{2,6}", urlsplit(x).hostname or "")  # noqa: E731
    try:
        u = urlsplit(url)
        if not own(url) or not u.query or u.path.startswith(("/maps", "/search")):
            return url
        to = next((v[0] for k in ("q", "url") if (v := parse_qs(u.query).get(k)) and re.match(r"https?://", v[0])), "")
        if not to:
            try:
                to = fetch(url, seconds=10)[1]
            except FetchError as e:
                to = e.url  # the page itself may not open, but this is where it is
        return to if urlsplit(to).hostname and not re.search(r"(^|\.)google\.[a-z.]{2,6}$", urlsplit(to).hostname) else url
    except ValueError:
        return url


@app.post("/mentions")
def mentions(b: Query):
    """Pages that a search finds. DuckDuckGo, free; if it asks for a human check we stop and say so. Serper
    (Google's results), Brave and Tavily only with the user's own key."""
    from . import search
    name = {"duckduckgo": "DuckDuckGo", "brave": "Brave Search", "serper": "Serper", "tavily": "Tavily"}[b.service]
    try:
        rows = search._duck(b.query, 30, False, "", b.region) if b.service == "duckduckgo" else search.CALLS[b.service](b.query, 20, False, b.key)
    except FetchError as e:
        human = b.service == "duckduckgo" and e.status in (202, 429)
        spent = e.status in (402, 429, 432, 433) or bool(re.search(r"credit|quota|usage limit", e.why, re.I))  # Tavily has 432 and 433 for it, Serper 400 and a message
        raise HTTPException(503 if human or spent else 502, f"{name} " + (
            "asks for a human check now. Try again later." if human else "did not accept the key." if e.status in (401, 403) else
            "says its limit is used up." if spent else "does not allow this search on its free plan." if "free account" in e.why.lower() else f"refused the search ({e.why or e.status})." if 400 <= e.status < 500 else "did not answer."))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(502, f"{name} did not answer properly.")
    seen, out = set(), []
    for url, title, text in rows:
        url = _real(url) if url else url
        if url and url.startswith("http") and url not in seen:
            seen.add(url)
            out.append({"url": url[:500], "title": (title or "")[:200], "text": (text or "")[:300]})
    time.sleep(7 if b.service == "duckduckgo" else 1.1)  # gently: searches come one after another
    return {"results": out}


@app.post("/news")
def news(b: Query):
    """News articles, from Bing News' public feed: no account or key. It searches inside the articles' text."""
    import html
    from urllib.parse import parse_qs, urlencode, urlsplit
    s, raw = _get("https://www.bing.com/news/search?" + urlencode({"format": "rss", "q": b.query}))
    if s != 200:
        raise HTTPException(502, "Bing News did not answer.")
    out = []
    for x in re.findall(r"<item>(.*?)</item>", raw.decode("utf-8", "replace"), re.S):
        def tag(t, x=x):
            m = re.search(f"<{t}>(.*?)</{t}>", x, re.S)
            return re.sub(r"<[^>]+>|\s+", " ", html.unescape(m[1])).strip() if m else ""
        url = tag("link")
        url = parse_qs(urlsplit(url).query).get("url", [url])[0]  # the address inside Bing's own link
        if url.startswith("http") and len(url) <= 500 and url not in [o["url"] for o in out]:
            out.append({"url": url, "title": tag("title")[:200], "text": tag("description")[:300]})
    time.sleep(2)
    return {"results": out}


class Person(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    country: str = Field("US", pattern="^[A-Z]{2}$")


@app.post("/podcasts")
def podcasts(b: Person):
    """Podcast episodes that name you, from Apple's free directory. No account or key."""
    from urllib.parse import urlencode

    from .pages import _name, fold
    s, d = _json("https://itunes.apple.com/search?" + urlencode({"term": b.name, "entity": "podcastEpisode", "country": b.country, "limit": 50}))
    if s != 200 or not isinstance(d, dict):
        raise HTTPException(502, "Apple's podcast directory did not answer.")
    p, out = _name(b.name), []
    for x in d.get("results", []):
        text = str(x.get("description") or "")
        t = f"{x.get('trackName', '')} · {x.get('collectionName', '')}"
        if str(x.get("trackViewUrl", "")).startswith("http") and p and p.search(fold(t + " " + text)):  # it also returns loose matches
            out.append({"url": x["trackViewUrl"][:500], "title": t[:200], "text": re.sub(r"\s+", " ", text)[:300]})
    return {"results": out}


class Page(BaseModel):
    url: str = Field(min_length=8, max_length=500, pattern="^https?://")
    names: list[str] = Field([], max_length=10)
    terms: list[str] = Field([], max_length=60)
    also: list[str] = Field([], max_length=60)


@app.post("/page")
def page(b: Page):
    """Opens one found page and looks for the name in it. The names are only compared here, never sent to the page."""
    from . import pages
    try:
        raw, final = fetch(b.url, kinds=("text/", "xml", "json", "pdf"), seconds=20, max_bytes=pages.BIG)
    except FetchError as e:
        return {"on": "unknown", "gone": e.status in (404, 410), "why": str(e)[:200]}
    try:
        return {**pages.look(raw, final, b.names, b.terms, b.also), "gone": False, "why": ""}
    except Exception as e:  # odd pages must not stop the rest
        return {"on": "unknown", "gone": False, "why": f"The page could not be read ({type(e).__name__})."}


class Read(BaseModel):
    url: str = Field(min_length=8, max_length=500, pattern="^https?://")


@app.post("/page-text")
def page_text(b: Read):
    """The text of one found page, for the user's own AI assistant to judge it."""
    from . import pages
    try:
        raw, _ = fetch(b.url, kinds=("text/", "xml", "json", "pdf"), seconds=20, max_bytes=pages.BIG)
        title, text = pages.text(raw)
    except FetchError as e:
        return {"title": "", "text": "", "why": str(e)[:200]}
    except Exception as e:  # an odd page
        return {"title": "", "text": "", "why": f"The page could not be read ({type(e).__name__})."}
    return {"title": title[:200], "text": text[:12_000], "why": ""}


# ---------- Sherlock, Maigret, GHunt, user-scanner, theHarvester and SpiderFoot: free OSINT programs, each in its own folder
# They run here, so they too have internet but no files. Only names and emails that passed the checks above are
# given to them, after "--", so nothing can look like an option.

OSINT = Path(os.environ.get("INCOGNITO_OSINT", "/opt/incognito/osint"))
WIN, MAC = os.name == "nt", sys.platform == "darwin"
SAFE_NAME = r"^[A-Za-z0-9_][A-Za-z0-9._-]{1,59}$"


def _home():
    """Where the programs keep their own files: Maigret's site list and GHunt's sign-in."""
    return Path(os.environ.get("STATE_DIRECTORY") or os.environ.get("HOME") or "/tmp")


def _bin(tool):
    p = OSINT / tool / "Scripts" / (tool + ".exe") if WIN else OSINT / tool / "bin" / tool
    return p if p.is_file() else None


def _python(exe):
    """The Python that a program was installed with."""
    return exe.with_name("python.exe" if WIN else "python")


def _env(home, **more):
    base = win.surroundings(home) if WIN else mac.surroundings(home) if MAC else {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    return {**base, "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8", "TERM": "dumb", **more}


def _kill(p):
    """On Windows a program is often started by a small one before it, and both must go."""
    if WIN:
        win.end(p)
    else:
        p.kill()


def _ghunt_signed_in():
    return (_home() / ".malfrats/ghunt/creds.m").is_file()


_ghunt = {"out": False}  # did Google refuse the sign-in the last time?


def _ghunt_who():
    """The Google account that GHunt is signed in with; "" if that was done in a terminal."""
    try:
        return str(json.loads((_home() / ".malfrats/ghunt/who.json").read_text(encoding="utf-8"))["email"])[:200]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


_scans = set()  # the programs of a scan that are at work


_ended = set()  # programs that /stop ended
_work = {}  # {program: (name, when it began, its folder)}, for /pulse


def _answers(folder):
    """How far Maigret is and how the websites answered (see maigretlog.py), as text; "" for other programs."""
    try:
        x = json.loads((Path(folder) / "progress.json").read_text(encoding="utf-8"))
        most = lambda d: ", ".join(f"{'username not allowed there' if k == 'illegal' else k} {v:,}" for k, v in d.items())  # noqa: E731
        return (f"{x['done']:,} of {x['all']:,} sites checked" + (f" ({x['skipped']:,} more left out, they gave no answer the last times)" if x.get("skipped") else "") + (f" ({x['before']:,} done before)" if x.get("before") else "") + f": {x['found']:,} found, {x['absent']:,} not there, {x['unsure']:,} without a clear answer" + (f" ({most(x['why'])})" if x["why"] else "")
                + (f", refusals by number: {', '.join(f'{k} x {v:,}' for k, v in x['http'].items())}" if x["http"] else "") + (f", memory {x['mb']:,} MB" if x.get("mb") else "")
                + (", certificates are loaded for every site again, a new version of Maigret may need a change here" if x.get("each") else "") + ("; it stopped because the internet was gone" if x.get("gone") else ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def _cause(before, code):
    """Why the computer ended a program, or "" if it ended by itself."""
    killed = watch.memory().get("killed", 0) - before.get("killed", 0)
    return "it was ended because the memory of the online helper ran out" if killed > 0 else f"something else on the computer ended it (signal {-code})" if code and code < 0 else ""


def _note(folder, before, code):
    """What the log says about a program that ended: its numbers, and if the computer ended it."""
    return "; ".join(filter(None, [_answers(folder), _cause(before, code)]))


def _run(cmd, out_dir, seconds, done=None, feed=None):
    """(exit code, last lines of output). The program gets a clean environment and an empty folder. done(what it said): tells if it did its
    work, for a program whose exit code does not. feed: what it reads from stdin."""
    import subprocess
    began, name, mem = time.time(), _name(cmd), watch.memory()
    p = subprocess.Popen([str(c) for c in cmd], cwd=out_dir, env=_env(_home(), NO_COLOR="1"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL if feed is None else subprocess.PIPE, creationflags=win.QUIET if WIN else 0)
    watch.reached(lost=1)  # how it went online is not known here, so a scan looks if the internet is still there
    _scans.add(p)
    _work[p] = name, began, out_dir
    try:
        out, err = p.communicate(None if feed is None else feed.encode(), timeout=seconds)
    except subprocess.TimeoutExpired:
        _kill(p)
        p.wait()
        watch.program(name, began, p.returncode, late=True, note=_answers(out_dir))
        raise HTTPException(504, "It took too long and was stopped.")
    finally:
        _scans.discard(p)
        _work.pop(p, None)
    if p in _ended:
        _ended.discard(p)
        watch.program(name, began, p.returncode, stopped=True, note=_answers(out_dir))
        raise HTTPException(409, "The scan was stopped.")
    said = (out + err).decode("utf-8", "replace")[-2000:]
    note = _note(out_dir, mem, p.returncode)
    watch.program(name, began, 0 if done and done(said) else p.returncode, out=said, note=note)
    # what it printed last is not why it ended, if the computer ended it. This also reaches the page when the helper itself goes down right after
    return p.returncode, said + (f"\n{note}" if p.returncode and _cause(mem, p.returncode) else "")


def _name(cmd):
    """The program behind a command, by the folder that the installer gave it."""
    try:
        return Path(cmd[0]).relative_to(OSINT).parts[0]
    except (ValueError, IndexError):
        return Path(cmd[0]).name


def _run_all(cmd, cwd, seconds, env):
    """(all it printed, was it stopped). For a program that starts others: when the time is over, they are stopped too and what
    was printed until then is kept."""
    import signal
    import subprocess
    import tempfile
    began = time.time()
    with tempfile.TemporaryFile() as out:
        p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=_env(cwd, PYTHONUNBUFFERED="1", **env), stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True, creationflags=win.QUIET if WIN else 0)
        late = False
        try:
            p.wait(seconds)
        except subprocess.TimeoutExpired:
            late = True
        code = p.poll()  # before what it left behind is ended
        if hasattr(os, "killpg"):
            try:
                os.killpg(p.pid, signal.SIGKILL)  # also what it left behind
            except (ProcessLookupError, PermissionError):
                pass
        else:
            _kill(p)
        p.wait()
        out.seek(0)
        said = out.read(30_000_000).decode("utf-8", "replace")
        watch.program(_name(cmd), began, code, late=late, out=said)
        return said, late


@app.post("/tools")
def tools(_: Nothing):
    return {"sherlock": bool(_bin("sherlock")), "maigret": bool(_bin("maigret")), "ghunt": bool(_bin("ghunt")),
            "userscanner": bool(_bin("user-scanner")), "holehe": bool(_bin("holehe")), "harvester": bool(_bin("theHarvester")), "spiderfoot": _spiderfoot() is not None,
            **({"ghunt_signed_in": True, "ghunt_who": _ghunt_who(), "ghunt_out": _ghunt["out"]} if _bin("ghunt") and _ghunt_signed_in() else {"ghunt_signed_in": False})}


_stops = [0]  # how often you stopped a scan


@app.post("/stop")
def stop(_: Nothing):
    """Ends the programs of a scan that are at work."""
    _stops[0] += 1
    now = list(_scans)
    for p in now:
        _ended.add(p)
        _kill(p)
    return {"stopped": len(now)}


class Tool(BaseModel):
    username: str = Field(min_length=2, max_length=60, pattern=SAFE_NAME)
    all: bool = False
    trim: bool = False  # Sherlock: leave out the sites Maigret also covers (set when a scan runs both)
    leave: list[Annotated[str, Field(max_length=200)]] = Field([], max_length=60_000)  # Maigret: sites that are done


def _sherlock_only():
    """The Sherlock-only site names the installer worked out, or None if there is no map (then Sherlock runs in full)."""
    f = OSINT / "sherlock_only.json"
    if not f.is_file():
        return None
    try:
        v = json.loads(f.read_text(encoding="utf-8")).get("sites")
    except (ValueError, OSError):
        return None
    return [s for s in v if isinstance(s, str)] if isinstance(v, list) else None


def _need(tool):
    b = _bin(tool)
    if not b:
        raise HTTPException(409, f"{tool.title()} is not installed. Run the installer again.")
    return b


@app.post("/sherlock")
def sherlock(b: Tool):
    """nobody: addresses that Sherlock found, but that are left out. any: those of them where the site says yes to every name."""
    import csv
    import tempfile
    exe = _need("sherlock")
    only = _sherlock_only() if b.trim else None  # None: no map, run every site; a list: only these
    if only is not None and not only:
        return {"checked": 0, "sites": []}  # Maigret already covers every Sherlock site
    sites_arg = [a for name in (only or []) for a in ("--site", name)]
    with tempfile.TemporaryDirectory() as d:
        _, log = _run([exe, "--csv", "--print-all", "--no-color", "--timeout", "15", "-fo", "out", *sites_arg, "--", b.username], d, 900)
        f = Path(d) / "out" / f"{b.username}.csv"
        if not f.is_file():
            raise HTTPException(502, "Sherlock did not finish." + (" " + log.strip().splitlines()[-1][:200] if log.strip() else ""))
        rows = list(csv.DictReader(f.open(encoding="utf-8", newline="")))
        yes, anybody = [r.get("name", "") for r in rows if r.get("exists") == "Claimed"], set()
        if yes:  # the same sites once more, for a name that nobody has: what says yes to that too says it to everybody
            nobody = maigretlog.made_up()
            try:
                _run([exe, "--csv", "--print-all", "--no-color", "--timeout", "15", "-fo", "out", *[a for name in yes for a in ("--site", name)], "--", nobody], d, 120)
                with (Path(d) / "out" / f"{nobody}.csv").open(encoding="utf-8", newline="") as f:
                    anybody = {r.get("name", "") for r in csv.DictReader(f) if r.get("exists") == "Claimed"}
            except (HTTPException, OSError) as e:  # then everything that was found counts, unless you stopped the scan
                if getattr(e, "status_code", 0) == 409:
                    raise
    found = {"Claimed": True, "Available": False}
    sites = [{"site": r.get("name", "")[:100], "url": r.get("url_user", "")[:500], "found": found.get(r.get("exists", ""))} for r in rows]
    sites = [s for s in sites if s["found"] is not False and s["url"].startswith("http")]
    real, false = _look_again([s for s in sites if s["site"] in anybody], b.username)
    sites, none = _without_nobody([s for s in sites if s["site"] not in anybody])
    return {"checked": len(rows), "sites": sites + real, "nobody": false + none, "any": false}


# what the title or the heading of a page says when there is no account
NOBODY = re.compile(r"^\W*(?:error\W*)?404\b|^\W*not found\W*$|\bno such (?:user|page|account|member)\b"
                    r"|\b(?:page|user|profile|account|member|channel)\W+(?:(?:was|is|could|can|has)\W+)?not\W+(?:be\W+|been\W+)?(?:found|exist)"
                    r"|\b(?:page|user|profile|account|member)\b.{0,40}\b(?:does not|doesn.?t|do not|don.?t) exist", re.I)
PRIVATE = {"dribbble.com"}  # these also answer 404 for an account that is there, but not public
_opened = {}  # {address: (when, does it show that there is no account)}: Sherlock and Maigret often find the same one


def _heads(raw):
    """The title and the first heading of a page, as text."""
    import html
    text = raw.decode("utf-8", "replace")
    found = [re.search(rf"<{t}\b[^>]*>(.{{0,2000}}?)</{t}", text, re.S | re.I) for t in ("title", "h1")]
    return [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", m[1])).split()) if m else "" for m in found]


def _nobody(url):
    """Does the page say that there is no account? Not when it says nothing: a refusal, a robot check or no answer."""
    was = _opened.get(url)
    if was and time.time() - was[0] < 3600:
        return was[1]
    s, raw = _get(url)
    if s in (404, 410):
        no = (urlsplit(url).hostname or "").removeprefix("www.") not in PRIVATE
    else:
        no = any(NOBODY.search(h) for h in _heads(raw))
    if len(_opened) > 5000:
        _opened.clear()
    _opened[url] = time.time(), no
    return no


def _differs(url, name):
    """For a site that says yes to every name: is the page of this name clearly another one than that of a name that nobody has?"""
    other = maigretlog.made_up()
    twin = re.sub(re.escape(name), other, url, flags=re.I)
    if twin == url:
        return False
    s, raw = _get(url)
    if s != 200 or ROBOT.search(raw) or any(NOBODY.search(h) for h in _heads(raw)):
        return False
    s, blank = _get(twin)
    if s in (404, 410):
        return True
    if s != 200 or ROBOT.search(blank):
        return False
    a, b = _heads(raw)[0], _heads(blank)[0]
    # the title must name the account, as a page that changes by itself also has another title each time
    return max(len(raw), len(blank)) > 1.5 * min(len(raw), len(blank)) or name.lower() in a.lower() and name.lower() not in b.lower() and re.sub(re.escape(name), "", a, flags=re.I) != re.sub(other, "", b, flags=re.I)


def _look_again(sites, name, seconds=60):
    """(those with an account after all, the addresses of the others), of what was found at sites that say yes to every name"""
    stops, end = _stops[0], time.monotonic() + seconds

    def look(s):
        try:
            return _stops[0] == stops and time.monotonic() < end and _differs(s["url"], name)
        except Exception:  # one odd page must not stop the rest
            return False
    here = [contextvars.copy_context() for _ in sites]
    with ThreadPoolExecutor(6) as pool:
        yes = list(pool.map(lambda c, s: c.run(look, s), here, sites))
    return [s for s, y in zip(sites, yes) if y], [s["url"] for s, y in zip(sites, yes) if not y]


def _without_nobody(sites, seconds=150):
    """(the sites, the addresses that were left out). It opens each found account as you would, and leaves out those whose page says that
    there is none. What was not opened in time, or after you stopped the scan, stays."""
    urls, stops, end = list(dict.fromkeys(s["url"] for s in sites if s["found"] is True)), _stops[0], time.monotonic() + seconds

    def look(url):
        try:
            return _stops[0] == stops and time.monotonic() < end and _nobody(url)
        except Exception:  # one odd page must not stop the rest
            return False
    here = [contextvars.copy_context() for _ in urls]
    with ThreadPoolExecutor(6) as pool:
        out = {u for u, no in zip(urls, pool.map(lambda c, u: c.run(look, u), here, urls)) if no}
    return [s for s in sites if s["url"] not in out], sorted(out)


def _short(v):
    return str(v)[:200]


@app.post("/maigret")
def maigret(b: Tool):
    """Never with --cloudflare-bypass or disabled sites: no getting around bot checks. gone: the internet went away before it was ready.
    done: the sites that need not be searched again, for the run that goes on after this one. nobody, any: as for Sherlock."""
    import tempfile
    exe = _need("maigret")
    scope = ["-a"] if b.all else ["--top-sites", "500"]
    with tempfile.TemporaryDirectory() as d:
        if b.leave:
            (Path(d) / "leave.json").write_text(json.dumps(b.leave), encoding="utf-8")
        _, log = _run([_python(exe), "-I", Path(__file__).with_name("maigretlog.py"), "-J", "simple", "-fo", "out", "--no-color", "--no-progressbar", "--no-recursion", "--timeout", "15",
                       *scope, "--", b.username], d, 3600 if b.all else 1800)  # the full 10,000-site sweep needs much longer
        f = Path(d) / "out" / f"report_{b.username}_simple.json"
        if not f.is_file():
            raise HTTPException(502, "Maigret did not finish." + (" " + log.strip().splitlines()[-1][:200] if log.strip() else ""))
        data = json.loads(f.read_text(encoding="utf-8"))
        try:
            x = json.loads((Path(d) / "progress.json").read_text(encoding="utf-8"))
            away, gone = int(x["skipped"]), bool(x.get("gone"))
        except (OSError, ValueError, KeyError, TypeError):
            away, gone = 0, False
        done = [] if b.all and not gone else sorted(maigretlog._read(Path(d) / "done.json"))
        try:
            anybody = [{"site": _short(n)[:100], "url": str(url)[:500], "found": True, "info": {}} for n, url in json.loads((Path(d) / "anybody.json").read_text(encoding="utf-8")).items()]
        except (OSError, ValueError, AttributeError):
            anybody = []
    watch.reached(ok=2)  # it looks for itself if the internet is there
    sites = []
    for name, r in data.items() if isinstance(data, dict) else []:
        st = (r.get("status") or {}) if isinstance(r, dict) else {}
        if not isinstance(st, dict) or st.get("status") != "Claimed":
            continue
        ids = st.get("ids") or {}
        info = {k: _short(v) for k, v in list(ids.items())[:12] if not k.startswith("_") and v not in (None, "")} if isinstance(ids, dict) else {}
        tags = [t[:30] for t in st.get("tags") or [] if isinstance(t, str)][:10] if isinstance(st.get("tags"), list) else []  # what type of site it is
        sites.append({"site": _short(name)[:100], "url": str(st.get("url") or r.get("url_user") or "")[:500], "found": True, "info": info, **({"tags": tags} if tags else {})})
    sites, none = [s for s in sites if s["url"].startswith("http")], []
    if not gone:
        sites, none = _without_nobody(sites)
    real, false = _look_again([x for x in anybody if x["url"].startswith("http")], b.username)
    return {"sites": sites + real, "skipped": away, "gone": gone, "done": done, "nobody": false + none, "any": false}


# ---------- newsletters

class Leave(BaseModel):
    url: str = Field(min_length=12, max_length=4000, pattern=r"^https://")


@app.post("/unsubscribe")
def unsubscribe(b: Leave):
    """The one-click request of RFC 8058, as mail programs send it: a fixed text, no cookies, no redirects. why: "" if the sender took it."""
    try:
        fetch(b.url, headers={"Content-Type": "application/x-www-form-urlencoded"}, body=b"List-Unsubscribe=One-Click", kinds=("",), seconds=30)
    except FetchError as e:
        if e.status not in (201, 202, 204):
            return {"why": str(e)[:200]}
    return {"why": ""}


class GEmail(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9._%+][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _pick(d, *path):
    for p in path:
        d = d.get(p) if isinstance(d, dict) else None
    return d


@app.post("/ghunt")
def ghunt(b: GEmail):
    """What a Google account behind this email shows to others: name, picture, Maps reviews, public calendar."""
    import tempfile
    exe = _need("ghunt")
    if not _ghunt_signed_in():
        raise HTTPException(409, "GHunt is not signed in to Google yet. Sign it in under Settings, Scans.")
    with tempfile.TemporaryDirectory() as d:
        nobody = lambda said: "wasn't found" in said or "does not match a public Google Account" in said  # noqa: E731 - then it ends with code 1
        _, log = _run([_python(exe), "-I", Path(__file__).with_name("ghuntfix.py"), "email", "--json", "out.json", "--", b.email.lower()], d, 300, done=nobody)
        f = Path(d) / "out.json"
        if not f.is_file():
            if nobody(log):
                _ghunt["out"] = False
                return {"found": False}
            last = (log.strip().splitlines() or [""])[-1]
            if re.match(r"[\w.]*(Error|Exception)\b", last):  # it broke down. Its sign-in may be fine, and it always prints the word session
                raise HTTPException(502, f"GHunt itself stopped with an error ({last[:120]}). Your Google sign-in is not the problem.")
            if "session" in log.lower() or "credentials" in log.lower():
                _ghunt["out"] = True
                raise HTTPException(409, "GHunt's Google sign-in has run out. Sign in again under Settings, Scans.")
            raise HTTPException(502, "GHunt did not finish.")
        _ghunt["out"] = False
        data = json.loads(f.read_text(encoding="utf-8"))
        m = Path(d) / "missed.json"  # see ghuntfix.py
        missed = json.loads(m.read_text(encoding="utf-8")) if m.is_file() else []
    p = _pick(data, "PROFILE_CONTAINER") or {}
    prof = p.get("profile") or {}
    maps = p.get("maps") or {}
    photo = _pick(prof, "profilePhotos", "PROFILE") or {}
    stats = maps.get("stats") if isinstance(maps.get("stats"), dict) else {}
    count = lambda *names: sum(stats[n] for n in names if isinstance(stats.get(n), int))  # noqa: E731
    did = lambda part, value: None if part in missed else value  # noqa: E731 - None: Google did not say
    return {"found": True,
            "id": _short(prof.get("personId", "")),
            "name": _short(_pick(prof, "names", "PROFILE", "fullname") or ""),
            "own_photo": photo.get("isDefault") is False,
            "photo": _short(photo.get("url", "")) if photo.get("isDefault") is False else "",
            "last_edit": _short(_pick(prof, "sourceIds", "PROFILE", "lastUpdated") or ""),
            "services": [_short(x) for x in (_pick(prof, "inAppReachability", "PROFILE", "apps") or [])][:30],
            "maps_reviews": did("maps", len(maps.get("reviews") or []) or count("Reviews", "Ratings")), "maps_photos": did("maps", len(maps.get("photos") or []) or count("Photos")),
            "calendar": did("calendar", bool(p.get("calendar"))), "games": did("games", bool(p.get("play_games"))),
            "maps": f"https://www.google.com/maps/contrib/{quote(str(prof.get('personId', '')))}" if prof.get("personId") else ""}


class GCode(BaseModel):
    code: str = Field(pattern=r"^oauth2_4/[A-Za-z0-9_./~+=-]{10,2000}$")


@app.post("/ghunt-login")
def ghunt_login(b: GCode):
    """Signs GHunt in with the code that Google's sign-in page left in your browser. See ghuntlogin.py."""
    import tempfile
    exe = _need("ghunt")
    with tempfile.TemporaryDirectory() as d:
        _run([_python(exe), "-I", Path(__file__).with_name("ghuntlogin.py")], d, 120, feed=b.code)
        try:
            got = json.loads((Path(d) / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise HTTPException(502, "GHunt could not sign in. The System log in Settings says more.")
    why = f" ({got['why']})" if got.get("why") else ""
    if got.get("error") == "refused":
        raise HTTPException(400, f"Google did not accept the code{why}. It works only once and only for a few minutes. Open Google's page again and copy the new one.")
    if got.get("error") == "offline":
        raise HTTPException(502, f"Google could not be reached{why}. Check the internet and try again.")
    if got.get("error"):
        raise HTTPException(502, f"Google accepted the code, but did not let GHunt in{why}. Get a new code and try again, or use another Google account.")
    _ghunt["out"] = False
    (_home() / ".malfrats/ghunt/who.json").write_text(json.dumps({"email": got["email"]}), encoding="utf-8")
    return {"email": got["email"], "name": got["name"]}


@app.post("/ghunt-logout")
def ghunt_logout(_: Nothing):
    """Forgets GHunt's Google sign-in."""
    was = _ghunt_signed_in()
    for n in ("creds.m", "who.json"):
        (_home() / ".malfrats/ghunt" / n).unlink(missing_ok=True)
    _ghunt["out"] = False
    return {"was": was}


@app.post("/user-scanner")
def user_scanner(b: GEmail):
    """At which of about 150 sites an email has an account. See emailscan.py for what is left out."""
    import tempfile
    exe = _need("user-scanner")
    with tempfile.TemporaryDirectory() as d:
        _, log = _run([_python(exe), "-I", Path(__file__).with_name("emailscan.py"), b.email.lower(), Path(d) / "out.json"], d, 600)
        f = Path(d) / "out.json"
        if not f.is_file():
            raise HTTPException(502, "user-scanner did not finish." + (" " + log.strip().splitlines()[-1][:200] if log.strip() else ""))
        got = json.loads(f.read_text(encoding="utf-8"))
    sites = [{"site": x["site"][:100], "url": x["url"][:500], "found": True} for x in got["sites"] if x["status"] == "Registered" and x["url"].startswith("http")]
    return {"checked": sum(1 for x in got["sites"] if x["status"] in ("Registered", "Not Registered")), "unsure": sum(1 for x in got["sites"] if x["status"] not in ("Registered", "Not Registered")),
            "left_out": got["left_out"], "sites": sites}


@app.post("/holehe")
def holehe(b: GEmail):
    """At which of about 120 sites an email is registered, by Holehe. It gives no profile address, only that the site has an account for this email."""
    import csv
    import tempfile
    exe = _need("holehe")
    with tempfile.TemporaryDirectory() as d:
        _, log = _run([exe, "--no-color", "--no-clear", "-C", "--", b.email.lower()], d, 600, done=lambda said: any(Path(d).glob("*.csv")))  # it ends with code 1 when all went well
        out = list(Path(d).glob("*.csv"))  # -C writes one CSV into the working folder; its name carries the email and the time
        if not out:
            raise HTTPException(502, "Holehe did not finish." + (" " + log.strip().splitlines()[-1][:200] if log.strip() else ""))
        rows = list(csv.DictReader(out[0].open(encoding="utf-8", newline="")))
    yes = lambda v: str(v).strip().lower() == "true"  # noqa: E731
    sites = [{"site": (_short(r.get("name") or r.get("domain") or "")[:100]).capitalize(), "url": "https://" + str(r.get("domain") or "").strip().lower()[:200], "found": True}
             for r in rows if yes(r.get("exists")) and (r.get("domain") or "").strip()]
    return {"checked": len(rows), "sites": [s for s in sites if re.fullmatch(r"https://[a-z0-9.-]+", s["url"])]}


# ---------- infected computers: was the password of this email copied from a computer by a virus?

@app.post("/stealers")
def stealers(b: GEmail):
    """Hudson Rock keeps a list of computers that password-stealing viruses have emptied. Only the email is sent. Their answer also
    has parts of passwords and logins and the computer's address; those stop here."""
    s, d = _json(f"https://cavalier.hudsonrock.com/api/json/v2/osint-tools/search-by-email?email={quote(b.email.lower(), safe='')}")
    if s == 404:
        d = {"stealers": []}
    elif s == 429:
        raise HTTPException(409, "Hudson Rock allows no more questions now. Try again later.")
    if not isinstance(d, dict) or not isinstance(d.get("stealers"), list):
        raise HTTPException(502, "Hudson Rock did not answer. Try again later.")

    def n(x, k):
        return x[k] if isinstance(x.get(k), int) else 0
    return {"computers": [{"date": _short(x.get("date_compromised") or "")[:10], "virus": _short(x.get("stealer_family") or "")[:60],
                           "computer": _short(x.get("computer_name") or "")[:80], "system": _short(x.get("operating_system") or "")[:80],
                           "sites": n(x, "total_user_services"), "work": n(x, "total_corporate_services")}
                          for x in d["stealers"][:20] if isinstance(x, dict)]}


# ---------- old copies of a page in the Internet Archive

class OldPage(BaseModel):
    url: str = Field(min_length=8, max_length=500, pattern=r"^https?://\S+$")


@app.post("/archive")
def archive(b: OldPage):
    """{found, first, last, link}: the oldest and the newest copy. found is None when the Archive did not say."""
    def ask(when):
        s, d = _json(f"https://archive.org/wayback/available?url={quote(b.url, safe='')}&timestamp={when}")
        if s != 200 or not isinstance(d, dict) or not isinstance(d.get("archived_snapshots"), dict) or d.get("error"):
            return None  # its own time limit also looks like an empty answer
        x = d["archived_snapshots"].get("closest") or {}
        return x if x.get("available") and re.fullmatch(r"\d{14}", str(x.get("timestamp"))) and str(x.get("url", "")).startswith(("http://web.archive.org/", "https://web.archive.org/")) else {}
    new = ask(time.strftime("%Y%m%d"))
    if new is None:
        time.sleep(2)
        new = ask(time.strftime("%Y%m%d"))
    if new is None:
        return {"found": None}
    if not new:
        return {"found": False}
    old = ask("19960101") or new
    day = lambda x: f"{x['timestamp'][:4]}-{x['timestamp'][4:6]}-{x['timestamp'][6:8]}"  # noqa: E731
    return {"found": True, "first": day(old), "last": day(new), "link": new["url"].replace("http://", "https://", 1)[:700]}


# ---------- your own company's domain, from public lists only: nothing here opens or tests the company's website

class Domain(BaseModel):
    domain: str = Field(min_length=4, max_length=100, pattern=r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")


HARVEST = "crtsh,certspotter,commoncrawl,urlscan,waybackarchive"  # public lists that need no key and allow programs
FEET = "sfp_dnsresolve,sfp_dnsraw,sfp_urlscan,sfp_threatminer,sfp_github,sfp_searchcode,sfp_pgp,sfp_whois,sfp_email,sfp_similar"


def _under(host, domain):
    return host == domain or host.endswith("." + domain)


@app.post("/harvester")
def harvester(b: Domain):
    import tempfile
    exe = _need("theHarvester")
    with tempfile.TemporaryDirectory() as d:
        _, log = _run([exe, "-d", b.domain, "-b", HARVEST, "-q", "-f", Path(d) / "out.json"], d, 900)
        f = Path(d) / "out.json"
        if not f.is_file():
            raise HTTPException(502, "theHarvester did not finish." + (" " + log.strip().splitlines()[-1][:200] if log.strip() else ""))
        got = json.loads(f.read_text(encoding="utf-8"))
    hosts = {str(h).split(":")[0].lower().strip().removeprefix("*.").rstrip(".") for h in got.get("hosts") or []}
    return {"hosts": sorted(h for h in hosts if _under(h, b.domain))[:1000], "emails": sorted({str(e).lower()[:200] for e in got.get("emails") or [] if "@" in str(e)})[:300],
            "links": sorted({str(u)[:500] for u in got.get("interesting_urls") or [] if str(u).startswith("http")})[:300]}


def _spiderfoot():
    p, sf = OSINT / ("spiderfoot/venv/Scripts/python.exe" if WIN else "spiderfoot/venv/bin/python"), OSINT / "spiderfoot/app/sf.py"
    return (p, sf) if p.is_file() and sf.is_file() else None


def _objects(text):
    """Every {...} in SpiderFoot's output, also when it was stopped in the middle."""
    read, i, out = json.JSONDecoder(), 0, []
    while (i := text.find("{", i)) >= 0:
        try:
            x, i = read.raw_decode(text, i)
            out.append(x)
        except ValueError:
            i += 1
    return out


@app.post("/spiderfoot")
def spiderfoot(b: Domain):
    import tempfile
    exe = _spiderfoot()
    if not exe:
        raise HTTPException(409, "SpiderFoot is not installed. Run the installer again.")
    with tempfile.TemporaryDirectory() as d:
        env = {"HOME": d, "USERPROFILE": d, "SPIDERFOOT_DATA": d, "SPIDERFOOT_CACHE": d + "/cache", "SPIDERFOOT_LOGS": d + "/logs"}
        text, late = _run_all([*exe, "-s", b.domain, "-m", FEET, "-o", "json", "-q"], exe[1].parent, 1200, env)
    got = {}
    for x in _objects(text):
        v = str(x.get("data") or "").strip()
        if v and v not in got.setdefault(str(x.get("type")), []):
            got[x["type"]].append(v)
    if not got:
        raise HTTPException(502, "SpiderFoot " + ("took too long and was stopped." if late else "did not finish."))
    names = [h.lower() for k in ("Internet Name", "Internet Name - Unresolved") for h in got.get(k, [])]
    repos = [m.group(0) for v in got.get("Public Code Repository", []) if (m := re.search(r"https?://[^\s<>\"]+", v))]
    return {"hosts": sorted({h for h in names if _under(h, b.domain)})[:1000],
            "emails": sorted({e.lower()[:200] for k in ("Email Address", "Email Address - Generic") for e in got.get(k, []) if "@" in e})[:300],
            "similar": sorted({x.lower()[:200] for x in got.get("Similar Domain", [])})[:200], "code": sorted({r[:300] for r in repos})[:100], "late": late}


# ---------- smart home: known flaws of a device, by its maker and model

NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
_nvd = {"lock": threading.Lock(), "last": 0.0}
_kev = {"lock": threading.Lock(), "time": 0.0, "rows": []}
NVD_GAP = 6.2  # seconds between questions: the NVD allows 5 in 30 seconds


def _big(url):
    try:
        return json.loads(fetch(url, headers={"Accept": "application/json"}, kinds=("json",), seconds=75, max_bytes=20_000_000)[0])
    except (FetchError, ValueError):
        return None


def _ask_nvd(words, start=0):
    with _nvd["lock"]:
        time.sleep(max(0, _nvd["last"] + NVD_GAP - time.monotonic()))
        d = _big(f"{NVD}?keywordSearch={quote(words)}&resultsPerPage=200&startIndex={start}&noRejected")
        _nvd["last"] = time.monotonic()
    if not isinstance(d, dict):
        raise HTTPException(502, "The list of known flaws (NVD) did not answer. Try again later.")
    return d


def attacked():
    """CISA's list of flaws that are used in real attacks. The whole list is downloaded, so CISA does not learn what you own."""
    with _kev["lock"]:
        if time.time() - _kev["time"] > 6 * 3600:
            d = _big(KEV)
            if isinstance(d, dict) and d.get("vulnerabilities"):
                _kev.update(time=time.time(), rows=d["vulnerabilities"])
        return _kev["rows"]


def _words(t):
    return re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", t.lower())


def _has(text, words):
    return all(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text) for w in words)


def _flaw(c, words):
    text = next((x["value"] for x in c.get("descriptions", []) if x.get("lang") == "en"), "")
    if not _has(text.lower(), words):  # the NVD also finds parts of words: C7 in C70
        return None
    best = {}
    for k in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        if (c.get("metrics") or {}).get(k):
            best = c["metrics"][k][0].get("cvssData") or {}
            break
    fixed = []
    for m in (m for a in c.get("configurations", []) for n in a.get("nodes", []) for m in n.get("cpeMatch", [])):
        part = m.get("criteria", "").split(":")
        if len(part) > 4 and all(w in re.sub(r"[^a-z0-9]", "", part[4]) for w in (re.sub(r"[^a-z0-9]", "", w) for w in words)):
            t = f"fixed in {m['versionEndExcluding']}" if m.get("versionEndExcluding") else f"up to {m['versionEndIncluding']}" if m.get("versionEndIncluding") else ""
            if t and t not in fixed:
                fixed.append(t[:80])
    return {"id": c["id"], "text": " ".join(text.split())[:600], "score": best.get("baseScore"), "published": c.get("published", "")[:10],
            "attacked": c.get("cisaExploitAdd", ""), "fixed": fixed[:3], "url": f"https://nvd.nist.gov/vuln/detail/{c['id']}"}


class Device(BaseModel):
    maker: str = Field("", max_length=80)
    model: str = Field(min_length=2, max_length=80)


@app.post("/flaws")
def flaws(b: Device):
    """Flaws the NVD lists for a device, newest first, and which are used in attacks. Only the maker and model are sent."""
    maker, model = _words(b.maker), _words(b.model)
    if not model:
        raise HTTPException(400, "Write the model.")
    model = [w for w in model if w not in maker] or model
    words = " ".join([*maker, *model])
    d, broad = _ask_nvd(words), False
    if not d.get("totalResults") and maker and any(ch.isdigit() for ch in b.model) and len("".join(model)) > 3:
        words, broad = " ".join(model), True  # the maker may be written another way there
        d = _ask_nvd(words)
    total = int(d.get("totalResults") or 0)
    if total > 200:  # the oldest come first
        d = _ask_nvd(words, total - 200)
    rows = [f for v in d.get("vulnerabilities", []) if (f := _flaw(v.get("cve") or {}, model))]
    name, others = "".join(maker), []
    for x in attacked() if len(name) > 2 else []:
        who = "".join(_words(str(x.get("vendorProject", ""))))
        if who and (who == name or name.startswith(who) and len(who) > 3):
            others.append({"id": x.get("cveID", ""), "product": str(x.get("product", ""))[:100], "added": x.get("dateAdded", "")})
    others.sort(key=lambda x: x["added"], reverse=True)
    rows.sort(key=lambda f: f["published"], reverse=True)
    return {"items": rows[:80], "total": len(rows), "more": total > 200, "broad": broad and bool(rows), "maker": others[:15], "attack_list": bool(_kev["rows"])}


@app.post("/outside")
def outside(_: Nothing):
    """How the home looks from the internet. Shodan keeps a list of open ports per address; it is asked about yours, not made to look."""
    s, d = _json("https://api.ipify.org?format=json")
    ip = str((d or {}).get("ip", ""))
    if s != 200 or not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
        raise HTTPException(502, "Your internet address could not be found out. Try again later.")
    s, d = _json(f"https://internetdb.shodan.io/{ip}")
    if s == 404:
        return {"ip": ip, "known": False, "ports": [], "flaws": [], "names": []}
    if s != 200 or not isinstance(d, dict):
        raise HTTPException(502, "Shodan did not answer. Try again later.")
    return {"ip": ip, "known": True, "ports": [p for p in d.get("ports", []) if isinstance(p, int)][:50],
            "flaws": [str(x)[:30] for x in d.get("vulns", [])][:50], "names": [str(x)[:100] for x in d.get("hostnames", [])][:10]}


# ---------- where your Wi-Fi is on the public map

class Wifi(BaseModel):
    bssid: str = Field(pattern=r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
    key: str = Field(min_length=8, max_length=300, pattern=r"^[A-Za-z0-9+/=]+$")  # WiGLE's "Encoded for use": name and token together


@app.post("/wigle")
def wigle(b: Wifi):
    """When and where WiGLE's volunteers last recorded a Wi-Fi. Only its hardware address is sent, with your own WiGLE key."""
    s, d = _json(f"https://api.wigle.net/api/v2/network/search?netid={quote(b.bssid.upper())}", {"Authorization": "Basic " + b.key})
    if s == 401:
        raise HTTPException(409, "WiGLE did not accept the key. Copy “Encoded for use” again from wigle.net/account.")
    if s == 429 or (isinstance(d, dict) and "too many" in str(d.get("message", "")).lower()):
        raise HTTPException(409, "WiGLE allows no more searches today. New accounts get only a few a day; try again tomorrow.")
    if s == 404:
        d = {"success": True, "results": []}
    if not isinstance(d, dict) or not d.get("success"):
        raise HTTPException(502, "WiGLE did not answer. Try again later.")
    x = next((r for r in d.get("results") or [] if isinstance(r, dict) and str(r.get("netid", "")).lower() == b.bssid), None)
    if not x:
        return {"found": False}
    t = lambda k, n=100: str(x.get(k) or "")[:n]  # noqa: E731
    return {"found": True, "name": t("ssid"), "first": t("firsttime", 10), "last": t("lasttime", 10), "lat": x.get("trilat"), "lon": x.get("trilong"),
            "place": ", ".join(p for p in (" ".join(p for p in (t("road"), t("housenumber")) if p), t("city"), t("country")) if p)}
