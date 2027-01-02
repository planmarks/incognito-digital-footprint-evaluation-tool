"""Incognito: is your personal data out there? Leaks, accounts, data brokers and pages that mention you.

Incognito has no internet, so the online part is done by a separate helper (app/check.py) that has no files. This
module decides what to ask it, one item at a time, and keeps the answers in a hidden file in your private folder.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import httpx

from . import business as biz
from . import files, log, platforms, scanlog, vault

CHECK = os.environ.get("INCOGNITO_CHECK", "http://127.0.0.1:8092")
PARTS = {"passwords": "Passwords in leaks", "breaches": "Emails in leaks", "stealers": "Infected computers", "accounts": "Where your emails show",
         "usernames": "Accounts with your usernames", "google": "Google accounts behind your emails",
         "mentions": "Pages that mention you", "copies": "Old copies of removed pages"}
TOOLS = {"sherlock": True, "maigret": True, "maigret_all": False, "userscanner": True, "holehe": True, "hudson": True}  # which extra programs and services to use
# how pages about you are looked for. names: other spellings; words: what tells you from others with your name
PAGES = {"region": "ee-et", "names": [], "words": [], "sites": ["postimees.ee", "delfi.ee", "err.ee", "ohtuleht.ee"], "podcasts": True, "paid_first": True, "profile": True}
ENGINES = {"duckduckgo": "DuckDuckGo", "serper": "Serper", "brave": "Brave Search", "tavily": "Tavily"}
PAID = ["serper", "brave", "tavily"]  # the search engines you give a key for, best first; DuckDuckGo is free and always there
QUICK = ["passwords", "breaches", "stealers", "accounts", "usernames"]  # what the quick scan does
QUICK_ENDS = {"usernames": 112}  # seconds after its start when a check of the quick scan must be over: two minutes for all of them
QUICK_END = 70  # the same for the others, so that time is left for the usernames
SCOPE = ["emails", "usernames", "passwords", "phones", "domains", "plates", "pages", "copies"]  # what a scan may look for; what you switch off is skipped and keeps its last results
SCOPE_NEW = ("domains", "plates", "pages", "copies")  # could not be switched off before 2026-12-28, so a choice saved before that has them on
# which checks each kind feeds. Phones, domains and number plates have no check of their own: they are only search terms for "mentions", so switching them off just drops them there
SCOPE_PARTS = {"emails": ("breaches", "stealers", "accounts", "google"), "usernames": ("usernames",), "passwords": ("passwords",), "pages": ("mentions",), "copies": ("copies",)}
WEEK = 7 * 86400
GAP = 1.5  # seconds between questions to a free service
_run = {"running": False, "step": "", "done": 0, "total": 0, "errors": [], "started": 0.0,
        "person": "", "name": "", "parts": [], "live": {}, "events": [], "last": 0, "depth": "", "stop": False, "paused": 0.0, "back": 0.0}  # events: what the live view shows, only kept in memory
TILE = {"usernames": "accounts", "mentions": "pages"}  # which number on the page a check counts for
_lock = threading.Lock()
_given = []  # search results from your own browser, waiting to be checked: (person, label, rows)
_queue = []  # who is checked next: (person, parts, depth)
_depth = ContextVar("incognito_depth", default="")  # of the scan this thread works on: "quick", "deep", or "" for what the settings say
_until = ContextVar("incognito_until", default=0.0)  # when the check this thread works on must be over; 0 is no limit
_waits = ContextVar("incognito_waits", default=False)  # is this a scan that waits when the internet is gone? The quick one has no time for it
_waiting = threading.Lock()
NAP, LONGEST = 10, 12 * 3600  # seconds between two looks if the internet is back, and how long a scan waits for it at most
_person = ContextVar("incognito_person", default="")  # whose details and results are meant; "" is you


class Off(Exception):
    pass


class Late(files.Bad):
    """The quick scan's time is over."""


class NoInternet(files.Bad):
    """The question got no answer because the internet was gone."""


@contextmanager
def person(pid):
    """Everything inside is about this family member; "" is you."""
    if pid and pid not in [m["id"] for m in family()]:
        raise files.Bad("That family member is not in the list any more.")
    t = _person.set(pid)
    try:
        yield
    finally:
        _person.reset(t)


def _file():
    p = _person.get()
    return files.ROOT / "me" / (f".incognito-{p}.json" if p else ".incognito.json")


def load():
    d = biz._load(_file(), {})
    if _person.get():  # keys, programs and the weekly check are shared; the page search and the unticked items are each one's own
        with person(""):
            mine = load()["settings"]
        saved = d.get("settings") or {}
        own = saved.get("pages") or {k: mine["pages"][k] for k in ("region", "sites", "paid_first", "podcasts")}
        d["settings"] = {**mine, "pages": own, "skip": saved.get("skip") or {}}
    d.setdefault("settings", {"hibp_key": "", "auto": False})
    d["settings"]["tools"] = {**TOOLS, **(d["settings"].get("tools") or {})}
    d["settings"]["pages"] = {**PAGES, **(d["settings"].get("pages") or {})}
    d["settings"].setdefault("search_keys", {})  # {engine: key} for the paid search engines
    if "search_key" in d["settings"]:  # from before each engine had its own key: move the single key to its engine
        old, svc = d["settings"].pop("search_key"), d["settings"]["pages"].get("service")
        if old and svc in PAID:
            d["settings"]["search_keys"].setdefault(svc, old)
    d["settings"]["pages"].pop("service", None)
    sc = d["settings"].get("scope")  # which kinds of detail scans look for; missing means all, an empty list means none
    d["settings"]["scope"] = list(SCOPE) if sc is None else [k for k in SCOPE if k in sc or k in SCOPE_NEW and not d["settings"].get("scope_full")]
    d["settings"]["skip"] = {k: [str(x) for x in v] for k, v in (d["settings"].get("skip") or {}).items() if k in ("emails", "phones", "usernames") and isinstance(v, list)}
    d.setdefault("marks", {})  # page: "me", "not" or "gone" (it was about you and was taken down), as you said
    d.setdefault("state", {})  # an account or a page you marked correct: "active" or "old" (still reachable, or not), as you said
    d.setdefault("wish", {})  # a page you marked correct: "ok" (it may stay) or "unwanted" (it has to go), as you said. {page/address: that}
    d.setdefault("absent", {})  # {address at a big site you look at yourself: when you said that you are not there}
    d.setdefault("removed", {})  # {what is marked "gone": when, and what it was}
    d.setdefault("back", {})  # {what a scan found again although you marked it "gone": when}. Your mark stays; you decide
    for k, x in d["back"].items():  # scans before 2026-12-27 changed "gone" to "me" by themselves. What you did not touch since is put back
        if d["marks"].get(k) == "me" and k not in d["state"] and k not in d["removed"] and x.get("removed"):
            d["marks"][k], d["removed"][k] = "gone", {**{a: b for a, b in x.items() if a != "removed"}, "time": x["removed"]}
    d.setdefault("added", [])  # pages you added yourself
    d.setdefault("results", {})
    for x in (d["results"].get("usernames") or {}).get("items", []):  # before 2026-12-27 a robot check of these two counted as an account
        x["sites"] = [s for s in x.get("sites", []) if _host_key(s["url"]) not in ("pypi.org", "last.fm") or set(s.get("by") or ["Built-in check"]) != {"Built-in check"}
                      or "account/" + s["url"] in d["marks"]]
    d.setdefault("seen", {})
    d.setdefault("brokers", {})
    d.setdefault("advice", {})  # {page: what your AI assistant thinks of it}, see assistant.py
    d.setdefault("drafts", {})  # letters it prepared, which you have not sent yet
    d.setdefault("given", {})  # letters your assistant took to write in your mailbox, see removals.py
    d.setdefault("leave", [])  # pages you do not want such a letter about
    d.setdefault("asks", {})  # letters to other websites and companies, see letters.py
    d.setdefault("history", [])
    d.setdefault("cleared", 0)  # when you cleared Scan: it shows only what was checked after that
    _one_creditinfo(d)
    return d


def _save(d):
    if _person.get():
        d = {**d, "settings": {"pages": d["settings"]["pages"], "skip": d["settings"].get("skip") or {}}}
    _file().parent.mkdir(parents=True, exist_ok=True)
    biz._write(_file(), json.dumps(d, ensure_ascii=False))


def _key():
    d = os.environ.get("CREDENTIALS_DIRECTORY")
    if d and (Path(d) / "check-key").is_file():
        return (Path(d) / "check-key").read_text().strip()
    return os.environ.get("INCOGNITO_CHECK_KEY", "")


def call(path, body, seconds=180):
    """Asks the online helper. When the internet is gone, a scan waits until it is back and asks again."""
    for _ in range(5):
        began = time.time()
        try:
            return _call(path, body, seconds)
        except NoInternet:
            _wait(began)
    raise files.Bad("The internet went away again and again.")


def _wait(since):
    """Waits until the internet is back. since: when the question was asked that got no answer."""
    with _waiting:
        if _run["back"] > since:
            return  # another question waited for it already
        began, was, yes = time.time(), _run["step"], 0
        log.add("problem", f"The internet is gone, while at {scanlog._at['text'] or 'the start'}. The scan waits until it is back", True)
        _step("No internet. The scan waits and goes on by itself when it is back")
        while yes < 2 and not _run["stop"]:  # twice in a row, so that what still waits for an answer can clear first
            if time.time() - began > LONGEST:
                raise Off(f"There was no internet for {LONGEST // 3600} hours. What was not checked comes first in the next scan.")
            for _ in range(NAP):
                if not _run["stop"]:
                    time.sleep(1)
            try:
                yes = yes + 1 if not _run["stop"] and _call("/online", {}, 30).get("online") else 0
            except files.Bad:  # no clear answer
                yes = 0
        away = time.time() - began
        with _lock:
            _run["paused"] += away
            _run["back"] = time.time()
        if _run["stop"]:
            raise files.Bad("The scan was stopped.")
        log.add("scan", f"The internet is back after {scanlog.long(away)}. The scan goes on")
        _step(was)


def _call(path, body, seconds):
    until = _until.get()
    if until:
        seconds = min(seconds, until - time.time())
        if seconds < 0.5:
            raise Late("There was no time left.")
    backoff, tries, r = (2, 8, 20), 3 if _depth.get() == "deep" else 1, None  # only a long deep scan waits out a blip; one-off calls fail fast
    for attempt in range(tries):
        try:
            r = httpx.post(CHECK + path, json=body, headers={"x-check-key": _key(), **({"x-scan": "1"} if _waits.get() else {})}, timeout=seconds, trust_env=False)
            break
        except (httpx.ReadTimeout, httpx.WriteTimeout):  # the request itself stalled: only this check failed, the scan goes on
            if until:
                raise Late("There was no time left.")
            log.add("problem", f"Online helper: no answer to {path} within {seconds:.0f} seconds", True)
            raise files.Bad("The online check took too long and was stopped.")
        except httpx.HTTPError:  # the helper was not reachable; a deep scan retries before giving the whole scan up
            log.add("problem", f"Online helper: cannot be reached for {path}, try {attempt + 1} of {tries}", True)
            if attempt + 1 >= tries or _run["stop"]:
                raise Off("The online check helper is not running. Run the installer again, or restart the computer.")
            time.sleep(backoff[attempt])
        finally:
            log.asked()
    if r.headers.get("x-no-internet"):
        raise NoInternet("There is no internet.")
    if r.status_code != 200 and not (r.status_code == 409 and _run["stop"]):  # that you stopped it is not a problem
        log.add("problem", f"Online helper: {path} answered {r.status_code}: {r.text[:300]}", True)
    if r.status_code == 403:
        raise Off("The online check helper did not accept Incognito. Run the installer again.")
    if r.status_code != 200:
        try:
            raise files.Bad(str(r.json().get("detail", "The check failed."))[:300])
        except ValueError:
            raise files.Bad("The check failed.")
    return r.json()


# ---------- what is checked: your details from Settings

def handle(url):
    """'https://github.com/jane' -> 'jane'. Only for addresses where the last part is the name."""
    try:
        p = [x for x in urlsplit(url if "//" in url else "https://" + url).path.split("/") if x]
    except ValueError:
        return ""
    if not p or p[0] in ("in", "company", "channel", "user", "u", "profile.php", "people", "pages"):
        p = p[1:] if len(p) > 1 and p[0] in ("in", "user", "u") else []
    h = p[0].lstrip("@") if p else ""
    return h if re.fullmatch(r"[A-Za-z0-9._-]{2,60}", h) else ""


def whole(name):
    """A first and a last name. One word alone finds strangers, so it is never searched as a name."""
    return len([w for w in re.split(r"[\s,]+", name) if len(re.sub(r"\W", "", w)) >= 2]) >= 2


def about_words(m):
    """What Settings says about you that a page may say too: where you worked, your projects and your schools."""
    out = [x["title"] if x.get("kind") == "project" else x.get("org") or "" for x in m["experience"]] + [x.get("school") or "" for x in m["education"]]
    return list(dict.fromkeys(biz.line(x, 60).replace('"', "") for x in out if len(x.strip()) >= 3))[:10]


def words(t, s):
    return list(dict.fromkeys([*s["words"], *(t.get("about", []) if s.get("profile", True) else [])]))


# ---------- family: other people's details, kept here only for these checks

def _family_file():
    return files.ROOT / "me" / ".incognito-family.json"


def family():
    return [m for m in biz._load(_family_file(), []) if isinstance(m, dict) and re.fullmatch(r"[0-9a-f]{12}", str(m.get("id")))]


def _lines(v, most, size=200):
    return list(dict.fromkeys(x for x in (biz.line(x, size) for x in v or []) if x))[:most]


def save_member(d):
    name = biz.line(d.get("name"), 100)
    if not whole(name):
        raise files.Bad("Write both the first and the last name.")
    emails, phones = _lines(d.get("emails"), 20), _lines(d.get("phones"), 20)
    for e in emails:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
            raise files.Bad(f"{e} does not look like an email address.")
    for p in phones:
        if not re.fullmatch(r"[+(]?[\d\s()./-]{5,30}", p):
            raise files.Bad(f"{p} does not look like a phone number.")
    social = d.get("social") or {}
    out = {"name": name, "emails": emails, "phones": phones, "usernames": _lines(d.get("usernames"), 40, 60), "about": _lines(d.get("about"), 20, 60),
           "social": {k: biz.line(social.get(k), 300) for k in biz.SOCIAL if biz.line(social.get(k), 300)}, "address": biz.line(d.get("address"), 300)}
    with files._lock:
        rows = family()
        old = next((m for m in rows if m["id"] == d.get("id")), None)
        if d.get("id") and not old:
            raise files.Bad("That family member is not in the list any more.")
        if not old and not d.get("agreed"):
            raise files.Bad("Ask them first, then tick that they agree.")
        if not old and len(rows) >= 12:
            raise files.Bad("There is room for 12 family members.")
        out["id"] = old["id"] if old else secrets.token_hex(6)
        rows = [out if m is old else m for m in rows] if old else [*rows, out]
        biz._write(_family_file(), json.dumps(rows, ensure_ascii=False, indent=1))
    return out


def remove_member(pid):
    """The details and everything found about them."""
    with person(pid):  # says so if they are not there
        if not pid:
            raise files.Bad("Choose a family member.")
        with files._lock, _lock:
            if _run["running"] and _run["person"] == pid:
                raise files.Bad("Their check is running. Wait until it ends.")
            _queue[:] = [q for q in _queue if q[0] != pid]
            _given[:] = [g for g in _given if g[0] != pid]
            biz._write(_family_file(), json.dumps([m for m in family() if m["id"] != pid], ensure_ascii=False, indent=1))
            _file().unlink(missing_ok=True)
            from . import mailbox, newsletters
            mailbox._file().unlink(missing_ok=True)
            newsletters._file().unlink(missing_ok=True)


def parts():
    """The checks for this person. The password vault is yours, so passwords are only checked for you."""
    hudson = load()["settings"]["tools"]["hudson"]
    return {k: v for k, v in PARTS.items() if (k != "passwords" or not _person.get()) and (k != "stealers" or hudson)}


def plate_forms(p):
    """123 ABC is written 123ABC and 123-ABC too."""
    return list(dict.fromkeys([p, re.sub(r"[ -]", "", p), re.sub(r"[ -]", "-", p)]))


def _extras(d):
    """The extra details of this person (dossier.py) that the checks use. private: looked for on the pages that were opened,
    by the helper on this computer, and never put in a search."""
    x = d.get("details") or {}
    private = {}
    if x.get("born"):
        y, m, day = x["born"].split("-")
        private.update(dict.fromkeys((f"{day}.{m}.{y}", f"{day}/{m}/{y}", x["born"], f"{int(day)}.{int(m)}.{y}"), "date of birth"))
    if x.get("national_id"):
        private[x["national_id"]] = "national ID number"
    for m in x.get("macs") or []:
        private.update({m: "device address (MAC)", m.replace(":", "-"): "device address (MAC)"})
    return {"domains": x.get("domains") or [], "plates": x.get("plates") or [], "birthplace": x.get("birthplace") or "", "private": private, "names": d["settings"]["pages"]["names"]}


def _member_targets(m):
    emails = [e.lower() for e in m["emails"]]
    users = [u.lstrip("@") for u in m["usernames"]] + [handle(v) for v in m["social"].values()]
    return {"name": m["name"], "name_from": "settings", "emails": emails, "phones": m["phones"],
            "usernames": list(dict.fromkeys(u for u in users if re.fullmatch(r"[A-Za-z0-9._-]{2,60}", u))),
            "social": m["social"], "address": m["address"], "about": [x.replace('"', "") for x in m["about"]]}


def targets():
    d = load()
    t = {**_targets(), **_extras(d)}
    if t["birthplace"] and t["birthplace"] not in t["about"]:
        t["about"] = [*t["about"], t["birthplace"]]
    return t


def _targets():
    if _person.get():
        return _member_targets(next((m for m in family() if m["id"] == _person.get()), None) or
                               {"name": "", "emails": [], "phones": [], "usernames": [], "social": {}, "address": "", "about": []})
    m = biz.me()
    emails = list(dict.fromkeys(e.strip().lower() for e in [m["email"], *m["other_emails"]] if "@" in e))
    phones = list(dict.fromkeys(p.strip() for p in [m["phone"], *m["other_phones"]] if len(re.sub(r"\D", "", p)) >= 5))
    users = [u.strip().lstrip("@") for u in m["usernames"]] + [handle(v) for v in m["social"].values() if v]
    users = list(dict.fromkeys(u for u in users if re.fullmatch(r"[A-Za-z0-9._-]{2,60}", u)))
    name = m["name"].strip()
    return {"name": name, "name_from": "settings" if whole(name) else "", "emails": emails, "phones": phones, "usernames": users,
            "social": {k: v for k, v in m["social"].items() if v}, "address": m["address"], "about": about_words(m)}


def given(t):
    """How many of each of your details were filled in, for the row under the title."""
    x = load().get("details") or {}
    out = {"emails": len(t["emails"]), "phones": len(t["phones"]),
           "other": len([y for k, y in x.items() if y and not isinstance(y, list)]) + len(x.get("macs") or []) + len(x.get("plates") or []) + bool(t["address"]) + len(t["names"]),
           "socials": len(t["social"]), "usernames": len(t["usernames"]), "domains": len(t["domains"])}
    if _person.get():
        m = next((m for m in family() if m["id"] == _person.get()), None) or {"about": []}
        return {**out, "other": out["other"] + len(m["about"])}
    m = biz.me()
    count = vault.state()["count"]  # not known while the vault is locked: then what the last check counted
    if count is None:
        count = len((load()["results"].get("passwords") or {}).get("items", []))
    return {**out, "passwords": count, "other": out["other"] + len(m["known"]), "socials": out["socials"] + len(m["other_links"]), "companies": len(m["companies"])}


def given_all():
    """The same for everyone together, for a scan of all."""
    out = {}
    for pid in ["", *(m["id"] for m in family())]:
        with person(pid):
            for k, n in given(targets()).items():
                out[k] = out.get(k, 0) + n
    return out


def names(t, s):
    return list(dict.fromkeys(n for n in [t["name"], *s["names"]] if whole(n)))[:6]


def owned(name):
    """'Kim Tamm' -> 'Kim Tammi', as Estonian texts write whose something is. Only where the ending is regular."""
    return name + "i" if re.search(r"[bcdfghjklmnpqrstvwxz]$", name) and " " in name else ""


def searches(t, s, d=None):
    """[(search, region)] for DuckDuckGo. One search shows about ten pages, so several narrow ones find more than one
    wide one: a news article that names you once comes up only when the search is held to that site."""
    out, who, home = [], names(t, s), s["region"]
    for i, n in enumerate(who):
        out += [(f'"{n}"', home), (f'"{n}"', "wt-wt")]
        if i == 0:
            out += [(f'"{n}" {w if " " not in w else chr(34) + w + chr(34)}', home) for w in words(t, s)[:6]]
        # the sites of pages you said are about you are looked at too
        mine = [(urlsplit(u).hostname or "").removeprefix("www.") for u, m in (d or {}).get("marks", {}).items() if m == "me"]
        out += [(f'"{n}" site:{x}', home) for x in list(dict.fromkeys([*s["sites"], *filter(None, mine)]))[:12 if i == 0 else 4]]
        if home == "ee-et" and owned(n):
            out.append((f'"{owned(n)}"', home))
    out += [(q, "wt-wt") for q in queries(t) if q.strip('"') not in who]
    return list(dict.fromkeys(out))[:60]


def queries(t):
    """The plain searches: each detail in quotes, so the words must come together."""
    out = []
    if whole(t["name"]):
        out.append(f'"{t["name"]}"')
    out += [f'"{e}"' for e in t["emails"]]
    for p in t["phones"]:
        out.append(f'"{p}"')
        digits = re.sub(r"\D", "", p)
        if digits != p:
            out.append(f'"{digits}"')
    out += [f'"{u}"' for u in t["usernames"]]
    out += [f'"{x}" -site:{x}' for x in t.get("domains", [])]  # who else writes about your website
    out += [f'"{w}"' for p in t.get("plates", []) for w in plate_forms(p)[:2]]
    return list(dict.fromkeys(out))[:40]


# ---------- running the checks

def progress(after=0):
    """How far the checks are. after: the last event the page has, so only later ones are sent."""
    with _lock:
        return {**_run, "errors": list(_run["errors"]), "parts": [dict(p) for p in _run["parts"]],
                "live": {k: len(v) for k, v in _run["live"].items()}, "events": [e for e in _run["events"] if e["n"] > after], "waiting": len(_queue)}


def _event(kind, text, **more):  # hold _lock
    _run["last"] += 1
    part = next((p["id"] for p in _run["parts"] if p["state"] == "now"), "")
    _run["events"] = (_run["events"] + [{"n": _run["last"], "time": time.time(), "part": part, "kind": kind, "text": text, **more}])[-1000:]


def _say(text):
    with _lock:
        _event("step", text)


def _found(key, what, title, text="", bad=False, url="", again=False):
    """Something was found: the live view shows it at once. key: what makes it one and the same in the numbers. again: known from
    an earlier scan and not looked at now, so it is only counted."""
    with _lock:
        part = next((p["id"] for p in _run["parts"] if p["state"] == "now"), "")
    mark = {"breaches": "leak", "stealers": "stealer", "google": "google"}.get(part)  # what you marked false or removed is not in these numbers
    out = bool(mark) and f"{mark}/{key}".lower() in {k.lower() for k, v in load()["marks"].items() if v in ("not", "gone")}
    with _lock:
        live = _run["live"].setdefault(TILE.get(part, part), set())
        if not out:
            live.add(key)
        if again:
            return
        _event("found", str(text or "")[:300], what=what, title=str(title)[:200], bad=bad, url=url if url.startswith("http") else "")


def bring(label, rows):
    """Results of a search you did in your own browser: opened and checked like the others."""
    good = {}
    for r in rows:
        try:
            u = _address(r["url"])
        except files.Bad:
            continue
        good.setdefault(u, {"url": u, "title": biz.line(r.get("title"), 200) or u, "text": biz.line(r.get("text"), 400)})
    if not good:
        raise files.Bad("There are no web addresses in that.")
    with _lock:
        _given.append((_person.get(), biz.line(label, 60) or "Your browser", list(good.values())[:100]))
    try:
        start(["mentions"], browser=True)
    except files.Bad:
        pass  # a check is running: these come right after it
    return len(good)


def _searched(t, s):
    """The emails, phones, usernames, domains and number plates a scan actually looks for: the kind must be switched on in "scope", and
    the item not unticked in the Scan picker ("skip", each person's own)."""
    skip = s.get("skip") or {}
    return {k: ([] if k not in s["scope"] else [x for x in t.get(k, []) if x not in (skip.get(k) or [])]) for k in ("emails", "phones", "usernames", "domains", "plates")}


def _off_parts(t, s):
    """Checks to leave out of a scan: their kind is switched off, or every item they would look for is unticked. A left-out
    check is skipped and keeps what the last scan found."""
    eff = _searched(t, s)
    off = {p for k in ("passwords", "pages", "copies") if k not in s["scope"] for p in SCOPE_PARTS[k]}
    if not eff["emails"]:
        off |= set(SCOPE_PARTS["emails"])
    if not eff["usernames"]:
        off |= set(SCOPE_PARTS["usernames"])
    return off


def start_all(people, chosen, depth=""):
    """Checks several people, one after another. depth: "quick" is done within two minutes for each person, "deep" uses every
    program to its full extent, "" does what the settings say. Kinds switched off, and items unticked in Scan, are left out."""
    people = list(dict.fromkeys(people))
    if not people:
        raise files.Bad("Choose who to check.")
    todo = []
    for pid in people:
        with person(pid):
            off = _off_parts(targets(), load()["settings"])
            want = QUICK if depth == "quick" else [] if depth == "deep" else chosen
            cats = [p for p in ([p for p in want if p in parts()] or list(parts())) if p not in off]
            todo.append((pid, cats, depth))
    todo = [x for x in todo if x[1]]  # a person with every chosen kind switched off has nothing to check
    if not todo:
        raise files.Bad("This check is switched off under “Look for” on Scan." if chosen and not depth else "Turn on at least one thing to look for.")
    with _lock:
        if _run["running"]:
            raise files.Bad("Checks are running already.")
        _queue[:] = todo[1:]
    with person(todo[0][0]):
        start(todo[0][1], depth=depth)


def clear():
    """Empties Scan. What you marked correct or removed stays for the dossier and what you marked false stays hidden; the rest is deleted.
    Which passwords leaked and the old copies of removed pages stay too: they are facts about what you keep, not findings to look at."""
    with files._lock, _lock:
        if _run["running"]:
            raise files.Bad("A scan is running. Stop it, or wait until it ends.")
        d = load()
        m, res = d["marks"], d["results"]
        kept = lambda kind, k: m.get(f"{kind}/{k}" if kind else k) in ("me", "gone")  # noqa: E731
        for p, r in res.items():
            items = r.get("items", [])
            if p == "usernames":
                items = [{**x, "sites": [s for s in x.get("sites", []) if kept("account", s["url"])], "by_hand": [], "checked": {}, "errors": []} for x in items]
                items = [{k: v for k, v in x.items() if k not in ("cut", "failed", "rest", "leave", "nobody", "every")} for x in items if x["sites"] or x.get("hidden")]
            elif p == "accounts":
                items = [x for x in ({**x, "accounts": [a for a in x.get("accounts", []) if kept("account", a["url"])]} for x in items) if x["accounts"]]
            elif p == "breaches":
                items = [x for x in ({**x, "breaches": [b for b in x.get("breaches", []) if kept("leak", b["name"])]} for x in items) if x["breaches"]]
            elif p == "stealers":
                items = [x for x in ({**x, "computers": [c for c in x["computers"] if kept("stealer", "|".join((x["email"], *stealer_key(c))))]} for x in items) if x["computers"]]
            elif p == "google":
                items = [x for x in items if kept("google", x["email"])]
            elif p == "mentions":
                items = [x for x in ({**x, "results": [y for y in x.get("results", []) if kept("", y["url"])]} for x in items) if x["results"]]
            else:  # passwords and copies, see above; the mailbox has a button of its own
                continue
            res[p] = {**{k: v for k, v in r.items() if k not in ("left", "late")}, "items": items}
        d["cleared"] = time.time()
        _save(d)
        if _run["person"] == _person.get():  # the live view starts from nothing again
            _run.update(step="", done=0, total=0, errors=[], started=0, live={}, events=[], last=0, depth="", stop=False, why="", name="", parts=[])
    log.add("scan", "The results on Scan were cleared")


def stop(why=""):
    """Ends the scan, also a program that is at work. What was found stays, and nobody else is checked. why: who asked, for the log."""
    with _lock:
        if not _run["running"]:
            return
        _run["stop"], _run["why"] = True, why
        _queue.clear()
        _event("step", "Stopping the scan")
    try:
        call("/stop", {}, 10)
    except (Off, files.Bad):
        pass  # then it ends after the step it is at


def _next():
    """After a check: results from your browser that waited, then the next person."""
    with _lock:
        if _given:
            pid, chosen, depth, browser = _given[0][0], ["mentions"], "", True
        elif _queue:
            pid, chosen, depth = _queue.pop(0)
            browser = False
        else:
            return
    try:
        with person(pid):
            start(chosen, browser, depth)
    except files.Bad as e:
        log.problem("incognito next", e)


def _scan_name(depth, browser=False):
    return "Check of results from your browser" if browser else {"quick": "Quick Scan", "deep": "Deep Scan"}.get(depth, "Scan")


def start(chosen, browser=False, depth=""):
    parts_ = [p for p in chosen if p in parts()] or list(parts())
    pid = _person.get()
    name = targets()["name"] if pid else ""
    with _lock:
        if _run["running"]:
            raise files.Bad("Checks are running already.")
        _run.update(running=True, step="Starting", done=0, total=0, errors=[], started=time.time(), live={}, events=[], last=0, depth=depth, stop=False, why="", paused=0.0, back=0.0,
                    person=pid, name=name, parts=[{"id": p, "state": "waiting", "done": 0, "total": 0} for p in parts_])
    log.add("scan", f"{_scan_name(depth, browser)} started: " + ", ".join(PARTS[p] for p in parts_))
    _hold_awake()
    scanlog.begin()
    threading.Thread(target=_all, args=(parts_, browser, pid, depth), daemon=True).start()


_awake = {"proc": None}  # what stops the computer sleeping in the middle of a scan the person left running


def _hold_awake():
    """Best effort: keep the computer awake while a scan runs, so an unattended deep scan is not frozen by sleep."""
    p = _awake["proc"]
    if p is not None and p.poll() is None:
        return
    try:
        if sys.platform == "darwin":
            from app import mac
            _awake["proc"] = mac.awake()
            return
        if os.name == "nt":
            from app import win as how
        else:
            from . import awake as how
        _awake["proc"] = how.Awake()
    except OSError:
        _awake["proc"] = None  # the scan still runs, the computer just may sleep


def _release_awake():
    p, _awake["proc"] = _awake["proc"], None
    if p is not None and p.poll() is None:
        try:
            p.terminate()
        except OSError:
            pass


def _step(text, add=0):
    if text and text != _run["step"]:
        log.add("step", text)
    with _lock:
        if text and text != _run["step"]:
            _event("step", text)
        _run["step"] = text or _run["step"]
        _run["done"] += add
        for p in _run["parts"]:
            if p["state"] == "now":
                p["done"] += add


def _more(n):
    with _lock:
        _run["total"] += n
        for p in _run["parts"]:
            if p["state"] == "now":
                p["total"] += n


def _part(p, state, why=""):
    """A check begins, ends or is skipped."""
    how = {"now": "started", "done": "finished"}.get(state, "skipped")
    log.add("problem" if why else "scan", f"{PARTS[p]}: {how}" + (f" ({why})" if why else ""), bool(why))
    d = load() if state == "now" and p in ("usernames", "accounts") else None
    with _lock:
        for x in _run["parts"]:
            if x["id"] == p:
                x["state"] = state
        if state == "now" and TILE.get(p, p) not in _run["live"]:
            live = _run["live"][TILE.get(p, p)] = set()
            other = "accounts" if p == "usernames" else "usernames"
            if d and other not in [x["id"] for x in _run["parts"]]:  # two checks share one number
                live |= {s["url"] for x in (d["results"].get(other) or {}).get("items", []) for s in x.get("sites", x.get("accounts", [])) if s.get("found") is True}
        if why:
            _event("skipped", why, part=p)


def _rest(p, key, todo, rows):
    """The result of a check. What there was no time for keeps what was found before, and is named in "left"."""
    rows, left = _cut(key, todo, rows)
    if not left:
        return {"items": rows}
    have = {r[key] for r in rows}
    old = {x[key]: x for x in (load()["results"].get(p) or {}).get("items", []) if key in x}
    _say(f"{'Stopped' if _run['stop'] else 'Time is up' if _until.get() else 'Not everything worked'}: {len(left)} of {len(todo)} left for the next scan")
    return {"items": rows + [old[x] for x in left if x in old and x not in have], "left": left}


def _cut(key, todo, rows):
    """(rows, what is left for the next scan). One that Stop cut short, where a program failed, or where only the main sites were searched
    until now, keeps what was found, but is not done."""
    done = {r[key] for r in rows if not any(r.get(k) for k in ("cut", "failed", "rest"))}
    return [{k: v for k, v in r.items() if k not in ("cut", "failed", "rest", "leave")} for r in rows], [x for x in todo if x not in done]


def _checkpoint(p, key, todo, rows):
    """Save a long part mid-flight (deep scan), so a crash, power cut or Stop keeps what finished and leaves the rest in
    "left" for the next scan to pick up first. Same shape as _rest, but written after each item and without the "time is up" note."""
    rows, left = _cut(key, todo, [r for r in rows if r])
    have = {r[key] for r in rows}
    with files._lock:
        d = load()
        old = {x[key]: x for x in (d["results"].get(p) or {}).get("items", []) if key in x}
        d["results"][p] = {"time": time.time(), "items": rows + [old[x] for x in left if x in old and x not in have], "left": left}
        _save(d)


def _due(p, todo):
    """What the last scan had no time for comes first."""
    left = (load()["results"].get(p) or {}).get("left", [])
    return sorted(todo, key=lambda x: x not in left)


def _tools():
    """Which programs this scan uses. The quick one has no time for them. The deep one turns the username tools on, but at the
    Maigret depth (500 or 10,000 sites) you chose in Settings, and never sends your email to a service that you switched off."""
    use = load()["settings"]["tools"]
    if _depth.get() == "quick":
        return {**use, "sherlock": False, "maigret": False, "maigret_all": False, "userscanner": False, "holehe": False}
    return {**use, "sherlock": True, "maigret": True} if _depth.get() == "deep" else use


def _all(parts, browser=False, pid="", depth=""):
    held, began_all = _person.set(pid), time.time()  # a thread starts without knowing whose check it is
    _depth.set(depth)
    _waits.set(depth != "quick" and not browser)
    try:
        t = targets()
        t = {**t, **_searched(t, load()["settings"])}  # switched-off kinds and unticked items are left out of the searches, "mentions" included
        jobs = {"passwords": [None], "breaches": t["emails"], "stealers": t["emails"], "copies": _gone_pages(load()), "accounts": t["emails"], "usernames": t["usernames"],
                "google": t["emails"], "mentions": [] if browser else searches(t, load()["settings"]["pages"], load())}
        with _lock:
            _run["total"] = sum(len(jobs[p]) for p in parts)
            _run["parts"] = [{"id": p, "state": "waiting", "done": 0, "total": len(jobs[p])} for p in parts]
        if not browser:
            scanlog.plan(parts, depth)
        for p in parts:
            if _run["stop"]:
                break
            scanlog.at(PARTS[p])
            _until.set(began_all + QUICK_ENDS.get(p, QUICK_END) if depth == "quick" else 0.0)
            _part(p, "now")
            began = time.time()
            try:
                got = _browser() if browser else globals()["_" + p](jobs[p])
            except Off as e:
                with _lock:
                    _run["errors"].append(str(e))
                    _queue.clear()  # it would be the same for the others
                _part(p, "skipped", str(e))
                break
            except Late:
                _part(p, "skipped", f"{PARTS[p]}: no time was left in the quick scan")
                continue
            except files.Bad as e:
                if _run["stop"]:
                    _part(p, "skipped")
                    break
                with _lock:
                    _run["errors"].append(f"{PARTS[p]}: {e}")
                _part(p, "skipped", f"{PARTS[p]}: {e}")
                continue
            with files._lock:
                d = load()
                if p == "copies":  # the Archive does not always answer: what it said before still counts
                    was = {x["url"]: x for x in (d["results"].get("copies") or {}).get("items", [])}
                    got = {"items": [was.get(x["url"], x) if x["found"] is None else x for x in got["items"]]}
                if p == "mentions":
                    now, before = time.time(), set(d["seen"])
                    for x in _rows(got):
                        x["new"] = x["url"] not in before and bool(before)  # the first check has nothing to compare with
                        d["seen"].setdefault(x["url"], now)
                if p == "passwords":  # you said False when it was only a guess from a leak: now the password itself is known, so you are told
                    was = {x["where"]: x["count"] for x in (d["results"].get(p) or {}).get("items", [])}
                    for x in got["items"]:
                        if x["count"] and was.get(x["where"]) == 0 and d["marks"].get("password/" + x["where"]) == "not":
                            k = "password/" + x["where"]
                            d["back"][k] = {"key": k, "title": x["where"], "url": "", "time": time.time()}
                d["results"][p] = {"time": time.time(), **got}
                if p == "usernames":
                    for (_, u), urls in _same(d["marks"], t["usernames"]).items():
                        for url in urls[:-1] if u else []:
                            forget(d, "account/" + url)  # an older mark of the same account, under another address
                _again(d, p, got, began)
                _save(d)
            _part(p, "done")
        with files._lock:  # the totals after each run, for "since the last check" and the trend lines
            d = load()
            prev = d["history"][-1] if d["history"] else {}
            now_sum = summary(d["results"], d["marks"])
            d["history"] = (d["history"] + [{"time": time.time(), **now_sum}])[-60:]
            _save(d)
        if not browser and not _run["stop"]:  # tell the bell the scan finished, and how much new it found
            _note_scan(pid, depth, prev, now_sum)
    except Exception as e:  # the page must always learn that it ended
        log.problem("incognito", e)
        with _lock:
            _run["errors"].append("Something went wrong. Try again.")
    finally:
        _depth.set("")
        _until.set(0.0)
        log.add("scan", f"{_scan_name(depth, browser)} {'was stopped' if _run['stop'] else 'finished'} after {time.time() - began_all:.0f} seconds" + (f": {_run['why']}" if _run["stop"] and _run.get("why") else ""))
        scanlog.end()
        with _lock:
            _run.update(running=False, step="", parts=[p if p["state"] == "done" else {**p, "state": "skipped"} for p in _run["parts"]])
            more = bool(_queue or _given)  # another person or browser results still to run: stay awake for them
        if not more:
            _release_awake()
        _person.reset(held)
        _next()


def _again(d, p, got, began):
    """Says so when this check really found what you marked as removed. The mark itself is yours: a scan never changes it."""
    left = got.get("left", [])
    got = {"items": [x for x in got["items"] if x.get("email", x.get("username")) not in left or p == "mentions"]}  # only what was looked at now
    if p == "usernames":  # only a dedicated tool resurrects a removed account: the quick built-in check has false hits, and must not override your "Removed"
        found = {"account/" + s["url"] for x in got["items"] for s in x.get("sites", []) if s.get("found") is True and not s.get("old") and set(s.get("by") or []) - {"Built-in check"}}
    elif p == "accounts":
        found = {"account/" + a["url"] for x in got["items"] for a in x.get("accounts", []) if a.get("found") is True and not a.get("old") and a.get("by")}
    elif p == "google":
        found = {"google/" + x["email"] for x in got["items"] if x.get("found") and not x.get("error")}
    elif p == "mentions":  # only a page that was opened after you said so: search results show pages long after they are gone
        found = {r["url"] for r in _rows(got) if r.get("on") == "yes" and not r.get("gone") and r.get("where") != "search"
                 and r.get("read", 0) > (d["removed"].get(r["url"]) or {}).get("time", 0)}
    else:
        return
    for k in found:
        was = d["removed"].get(k)
        if d["marks"].get(k) == "gone" and was and was["time"] < began:
            if k not in d["back"]:
                _say(f"Found again, though you marked it as removed: {was['title']}")
            d["back"][k] = {**was, "removed": was["time"], "time": time.time()}


def _rows(r):
    return [x for i in (r or {}).get("items", []) for x in i.get("results", [])]


def counts(y, marks):
    """Is this a page about you, as far as is known? Not when you said no, or when it was read and does not name you."""
    m = marks.get(y["url"])
    return m == "me" or (m not in ("not", "gone") and y.get("on") != "no" and not y.get("gone"))


def summary(res, marks=None, state=None):
    """The numbers on the dashboard's tiles. state: which of the accounts you marked correct are active or old."""
    from . import leaks as match
    def items(p):
        return (res.get(p) or {}).get("items") or []
    pw = items("passwords")
    marks = marks or {}

    def real(kind, k):  # not marked as a false hit or as removed
        return marks.get(f"{kind}/{k}") not in ("not", "gone")
    leaks = {b["name"].lower() for x in items("breaches") for b in x.get("breaches", []) if real("leak", b["name"])}

    def accts(fresh=False):  # fresh: only what the latest scan turned up (accounts kept from earlier scans are marked "old")
        s = {s_["url"] for x in items("usernames") for s_ in x.get("sites", []) if s_.get("found") is True and real("account", s_["url"]) and not (fresh and s_.get("old"))}
        s |= {u for x in items("mailbox") for u in ["https://" + x["host"]] if (x["sure"] or marks.get("account/" + u) == "me") and real("account", u)}
        s |= {a["url"] for x in items("accounts") for a in x.get("accounts", []) if a.get("found") is True and real("account", a["url"]) and not (fresh and a.get("old"))}
        return s
    sites = accts()
    sure = [k for k in ("account/" + u for u in sites) if marks.get(k) == "me"]
    life = [(state or {}).get(k) for k in sure]
    pages = {y["url"]: y.get("new") for x in items("mentions") for y in x.get("results", []) if counts(y, marks)}
    said = {spelling(u) for u in pages if marks.get(u) == "me"}  # one page in two spellings counts once
    return {"passwords": sum(1 for w in match.leaked(res, marks, targets()) if real("password", w)), "passwords_total": len(pw), "breaches": len(leaks), "stealers": len({(x["email"], *stealer_key(y)) for x in items("stealers") for y in x["computers"] if real("stealer", "|".join((x["email"], *stealer_key(y))))}),
            "accounts": len(sites), "accounts_now": len(accts(fresh=True)), "accounts_sure": len(sure), "accounts_active": life.count("active"), "accounts_old": life.count("old"),
            "google": sum(1 for x in items("google") if x.get("found") and real("google", x["email"])),
            "pages": len(pages), "pages_new": sum(1 for v in pages.values() if v), "pages_sure": len(said), "pages_open": len({spelling(u) for u in pages if not marks.get(u)} - {spelling(u) for u, m in marks.items() if m})}


def _note_scan(pid, depth, prev, now_sum):
    """A notification for the bell: this scan finished, and how many new things it found since the last one."""
    try:
        from . import notify
        new = now_sum.get("pages_new", 0) + sum(max(0, now_sum.get(f, 0) - prev.get(f, 0)) for f in ("passwords", "breaches", "stealers", "accounts", "google"))
        who = (targets().get("name") or "") if pid else ""
        name = {"quick": "Quick Scan", "deep": "Deep Scan"}.get(depth, "Scan")
        title = f"🔍 {name} finished" + (f" — {who}" if who else "")
        text = f"Found {new} new {'thing' if new == 1 else 'things'}. Look in Incognito." if new else "Nothing new this time."
        notify.record(f"scan:{pid}:{time.time_ns()}", title, text, "scan")
    except Exception as e:  # the scan still finished; the bell just misses it
        log.problem("incognito notify", e)


def _passwords(_):
    _step("Checking passwords against known leaks")
    try:
        items = vault.entries()
    except files.Bad:
        raise files.Bad("unlock the password vault in Settings first, then check again.")
    hashes = [hashlib.sha1(e["password"].encode()).hexdigest().upper() if e["password"] else "" for e in items]
    ranges = call("/pwned-range", {"prefixes": sorted({h[:5] for h in hashes if h})}) if any(hashes) else {}
    rows, seen = [], {}
    for i, (e, h) in enumerate(zip(items, hashes), 1):
        if h:
            where = e["where"] or f"Line {i}"
            n = seen[where] = seen.get(where, 0) + 1  # two passwords for the same email are still two
            rows.append({"where": f"{where} ({n})" if n > 1 else where, "count": ranges.get(h[:5], {}).get(h[5:], 0), **({"changed": e["changed"]} if e.get("changed") else {})})
    for r in rows:
        if r["count"]:
            _found(r["where"], "Leaked password", r["where"], f"Seen {r['count']:,} times in leaks", bad=True)
    clean = sum(1 for r in rows if not r["count"])
    _say(f"{clean} of {len(rows)} passwords {'is' if clean == 1 else 'are'} in no known leak")
    if "breaches" not in [p["id"] for p in _run["parts"] if p["state"] == "waiting"]:  # otherwise when the emails were looked up as well
        _match({**load()["results"], "passwords": {"items": rows}})
    _step("", 1)
    return {"items": rows}


def _match(res):
    """Passwords in the vault that belong to an email or a website in a leak: shown in the live view, and counted."""
    from . import leaks
    marks = load()["marks"]
    rows = {w: x for w, x in leaks.leaked(res, marks, targets()).items() if marks.get("password/" + w) != "not"}
    with _lock:
        live = _run["live"].setdefault("passwords", set()) if rows else set()
        for w, x in rows.items():
            if w not in live:
                live.add(w)
                _event("found", x["say"][:300], what="Leaked password", title=w[:200], bad=True, url="")


def _breaches(emails):
    key, rows, emails = load()["settings"].get("hibp_key", ""), [], _due("breaches", emails)
    for e in emails:
        if _run["stop"]:
            break
        _step(f"Looking for {e} in known leaks")
        try:
            r = call("/email-breaches", {"email": e, "hibp_key": key})
        except Late:
            break
        rows.append({"email": e, "source": r["source"], "breaches": r["breaches"]})
        for b in r["breaches"]:
            _found(b["name"].lower(), "Email in a leak", " · ".join(x for x in (b["name"], str(b.get("date") or "")[:4]) if x),
                   " · ".join(x for x in (e, ", ".join(b.get("data") or [])) if x), bad=True)
        if not r["breaches"]:
            _say(f"{e} is in no known leak")
        _step("", 1)
    out = _rest("breaches", "email", emails, rows)
    _match({**load()["results"], "breaches": out})
    return out


def stealer_key(x):
    """What makes one infected computer different from another."""
    return x["date"], x["computer"], x["virus"]


def _stealers(emails):
    """Hudson Rock: was this email's password copied from a computer by a virus?"""
    rows, emails = [], _due("stealers", emails)
    for i, e in enumerate(emails):
        if _run["stop"]:
            break
        _step(f"Asking Hudson Rock if a virus copied passwords of {e}")
        if i:
            time.sleep(GAP)
        try:
            rows.append({"email": e, "computers": call("/stealers", {"email": e}, 40)["computers"]})
        except Late:
            break
        for x in rows[-1]["computers"]:
            _found("|".join((e, *stealer_key(x))), "Infected computer", x["computer"] or "Unknown computer", " · ".join(y for y in (e, x["date"][:4], x["virus"]) if y), bad=True)
        if not rows[-1]["computers"]:
            _say(f"{e} is not among the infected computers that Hudson Rock knows")
        _step("", 1)
    return _rest("stealers", "email", emails, rows)


def _gone_pages(d):
    """[(address, title)] of what you marked as removed. An account needs a page of its own: a bare website is not about you."""
    return [(x["url"], x["title"]) for x in d["removed"].values() if x["url"].startswith("http") and (x["kind"] == "page" or x["kind"] == "account" and len(urlsplit(x["url"]).path) > 1)][:100]


def _copies(pages):
    """Does the Internet Archive still show what was removed?"""
    rows = []
    for i, (u, title) in enumerate(pages):
        if _run["stop"]:
            break
        _step("Looking for old copies in the Internet Archive")
        if i:
            time.sleep(GAP)
        try:
            r = call("/archive", {"url": u}, 100)
        except files.Bad:
            r = {"found": None}
        rows.append({"url": u, "title": title, "found": r["found"], **{k: r.get(k, "") for k in ("first", "last", "link")}})
        if r["found"]:
            _found(u, "Old copy in the Internet Archive", title, f"copies from {r['first'][:4]} to {r['last'][:4]}", bad=True, url=r["link"])
        _step("", 1)
    if not pages:
        _say("Nothing is marked as removed yet, so there are no old copies to look for")
    return _rest("copies", "url", [u for u, _ in pages], rows)


def old_copies(d):
    """The removed pages that the Archive still has."""
    now = {u for u, _ in _gone_pages(d)}
    return [x for x in (d["results"].get("copies") or {}).get("items", []) if x["found"] and x["url"] in now]


def _accounts(emails):
    deep = _depth.get() == "deep"
    tools, inst = _tools(), installed() or {}
    more = tools["userscanner"] and inst.get("userscanner")
    more_holehe = tools.get("holehe") and inst.get("holehe")
    rows, emails = [], _due("accounts", emails)
    before = {x["email"]: x for x in (load()["results"].get("accounts") or {}).get("items", [])}  # every scan keeps what the ones before found
    marks = load()["marks"]
    marked = {_site_key(k.removeprefix("account/")): k.removeprefix("account/") for k in marks if k.startswith("account/")}
    known = {}

    def same(rows_):  # as in _usernames: a site keeps the address that you know it by
        return [{**a, "url": known.get(_site_key(a["url"]), a["url"])} for a in rows_]

    def there(rows_, fresh, key):  # what an earlier scan found and this one found too is not only from earlier
        now = {key(a["url"]) for a in fresh}
        for a in rows_:
            if a.get("old") and a.get("found") is True and key(a["url"]) in now:
                del a["old"]
    for e in emails:
        known = {**{_site_key(a["url"]): a["url"] for a in before.get(e, {}).get("accounts", [])}, **marked}
        if _run["stop"]:
            break
        _step(f"Looking where {e} shows")
        try:
            row = {"email": e, "accounts": same(call("/email-accounts", {"email": e})["accounts"]), "checked": "", "error": ""}
        except Late:
            break
        if e in before:  # keep what earlier scans found, and anything you judged, so nothing you confirmed is lost
            have = {_site_key(a["url"]) for a in row["accounts"]}
            row["accounts"] += [{**a, "old": True} for a in before[e]["accounts"]
                                if _site_key(a["url"]) not in have and marks.get("account/" + a["url"], "") != "not"
                                and (a.get("found") is True or a.get("by") or marks.get("account/" + a["url"], "") in ("me", "gone"))]
            row["checked"] = before[e].get("checked", "")
        checks = []  # rebuilt from the tools that run this scan, so the note never piles up across scans
        if more:
            _step(f"Looking for accounts of {e} with user-scanner (about 150 sites, a few minutes)")
            try:
                r = call("/user-scanner", {"email": e}, 660)
                have = {_site_key(a["url"]) for a in row["accounts"] if a.get("found") is True}
                row["accounts"] += [{**a, "url": a["url"].rstrip("/"), "by": "user-scanner"} for a in same(r["sites"]) if _site_key(a["url"]) not in have]
                there(row["accounts"], r["sites"], _site_key)
                checks.append(f"user-scanner: {r['checked']} sites answered, {r['unsure']} did not")
            except files.Bad as x:
                row["error"] = f"user-scanner: {x}"
        if more_holehe and not _run["stop"]:
            _step(f"Looking for accounts of {e} with Holehe (about 120 sites)")
            try:
                r = call("/holehe", {"email": e}, 660)
                have = {_host_key(a["url"]) for a in row["accounts"]}  # one platform per host: a Holehe trace adds nothing if that site is already here
                row["accounts"] += [{**a, "url": a["url"].rstrip("/"), "by": "Holehe"} for a in same(r["sites"]) if _host_key(a["url"]) not in have]
                there(row["accounts"], r["sites"], _host_key)
                checks.append(f"Holehe: {r['checked']} sites")
            except files.Bad as x:
                row["error"] = (row["error"] + " · " if row["error"] else "") + f"Holehe: {x}"
        if checks:  # only replace the kept note when something actually ran this time
            row["checked"] = " · ".join(checks)
        if _run["stop"] and len(checks) < bool(more) + bool(more_holehe):  # you stopped it before every tool was done
            row.update(cut=True, error="")
        rows.append(row)
        for a in row["accounts"]:
            if a.get("found") is True:
                _found(a["url"], "Your email shows here", a["site"], e, url=a["url"], again=bool(a.get("old")))
        _step("", 1)
        if deep:
            _checkpoint("accounts", "email", emails, rows)  # keep each finished email, in case a long scan is cut short
    return _rest("accounts", "email", emails, rows)


def installed():
    """Which extra programs the check helper has. None if the helper is not running."""
    try:
        return call("/tools", {}, 10)
    except (Off, files.Bad):
        return None


def _site_key(url):
    s = urlsplit(url.lower())
    return (s.netloc.removeprefix("www.") + s.path).rstrip("/")


TRACKING = re.compile(r"utm_|mtm_|(?:fbclid|gclid|gclsrc|dclid|msclkid|yclid|igshid|igsh|mc_cid|mc_eid|_ga|_gl|srsltid|ref_src)(?:=|$)", re.I)  # says where a visitor came from, not which page


@lru_cache(30_000)  # asked for the same few thousand addresses again and again
def spelling(key):
    """The same for every way to write one address: with or without www, https, a last slash and tracking words, or at vk.ru for vk.com. key: "account/…", or
    "page/…" or a page's address alone. In the address of a page capital letters can matter."""
    kind, _, url = key.partition("/") if key.startswith(("account/", "page/")) else ("page", "", key)
    try:
        s = urlsplit(url)
    except ValueError:
        return kind, url
    words = "&".join(w for w in s.query.split("&") if w and not TRACKING.match(w))
    place = s.fragment if kind == "account" or s.fragment.startswith(("/", "!")) else ""  # a place in the page, not another page
    said = unquote(s.path).rstrip("/") + (f"?{words}" if words else "") + (f"#{place}" if place else "")
    host = s.netloc.lower().removeprefix("www.")
    return kind, platforms.TWINS.get(host, host) + (said.lower() if kind == "account" else said)


@lru_cache(30_000)
def _host_key(url):
    """One platform, by its host alone: the same site from several tools, or under different paths, counts once."""
    return urlsplit(url.lower()).netloc.removeprefix("www.") or _site_key(url)


def _names(url, u):
    """Is this the address of the account u? The name must stand alone in it: kim is not in /kimberly."""
    s = urlsplit(url)
    host = s.netloc.lower().removeprefix("www.").split(".")
    return (len(host) > 2 and host[0] == u.lower()) or bool(re.search(rf"(?<![\w.-]){re.escape(u)}(?![\w.-])", unquote(s.path + "?" + s.query), re.I))


def _same(marks, users):
    """{(platform, username): [the addresses you marked, the newest mark last]}. Tools write one account in different ways, such as
    www.site.com/profile/kim and site.com/u/kim. Username "" when the address does not say whose it is."""
    out = {}
    for k in marks:
        if k.startswith("account/"):
            url = k.removeprefix("account/")
            out.setdefault((_host_key(url), next((u.lower() for u in users if _names(url, u)), "")), []).append(url)
    return out


def forget(d, k):
    for x in ("marks", "state", "removed", "back"):
        d[x].pop(k, None)
    for x in ("state", "wish"):
        d[x].pop("page/" + k, None)  # pages have their mark under the address alone


def new_vault():
    """The vault was reset: what the last check said about its passwords must not stick to new ones of the same name."""
    with person(""), files._lock:
        d = load()
        d["results"].pop("passwords", None)
        for k in {k for x in ("marks", "back", "state") for k in d[x] if k.startswith("password/")}:
            forget(d, k)
        _save(d)


def others(d, k, users):
    """The other addresses under which you marked this same account."""
    if not k.startswith("account/"):
        return []
    url = k.removeprefix("account/")
    near = [m for m in d["marks"] if m.startswith("account/") and _host_key(m.removeprefix("account/")) == _host_key(url)]  # only the same platform can be the same account
    return ["account/" + x for (_, u), urls in _same(near, users).items() if u and url in urls for x in urls if x != url]


def _usernames(users):
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import copy_context
    quick, users = _depth.get() == "quick", _due("usernames", users)
    use, have = _tools(), {} if quick else installed() or {}
    before = {x["username"]: x for x in (load()["results"].get("usernames") or {}).get("items", [])}  # every scan keeps what the ones before found
    marks = load()["marks"]
    mine = _same(marks, targets()["usernames"])

    clock = lambda: time.time() - _run["paused"]  # stands still while the scan waits for the internet  # noqa: E731

    def maigret(u, full, leave, add, drop):
        """leave: the sites that are done, also when this fails. When the internet goes away in the middle, it goes on with the others."""
        for _ in range(10):
            began = time.time()
            r = call("/maigret", {"username": u, "all": full, "leave": list(leave)}, 3870 if full else 2070)
            add(r["sites"], "Maigret", r.get("gone"))
            drop(r, "Maigret")
            leave += r.get("done") or []
            if not r.get("gone"):
                return r.get("skipped")
            _wait(began)
        raise files.Bad("The internet went away again and again.")

    def one(u, row=None, main=False):
        """row: what was found until now, when only what is missing is searched. main: only the most popular sites, the others come later."""
        if _run["stop"]:
            return row
        got, todo = row, list(dict.fromkeys([*row.get("failed", []), *(["maigret"] if row.get("rest") else [])])) if row else ["sherlock", "maigret"]
        leave = list(row.get("leave") or []) if row else []
        if not row:
            _step(f"Looking for the username {u} on about 30 sites")
            try:
                got = call("/username", {"username": u})
            except Late:
                return None
        told, ran, failed, hidden = set(), {"sherlock", "maigret"} - set(todo), [], dict((row or before.get(u, {})).get("hidden") or {})
        # an account keeps the address you know it by, whatever this scan's tools write: your marks belong to that address
        known = {**hidden, **{_host_key(s["url"]): s["url"] for s in before.get(u, {}).get("sites", []) if s.get("found") is True}, **{h: urls[-1] for (h, who), urls in mine.items() if who == u.lower()}}
        sites, checked, errors = {}, {"Built-in check": f"{len(got['sites'])} sites"}, []
        nobody, every, loose = dict((row or {}).get("nobody") or {}), set((row or {}).get("every") or []), set()  # what a tool found where there is no account; where the site says yes to every name; what it could not make sure of

        def broke(tool, name, e, began, most):
            errors.append(f"{name}: {e}")
            if clock() - began < most / 2 and not _run["stop"]:  # one that ran out of time would do so again
                failed.append(tool)

        def add(rows_, by, unsure=False):
            for s in rows_:
                k = _host_key(s["url"])  # one entry per platform, however many tools (or paths) report it
                s = {**s, "url": known.get(k, s["url"])}
                mk = marks.get("account/" + s["url"], "")  # your own judgement on this exact account
                if mk == "not":
                    hidden[k] = s["url"]
                if s["found"] is True and (mk == "not" or (mk == "gone" and by == "Built-in check")):
                    continue  # you marked it False (not yours) or Removed: a fresh hit must not raise it again. The built-in check in particular keeps re-finding real accounts that are not yours (common usernames on PyPI, Last.fm); only a dedicated tool may bring a Removed one back, through _again
                x = sites.setdefault(k, {"site": s["site"], "url": s["url"], "found": s["found"], "by": [], "info": {}})
                if s["found"] is True:
                    if x["found"] is not True:  # the first tool to confirm the account gives it its name and address
                        x["site"], x["url"] = s["site"], s["url"]
                    x["found"] = True
                    (loose.add if unsure and k not in told else loose.discard)(k)
                    x.pop("old", None)  # it is there now, not only in an earlier scan
                    if by not in x["by"]:
                        x["by"].append(by)
                    if k not in told:
                        told.add(k)
                        _found(x["url"], "Account found", x["site"], f"{u} · found by {by}", url=x["url"])
                x["info"].update(s.get("info") or {})
                if s.get("tags"):
                    x["tags"] = s["tags"]

        def drop(r, by):
            """Where the tool now knows that there is no account, an earlier find of the same tool goes too, unless you marked it."""
            here = {_host_key(s["url"]) for s in r["sites"] if s["found"] is True}
            every.update(r.get("any") or [])
            for url in r.get("nobody") or []:
                k = _host_key(url)
                x = sites.get(k)
                if k in here or k in hidden:
                    continue
                nobody[k] = url
                if x and x["found"] is True and (x.get("old") or k in loose) and not marks.get("account/" + x["url"]):
                    x["by"] = [t for t in x.get("by") or [] if t != by]
                    if not x["by"]:
                        del sites[k]
        if row:
            sites, checked = {_host_key(s["url"]): s for s in row["sites"]}, dict(row["checked"])
            known.update({k: s["url"] for k, s in sites.items()})
            told.update(k for k, s in sites.items() if s["found"] is True and not s.get("old"))
            errors += [e for e in row["errors"] if e.split(":")[0].lower() not in todo]
        else:
            add(got["sites"], "Built-in check")
        for s in [] if row else before.get(u, {}).get("sites", []):  # keep what earlier scans found, and anything you judged, so nothing you confirmed is lost
            k = _host_key(s["url"])
            s = {**s, "url": known.get(k, s["url"])}
            mk = marks.get("account/" + s["url"], "")
            if mk == "not":
                hidden[k] = s["url"]
            x = sites.get(k)
            if (x is not None and x["found"] is True) or mk == "not":
                continue  # found fresh this scan, or you said it is not yours
            if s.get("found") is True or mk in ("me", "gone") or (x is None and set(s.get("by") or []) - {"Built-in check"}):
                sites[k] = {**s, "old": True}
                if s.get("found") is True:
                    _found(s["url"], "Account found", s["site"], u, url=s["url"], again=True)
        if u in before and not row:
            checked = {**{k: v if "earlier" in v else v + ", earlier" for k, v in before[u].get("checked", {}).items()}, **checked}
        began = clock()
        if use.get("sherlock") and have.get("sherlock") and "sherlock" in todo:
            # trim Sherlock only when Maigret truly sweeps its whole catalogue; on top-500, the overlap map would skip sites Maigret never checked
            trim = bool(use.get("maigret_all") and have.get("maigret"))
            _step(f"Looking for the username {u} with Sherlock ({'the sites Maigret does not cover' if trim else 'about 400 sites'})")
            try:
                r = call("/sherlock", {"username": u, "trim": trim}, 1260)
                add(r["sites"], "Sherlock")
                drop(r, "Sherlock")
                checked["Sherlock"] = f"{r['checked']} sites"
                ran.add("sherlock")
            except files.Bad as e:
                broke("sherlock", "Sherlock", e, began, 960)
        began = clock()
        if use.get("maigret") and have.get("maigret") and "maigret" in todo and not _run["stop"]:
            full = bool(use.get("maigret_all")) and not main
            n = "over 10,000" if full else "500"
            _step(f"Looking for the username {u} with Maigret ({'the 500 most popular sites' if main else f'{n} sites, this can take a while'})")
            try:
                away = maigret(u, full, leave, add, drop)
                checked["Maigret"] = f"{n} sites" + (f" without {away:,} that did not answer the last times" if away else "")
                ran.add("maigret")
            except files.Bad as e:
                broke("maigret", "Maigret", e, began, 3660 if full else 1860)
        _step("", 1)
        nobody = {k: url for k, url in nobody.items() if (sites.get(k) or {}).get("found") is not True}
        none = {"nobody": nobody, "every": sorted(every & set(nobody.values()))} if nobody else {}
        if _run["stop"] and not quick and any(use.get(t) and have.get(t) and t not in ran for t in ("sherlock", "maigret")):  # you stopped it before every tool was done
            return {"username": u, "sites": list(sites.values()), "by_hand": got["by_hand"], "checked": checked, "errors": [], "hidden": hidden, "cut": True, **none}
        return {"username": u, "sites": list(sites.values()), "by_hand": got["by_hand"], "checked": checked, "errors": errors, "hidden": hidden, **none, **({"failed": failed} if failed else {}),
                **({"rest": True} if main else {}), **({"leave": leave} if leave and (main or failed) else {})}
    if quick:  # three at a time
        with ThreadPoolExecutor(3) as pool:
            rows = list(pool.map(lambda job: job[0].run(one, job[1]), [(copy_context(), u) for u in users]))
    else:
        rows, bad = [None] * len(users), 0

        def turn(i, again=False, main=False):
            nonlocal bad
            u, began = users[i], time.time()
            if not _run["stop"]:
                scanlog.at(f"username {i + 1} of {len(users)}" + (", again" if again else ", the most popular sites" if main else ""))
            try:
                rows[i], bad = one(u, rows[i], main), 0
            except Exception as e:
                bad += 1
                if not isinstance(e, files.Bad) or (bad > 1 and not again and not _run["stop"]):  # two in a row: it is not about this username
                    log.add("problem", f"Username {i + 1} of {len(users)} ({u}) ended the check of all usernames after {time.time() - began:.0f} s, {len(users) - i - 1 if not again else 0} were not reached: {type(e).__name__}: {e}", True)
                    raise
                if not _run["stop"]:
                    _step("", 1)
                    log.add("problem", f"Username {i + 1} of {len(users)} ({u}) could not be checked: {e}", True)
                    if again:
                        with _lock:
                            _run["errors"].append(f"{PARTS['usernames']}: {u} could not be checked and comes first in the next scan. {e}")
            _checkpoint("usernames", "username", users, rows)  # keep each finished username, in case a long scan is cut short
            scanlog.username(i + 1, len(users), u, rows[i], time.time() - began, before.get(u, {}), again, main)
        if use.get("maigret_all") and use.get("maigret") and have.get("maigret"):  # so that a scan that ends early has something for each username
            log.add("scan", "Usernames: the 500 most popular sites first, for all of them, and then all other sites")
            _more(len(users))
            for i in range(len(users)):
                turn(i, main=True)
            bad = 0
        for i in range(len(users)):
            if not _run["stop"] or not rows[i]:
                turn(i)
        once_more = [i for i, r in enumerate(rows) if not r or r.get("failed") or r.get("rest")]
        if once_more and not _run["stop"]:
            log.add("scan", f"Usernames: {len(once_more)} of {len(users)} did not work completely and {'is' if len(once_more) == 1 else 'are'} tried once more")
            _more(len(once_more))
            for i in once_more:
                turn(i, True)
        done = sum(1 for r in rows if r and not any(r.get(k) for k in ("cut", "failed", "rest")))
        log.add("scan", f"Usernames: {done} of {len(users)} done" + (f", {len(users) - done} left for the next scan" if done < len(users) else ""))
    return _rest("usernames", "username", users, [r for r in rows if r])


def google_sign_in(text):
    """Signs GHunt in to Google. text: the code from Google's page, alone or with something around it, or what the extension GHunt Companion copied."""
    text = text.strip().replace("oauth2_4%2F", "oauth2_4/")
    if "oauth2_4/" not in text:
        try:  # the extension also puts the cookies of the account in it. They stay here
            text = str(json.loads(base64.b64decode("".join(text.split()), validate=True))["oauth_token"])
        except (ValueError, KeyError, TypeError):
            text = ""
    m = re.search(r"oauth2_4/[A-Za-z0-9_./~+=-]{10,2000}", text)
    if not m:
        raise files.Bad("That is not the code. It starts with oauth2_4/ and is the value of the cookie oauth_token.")
    return call("/ghunt-login", {"code": m[0]}, 150)


def google_sign_out():
    """Was GHunt signed in to Google? Now it is not."""
    return bool(call("/ghunt-logout", {}, 15).get("was"))


def _google(emails):
    have = installed() or {}
    if not have.get("ghunt"):
        raise files.Bad("GHunt is not installed. Run the installer again.")
    if not have.get("ghunt_signed_in"):
        raise files.Bad("GHunt is not signed in to Google yet. Sign it in under Settings, Scans.")
    rows, was = [], {x["email"]: x for x in (load()["results"].get("google") or {}).get("items", []) if x.get("found")}
    for e in emails:
        if _run["stop"]:
            break
        _step(f"Looking for a Google account behind {e} with GHunt")
        try:
            got = call("/ghunt", {"email": e}, 330)
            rows.append({"email": e, **got, **{k: v for k, v in was.get(e, {}).items() if k in got and got[k] is None}})  # a part that gave no answer this time: keep what was known
            if rows[-1].get("found"):
                _found(e, "Public Google account", rows[-1].get("name") or e, e, url=rows[-1].get("maps") or "")
            else:
                _say(f"No public Google details for {e}")
        except files.Bad as x:
            if _run["stop"]:
                break  # this one is for the next scan
            rows.append({"email": e, "found": None, **was.get(e, {}), "error": str(x)})  # no answer does not mean that the account is gone
        _step("", 1)
    return _rest("google", "email", emails, rows)


def _known(d):
    """{page: what an earlier check read there}, so a page is not opened again every time."""
    return {x["url"]: x for x in _rows(d["results"].get("mentions")) if x.get("read")}


def _page(r):
    host = (urlsplit(r["url"]).hostname or "").removeprefix("www.")
    _found(r["url"], "Podcast that names you" if r.get("where") == "podcast" else "Page that names you",
           r.get("page_title") or r.get("title") or r["url"], " · ".join(x for x in (host, r.get("quote") or "") if x), url=r["url"])


def _look(urls, who, t, s, known=None, tell=True, had=(), most=None):
    """Opens the pages, four at a time, and says for each whether you are named there. most: how many are opened; the known ones do not count."""
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import copy_context
    terms = _terms(t)
    # what a page may give away about you, and what to call it
    secret = {**t.get("private", {}), **({t["address"]: "home address"} if len(t["address"]) > 6 else {}),
              **{e: "email" for e in t["emails"]}, **{p: "phone number" for p in t["phones"]}}
    also = list(dict.fromkeys([*secret, *words(t, s), *terms]))[:60]
    sig = hashlib.sha1(json.dumps([who, sorted(also)]).encode()).hexdigest()[:12]  # other names or words: read again
    out, todo = {}, []
    for u in urls:
        k = (known or {}).get(u)
        if k and k.get("sig") == sig and time.time() - k["read"] < 30 * 86400:
            out[u] = {f: k[f] for f in ("on", "quote", "where", "names", "also", "shows", "date", "gone", "why", "read", "sig", "page_title") if f in k}
        else:
            todo.append(u)
    todo = todo[:most]

    def one(u):
        if tell and _run["stop"]:
            return u, {"on": "unknown", "why": "The scan was stopped before this page was opened.", "page_title": "", "shows": [], "also": []}
        try:
            r = call("/page", {"url": u, "names": who, "terms": terms[:60], "also": also}, 60)
            r["shows"] = list(dict.fromkeys(secret[a] for a in r.get("also", []) if a in secret))
            r["also"] = [a for a in r.get("also", []) if a not in t.get("private", {}) and a != t["address"]]
        except files.Bad as e:
            r = {"on": "unknown", "why": str(e)}
        r["page_title"] = r.pop("title", "")
        if r["on"] != "unknown" or r.get("gone"):  # what could not be opened is tried again next time
            r["read"] = time.time()
        if tell:
            _step("Opening the pages found, to see if they name you", 1)
            if r["on"] == "yes" and u not in had:
                _page({"url": u, **r})
        return u, {**r, "sig": sig}
    if tell:
        _more(len(todo))
    here = [copy_context() for _ in todo]  # so that these also wait for the internet
    with ThreadPoolExecutor(4) as pool:
        out.update(pool.map(lambda c, u: c.run(one, u), here, todo))
    return out


def _terms(t):
    return [*t["emails"], *t["phones"], *t["usernames"], *t.get("domains", []), *(w for p in t.get("plates", []) for w in plate_forms(p))]


def _earlier(d, who, terms):
    """What the last check found. If it was for another name, such as only a first name: only what still names you."""
    from app.pages import named
    last = d["results"].get("mentions") or {}
    return [r for r in _rows(last) if last.get("who") == who or d["marks"].get(r["url"]) == "me"
            or named("\n".join(r.get(k) or "" for k in ("title", "page_title", "text", "quote")), who, terms)]


def _check(rows, urls, d, t, who, earlier):
    """Opens the pages and writes into the rows whether they name you. Tells the live view."""
    from app.pages import named
    s, terms = d["settings"]["pages"], _terms(t)
    known = {u: x for u, x in _known(d).items() if x["read"] > (d["removed"].get(u) or {}).get("time", 0)}  # removed since: read it again
    before = {r["url"]: dict(r) for r in earlier if r.get("on") == "yes"}
    read = _look(urls, who, t, s, known, had=before, most=MOST)
    told = {u for u, r in read.items() if r["on"] == "yes" and known.get(u, {}).get("read") != r.get("read")}  # shown while reading
    for r in rows:
        was = before.get(r["url"])
        r.update(read.get(r["url"], {}))
        if was and r.get("on", "unknown") == "unknown" and not r.get("gone"):  # closed today, but it named you before
            r.update({k: was[k] for k in ("on", "quote", "where", "names", "also", "date") if k in was})
        elif r.get("on", "unknown") == "unknown" and not r.get("gone") and named(f"{r['title']}\n{r['text']}", who, terms):
            r.update(on="yes", where="search", quote=r["text"])  # the site lets no program in, but the search result names you
    fine = {r["url"]: r for r in rows if r.get("on") == "yes" and not r.get("gone") and d["marks"].get(r["url"]) not in ("not", "gone")}
    for u, r in fine.items():
        if u not in told and u not in before:
            _page(r)
    old = [u for u in fine if u in before]
    if old:  # known from an earlier check: counted, not shown one by one again
        with _lock:
            _run["live"].setdefault("pages", set()).update(old)
        _say(f"{len(old)} {'page that names you was' if len(old) == 1 else 'pages that name you were'} known from an earlier check")


def _browser():
    """Checks the results you brought from your own browser. Everything found before stays as it is."""
    d, t = load(), targets()
    who, last = names(t, d["settings"]["pages"]), d["results"].get("mentions") or {}
    with _lock:
        given = [g[1:] for g in _given if g[0] == _person.get()]
        _given[:] = [g for g in _given if g[0] != _person.get()]
    earlier = _earlier(d, who, _terms(t))
    keep = {r["url"] for r in earlier}
    items = [{**x, "results": [r for r in x["results"] if r["url"] in keep]} for x in last.get("items", [])]
    with _lock:
        _run["live"]["pages"] = {r["url"] for x in items for r in x["results"] if counts(r, d["marks"])}
    fresh = {}
    for label, rows in given:
        _say(f"{len(rows)} results came from {label}")
        x = next((x for x in items if x["query"] == label), None)
        if not x:
            x = {"query": label, "results": []}
            items.append(x)
        have = {r["url"] for r in x["results"]}
        for r in rows:
            if r["url"] not in have:
                x["results"].append(r)
            fresh.setdefault(r["url"], next(y for y in x["results"] if y["url"] == r["url"]))
    urls = [u for u in fresh if d["marks"].get(u) != "not"]
    _check(list(fresh.values()), urls, d, t, who, earlier)
    return {"items": items, "late": last.get("late", ""), "left": last.get("left", []), "who": who}


PAUSE = 45  # seconds
MOST = 150  # pages opened in one check


def _mentions(jobs):
    d, t = load(), targets()
    s = d["settings"]["pages"]
    who, items, late, pauses = names(t, s), {}, "", 0
    left = [tuple(x) for x in (d["results"].get("mentions") or {}).get("left", [])]
    jobs = sorted(jobs, key=lambda j: j not in left)  # what the last check did not get to comes first
    left = []
    if not who:
        _say("Your full name is not saved, so only your emails, phone numbers and usernames are searched")
    earlier = _earlier(d, who, _terms(t))

    def add(label, rows, error=""):
        x = items.setdefault(label, {"query": label, "results": []})
        have = {r["url"] for r in x["results"]}
        for r in rows:
            if r["url"] not in have:
                have.add(r["url"])
                x["results"].append(r)
        if error:
            x["error"] = error
    # news first: articles that name you only in their text
    news = [f'"{n}"' for n in who] + [f'"{e}"' for e in _searched(t, d["settings"])["emails"]]  # not the ones you unticked
    if who:
        news += [q for q, _ in jobs if q.startswith(f'"{who[0]}" ')]
    news = list(dict.fromkeys(news))[:20]
    _more(len(news))
    for i, q in enumerate(news):
        if _run["stop"]:
            raise files.Bad("the scan was stopped.")  # nothing was searched yet, so what was found before stays
        _step(f"Searching the news for {q}")
        try:
            add("News", call("/news", {"query": q})["results"])
        except files.Bad as e:
            add("News", [], str(e))
            _step("", len(news) - i)
            break
        _step("", 1)
    keys = d["settings"].get("search_keys") or {}
    paid = [e for e in PAID if keys.get(e)]  # the paid engines you have a key for, best first
    chain = paid + ["duckduckgo"] if s.get("paid_first", True) else ["duckduckgo"] + paid  # which engine answers, and who takes over next
    answered = set()  # by a paid engine: it is not asked by region, so the same words again would only cost you more
    works = set()  # engines that answered in this scan
    moved, misses = [], {}  # an engine that is spent, or fails twice in a row, leaves the chain and the next one does the rest

    def leave(eng, msg):
        chain.remove(eng)
        if chain:
            moved.append(f"{msg} {ENGINES[chain[0]]} did the rest.")
            _say(f"{msg} {ENGINES[chain[0]]} does the rest")
    for i, (q, region) in enumerate(jobs):
        if _run["stop"]:
            late, left = f"You stopped the scan after {i} of {len(jobs)} searches. The next one starts with the rest.", jobs[i:]
            break
        waited, turn = False, list(chain)
        while turn:
            eng = turn[0]
            if eng != "duckduckgo" and q in answered:
                break
            _step(f"Searching {ENGINES[eng]} for {q}")
            try:
                body = {"query": q, "region": region} if eng == "duckduckgo" else {"query": q, "service": eng, "key": keys[eng]}
                add(q, call("/mentions", body)["results"])
                misses[eng] = 0
                works.add(eng)
                if eng != "duckduckgo":
                    answered.add(q)
            except files.Bad as e:
                msg, last = str(e), len(chain) == 1
                if eng != "duckduckgo" and ("limit is used up" in msg or "did not accept the key" in msg):
                    leave(eng, msg)  # this engine is spent, or its key is wrong: the next one does the rest
                    turn.pop(0)
                    if turn:
                        continue  # try this same search on the next engine
                    if not last:
                        add(q, [], msg)
                        break
                    late, left = f"All of your search engines hit a limit after {i} of {len(jobs)} searches. The next check starts with the rest.", jobs[i:]
                elif eng == "duckduckgo" and "human check" in msg:
                    if not last:
                        leave(eng, msg)  # DuckDuckGo wants a human: let a paid engine take over the rest
                        turn.pop(0)
                        if turn:
                            continue
                        add(q, [], msg)
                        break
                    if waited or pauses >= 5 or not i:  # it said no and nothing else is left: stop, never try to get around it
                        late = (f"DuckDuckGo asked for a human check after {i} of {len(jobs)} searches. The next check starts with the rest. "
                                "To go on now, use Search in your own browser below.")
                        _say("DuckDuckGo wants a human now, so its searches wait. You can search in your own browser instead")
                        left = jobs[i:]
                    else:  # it may only want us slower: one wait, then the same search once more
                        waited, pauses = True, pauses + 1
                        _step("DuckDuckGo asked to slow down. Waiting a little")
                        time.sleep(PAUSE)
                        continue
                else:  # perhaps a problem with just this search: the next engine does it, and this one gets one more chance
                    if not (eng in works and "on its free plan" in msg):  # it only does not take this kind of search
                        misses[eng] = misses.get(eng, 0) + 1
                    turn.pop(0)
                    if misses.get(eng, 0) > 1 and not last:
                        leave(eng, msg)
                    if turn and not _run["stop"]:
                        continue
                    add(q, [], msg)
            break
        if late:
            _step("", len(jobs) - i)
            break
        _step("", 1)
    if s["podcasts"] and not _run["stop"]:
        for n in who:
            _step(f"Looking for {n} in podcasts")
            try:
                got = call("/podcasts", {"name": n, "country": {"ee-et": "EE", "lv-lv": "LV", "lt-lt": "LT", "fi-fi": "FI", "se-sv": "SE",
                                                              "ru-ru": "RU", "de-de": "DE", "uk-en": "GB"}.get(s["region"], "US")})["results"]
                # the directory's own text names you, so there is nothing to open
                add("Podcasts", [{**x, "on": "yes", "where": "podcast", "quote": x["text"]} for x in got])
            except files.Bad as e:
                add("Podcasts", [], str(e))
    # what you added, and pages that named you before: a search engine does not show the same pages every time
    now = {r["url"] for x in items.values() for r in x["results"]}
    keep = ("url", "title", "text", "on", "where", "quote", "names", "also", "date")
    add("Added by you", [{k: a[k] for k in keep if k in a} for a in d["added"]])
    add("Found earlier", [{k: r[k] for k in keep if k in r} for r in earlier
                          if r["url"] not in now and r["url"] not in {a["url"] for a in d["added"]}
                          and (r.get("on") == "yes" or d["marks"].get(r["url"]) == "me")])
    items = {k: x for k, x in items.items() if x["results"] or k not in ("Added by you", "Found earlier", "Podcasts") or x.get("error")}
    rows = [r for x in items.values() for r in x["results"]]
    urls = list(dict.fromkeys(r["url"] for r in rows if r.get("where") != "podcast" and d["marks"].get(r["url"]) != "not"))
    _check(rows, urls, d, t, who, earlier)
    return {"items": list(items.values()), "late": late, "left": left, "who": who, "moved": moved}


def _address(url):
    url = url.strip()
    if "//" not in url:
        url = "https://" + url
    try:
        p = urlsplit(url)
    except ValueError:
        p = None
    if not p or p.scheme not in ("http", "https") or not p.hostname or "." not in p.hostname or len(url) > 500 or re.search(r"\s", url):
        raise files.Bad("That is not a web address.")
    return p._replace(fragment="").geturl()


def add_page(url):
    """A page you know of: it is opened, looked at and kept with the others."""
    url, d, t = _address(url), load(), targets()
    s = d["settings"]["pages"]
    try:
        r = _look([url], names(t, s), t, s, tell=False)[url]
    except Off as e:
        raise files.Bad(str(e))
    row = {"url": url, "title": r.get("page_title") or url, "text": "", "new": False, **r}
    with files._lock:
        d = load()
        d["added"] = ([a for a in d["added"] if a["url"] != url] + [row])[-200:]
        d["marks"][url] = "me"
        d["removed"].pop(url, None)
        d["seen"].setdefault(url, time.time())
        m = d["results"].setdefault("mentions", {"time": time.time(), "items": []})
        if url not in {x["url"] for x in _rows(m)}:
            mine = next((x for x in m["items"] if x["query"] == "Added by you"), None)
            if not mine:
                mine = {"query": "Added by you", "results": []}
                m["items"].append(mine)
            mine["results"].append(row)
        if m["time"] <= d["cleared"]:  # Scan was cleared before you added this
            m["time"] = time.time()
        _save(d)
    return row


def page_settings(v):
    """The settings for finding pages, made tidy."""
    def tidy(x, most):
        return list(dict.fromkeys(y for y in (biz.line(z, 80).replace('"', "") for z in x) if len(y) >= 2))[:most]
    sites = []
    for x in v.get("sites", []):
        h = (urlsplit(x if "//" in x else "//" + x).hostname or "").removeprefix("www.") if x.strip() else ""
        if h and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", h):
            raise files.Bad(f"{biz.line(x, 60)} is not a website. Write it like postimees.ee.")
        sites.append(h)
    return {"region": v["region"], "names": tidy(v.get("names", []), 5), "words": tidy(v.get("words", []), 20),
            "sites": list(dict.fromkeys(filter(None, sites)))[:12], "podcasts": bool(v.get("podcasts")), "profile": bool(v.get("profile", True)), "paid_first": bool(v.get("paid_first", True))}


def restore(everything=False):
    """How scans are done, as after the installation. everything: also what you wrote yourself, which is names, words and keys. The page search
    is this person's own, the rest is everyone's."""
    with files._lock:
        d = load()
        was = d["settings"]["pages"]
        d["settings"]["pages"] = {**PAGES, **({} if everything else {k: was[k] for k in ("names", "words")})}
        _save(d)
        with person(""):
            d = load()
            d["settings"].update(auto=False, tools=dict(TOOLS), **({"hibp_key": "", "search_keys": {}} if everything else {}))
            _save(d)


def weekly():
    """Starts the check of everyone whose last one is a week old."""
    if _run["running"] or not load()["settings"].get("auto"):
        return
    old, want = [], [p for p in PARTS if p != "passwords" or vault.state()["open"]]
    for pid in ["", *(m["id"] for m in family())]:
        with person(pid):
            d = load()
            mine = set(want) & set(parts()) - _off_parts(targets(), d["settings"])  # what is left out stays old for ever: it must not start a check every hour
            if mine and time.time() - min((r.get("time", 0) for k, r in d["results"].items() if k in mine), default=0) > WEEK:
                old.append(pid)
    if old:
        start_all(old, want)


def forever():
    """With weekly checks on, run them when the last ones are a week old. Passwords only if the vault is open."""
    while True:
        time.sleep(3600)
        try:
            weekly()
        except Exception as e:
            log.problem("incognito weekly", e)


# ---------- data brokers: companies that collect and sell personal details

# (id, name, where, kind, website, removal page or "")
BROKERS = [
    ("inforegister", "Inforegister", "Estonia", "Company and people register", "https://www.inforegister.ee", "https://www.inforegister.ee/profiili_piiramine/"),
    ("teatmik", "Teatmik", "Estonia", "Company and people register", "https://www.teatmik.ee", ""),
    ("creditinfo", "Creditinfo Eesti (E-krediidiinfo)", "Estonia", "Credit and company data", "https://www.creditinfo.ee", ""),
    ("1182", "1182", "Estonia", "Phone directory", "https://www.1182.ee", ""),
    ("zoominfo", "ZoomInfo", "Worldwide", "Work contact data", "https://www.zoominfo.com", "https://www.zoominfo.com/trust-center/your-privacy"),
    ("lusha", "Lusha", "Worldwide", "Work contact data", "https://www.lusha.com", "https://www.lusha.com/privacy-center/request-removal/"),
    ("apollo", "Apollo.io", "Worldwide", "Work contact data", "https://www.apollo.io", "https://www.apollo.io/privacy-policy/remove"),
    ("rocketreach", "RocketReach", "Worldwide", "Work contact data", "https://rocketreach.co", ""),
    ("cognism", "Cognism", "Europe", "Work contact data", "https://www.cognism.com", ""),
    ("hunter", "Hunter", "Worldwide", "Work email finder", "https://hunter.io", "https://hunter.io/claim"),
    ("kaspr", "Kaspr", "Europe", "Work contact data", "https://www.kaspr.io", ""),
    ("acxiom", "Acxiom", "Worldwide", "Marketing data", "https://www.acxiom.com", "https://www.acxiom.com/privacy/international/"),
    ("experian", "Experian Marketing", "Worldwide", "Marketing and credit data", "https://www.experian.co.uk", "https://www.experian.co.uk/privacy/consumer-information-portal/opt-out-options/"),
    ("liveramp", "LiveRamp", "Worldwide", "Advertising data", "https://liveramp.com", "https://liveramp.com/privacy/my-privacy-choices/"),
    ("pimeyes", "PimEyes", "Worldwide", "Face search", "https://pimeyes.com", "https://pimeyes.com/en/opt-out"),
    ("clearview", "Clearview AI", "Worldwide", "Face search", "https://www.clearview.ai", "https://www.clearview.ai/privacy-and-requests"),
    ("facecheck", "FaceCheck.ID", "Worldwide", "Face search", "https://facecheck.id", "https://facecheck.id/Face-Search/RemoveMyPhotos"),
    ("pipl", "Pipl", "Worldwide", "People search", "https://pipl.com", ""),
    ("spokeo", "Spokeo", "USA", "People search", "https://www.spokeo.com", "https://www.spokeo.com/optout"),
    ("whitepages", "Whitepages", "USA", "People search", "https://www.whitepages.com", "https://www.whitepages.com/suppression-requests"),
    ("beenverified", "BeenVerified", "USA", "People search", "https://www.beenverified.com", "https://www.beenverified.com/app/optout/search"),
    ("radaris", "Radaris", "USA and more", "People search", "https://radaris.com", "https://radaris.com/control/privacy"),
    ("truepeoplesearch", "TruePeopleSearch", "USA", "People search", "https://www.truepeoplesearch.com", "https://www.truepeoplesearch.com/removal"),
    ("fastpeoplesearch", "FastPeopleSearch", "USA", "People search", "https://www.fastpeoplesearch.com", "https://www.fastpeoplesearch.com/removal"),
    ("peoplefinders", "PeopleFinders", "USA", "People search", "https://www.peoplefinders.com", "https://www.peoplefinders.com/opt-out"),
    ("intelius", "Intelius", "USA", "People search", "https://www.intelius.com", "https://suppression.peopleconnect.us/login"),
    ("thatsthem", "ThatsThem", "USA", "People search", "https://thatsthem.com", "https://thatsthem.com/optout"),
    ("nuwber", "Nuwber", "USA", "People search", "https://nuwber.com", "https://nuwber.com/removal/link"),
    ("mylife", "MyLife", "USA", "People search", "https://www.mylife.com", ""),
]
STATUS = {"": "Not checked", "none": "Nothing found", "found": "My data is there", "asked": "Waiting for an answer", "public": "Public by law", "removed": "Removed"}
# Private companies that show the state's business register again. They may keep your name and role in a company (Tallinn Circuit Court 3-21-1749), so
# they are asked to show less, and "public" means that only what the law makes public is left.
REGISTERS = ("inforegister", "teatmik", "creditinfo")


def search_link(bid, name):
    """A search on the broker's own site, opened in your browser. Only where the address is simple."""
    parts = name.split()
    if len(parts) < 2:
        return ""
    first, last = parts[0], parts[-1]
    return {"fastpeoplesearch": f"https://www.fastpeoplesearch.com/name/{quote(first.lower())}-{quote(last.lower())}",
            "truepeoplesearch": f"https://www.truepeoplesearch.com/results?name={quote(name)}",
            "radaris": f"https://radaris.com/p/{quote(first)}/{quote(last)}/",
            "spokeo": f"https://www.spokeo.com/{quote(first)}-{quote(last)}",
            "inforegister": f"https://www.inforegister.ee/otsing?q={quote(name)}",
            "teatmik": f"https://www.teatmik.ee/et/search?q={quote(name)}"}.get(bid, "")


# More companies, from a list that others keep and check: brokers.json says which, and tools/brokers.py makes it. Each is only shown to people
# in the countries it is known to cover, because a letter to a company that does not have you only tells it who you are.
MORE = {b["id"]: b for b in json.loads((Path(__file__).with_name("brokers.json")).read_text(encoding="utf-8"))["companies"]}
KNOWN = {b[0] for b in BROKERS} | set(MORE)


def brokers():
    d = load()
    here, d, name = d["settings"]["pages"]["region"][:2].replace("uk", "gb").upper(), d["brokers"], targets()["name"]
    rows = [*BROKERS, *((b["id"], b["name"], "Your country", b["kind"], b["site"], b["removal"]) for b in MORE.values() if here in b["countries"] or d.get(b["id"], {}).get("status"))]
    return [{"id": i, "name": n, "where": w, "kind": k, "site": s, "removal": r, "search": search_link(i, name),
             "register": i in REGISTERS, **{"status": "", "time": 0, "note": ""}, **d.get(i, {})} for i, n, w, k, s, r in rows]


def _one_creditinfo(d):
    """E-krediidiinfo was a company of its own in the list until 2026-12-26, but it is Creditinfo, with the same address for letters."""
    old = d["brokers"].pop("ekrediidiinfo", None)
    if not old:
        return
    first = ("asked", "found", "public", "removed", "none", "")  # what still needs something counts
    a, b = sorted((d["brokers"].get("creditinfo") or {"status": "", "note": "", "time": 0}, old), key=lambda x: first.index(x.get("status", "")))
    both = {**a, "note": ". ".join(dict.fromkeys(x["note"] for x in (a, b) if x.get("note")))[:300]}
    if sent := sorted([*a.get("letters", []), *b.get("letters", [])], key=lambda x: x["time"]):
        both["letters"] = sent[-30:]
    d["brokers"]["creditinfo"] = both
    d["drafts"] = {k: v for k, v in d["drafts"].items() if v.get("bid") != "ekrediidiinfo"}


def set_broker(bid, status, note):
    if bid not in KNOWN or status not in STATUS:
        raise files.Bad("Unknown company or status.")
    if status == "public" and bid not in REGISTERS:
        raise files.Bad("Only a company that shows the business register can be public by law.")
    with files._lock:
        d = load()
        b = d["brokers"].setdefault(bid, {"status": "", "note": "", "time": 0})
        b["note"] = biz.line(note, 300)
        if status != b["status"]:  # a changed note does not move the day the answer is counted from
            if status == "asked":
                b.update(letters=[*b.get("letters", []), {"kind": (b.get("draft") or {}).get("kind", "object" if bid in REGISTERS else "erase"), "time": time.time(), "to": ""}][-30:], more=False, was=b["status"])
            b.update(status=status, time=time.time())
            for k in ("advice", "draft", "nomail", "answer", "refused"):  # your word counts, see firms.py
                b.pop(k, None)
        _save(d)
