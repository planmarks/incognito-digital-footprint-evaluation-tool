"""The two logs in Settings, for finding out what went wrong: "system" (scans, programs, problems) and "requests" (the internet).

add() only puts a line in memory, so it is safe to call from anywhere, also while something is locked. A thread writes the lines to a
file in your private folder a moment later, and fetches what the online helper noted. Before a line is written, your details are
replaced by words such as [email 1]: so the files hold none, and you can send an export to somebody who helps you.
"""
import json
import platform
import re
import sys
import threading
import time
import traceback
import unicodedata
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx

from app.version import VERSION

from . import files

LOGS = {"system": "System", "requests": "Requests"}
DAYS, BIG = 14, 2_000_000  # how long lines are kept, and how big a file may get
STARTED = time.time()
HOST_ONLY = ("page", "page-text", "archive", "unsubscribe", "pwned-range")  # checks whose addresses say who you are, or a part of a password's fingerprint: only the website is noted
DETAIL = "[detail]"  # a word about you: where you worked, your companies, number plates, extra search words
FINE = (200, 301, 302, 303, 307, 308, 404, 410)  # "there is no such page" is an answer, not a problem
_new, _some = deque(maxlen=5000), threading.Event()
_ask = {"on": False}  # did the helper have something to do since it was last asked?
_lock = threading.RLock()  # for the files; never held while anything outside this module is locked


def _file(what):
    return files.ROOT / "me" / f".incognito-log-{what}.jsonl"


def _place():
    return files.ROOT / "me" / ".incognito-log-place.json"  # up to where the helper's notes were collected


# ---------- writing

def add(kind, text, bad=False):
    """kind: start, scan, step, program, network, assistant or problem."""
    _new.append({"t": time.time(), "kind": kind, "text": str(text)[:2000], **({"bad": True} if bad else {})})
    _some.set()


def problem(where, e):
    """An error that was caught, with the places in the code it went through."""
    print(f"{where}:", type(e).__name__)
    at = " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(traceback.extract_tb(e.__traceback__)[-4:]))
    add("problem", f"{where}: {type(e).__name__}: {e}" + (f" ({at})" if at else ""), True)


def asked():
    """The helper was given something to do, so there is something to collect."""
    _ask["on"] = True
    _some.set()


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def masks():
    """[(what to look for, what to write instead)] for you and your family."""
    from . import business as biz
    from . import company
    from . import incognito as inc
    got = {k: [] for k in ("email", "phone", "username", "name", "address", "website", "detail")}
    try:
        people = ["", *(m["id"] for m in inc.family())]
    except files.Bad:
        people = [""]
    for pid in people:
        try:
            with inc.person(pid):
                t, words = inc.targets(), inc.load()["settings"]["pages"]["words"]
        except files.Bad:
            continue
        got["detail"] += [v for v in (*t["about"], *words, *t["plates"], *t["private"]) if len(v) >= 3 and v not in got["detail"]]
        for k, vals in (("email", t["emails"]), ("phone", t["phones"]), ("username", t["usernames"]), ("name", [t["name"], *t.get("names", [])]), ("address", [t["address"]]), ("website", t.get("domains", []))):
            got[k] += [v for v in vals if v and v not in got[k]]
    try:
        got["website"] += [h for h in company.domains() if h not in got["website"]]
        for x in biz.companies()["companies"]:
            got["detail"] += [v for v in (x["name"], x.get("registration"), x.get("vat"), x.get("address")) if v and len(v) >= 3]
            got["phone"] += [v for v in (x.get("phone"),) if v]
    except files.Bad:
        pass
    out, edge = [], (r"(?<![^\W_])", r"(?![^\W_])")  # not in the middle of a word

    def put(pattern, word):
        if pattern:
            out.append((re.compile(edge[0] + pattern + edge[1], re.I), word))
    for i, v in enumerate(got["email"], 1):
        put(re.escape(v), f"[email {i}]")
    for i, v in enumerate(got["phone"], 1):
        n, gap = re.sub(r"\D", "", v), r"[\s().-]*"
        if len(n) >= 5:
            code = len(n) - 7 if 8 <= len(n) <= 10 else 3 if len(n) > 10 else 0  # also without the country code
            put(r"\+?" + "".join(f"(?:{d}{gap})?" for d in n[:code]) + gap.join(n[code:]), f"[phone {i}]")
    for i, v in enumerate(got["address"], 1):
        put(r"[\W_]+".join(map(re.escape, re.findall(r"\w+", fold(v)))), "[address]")
    # websites and usernames come before names, as they often have a name in them: otherwise the rest of them would stay
    for i, v in enumerate(got["website"], 1):
        put(re.escape(v), f"[website {i}]")
    for i, v in sorted(enumerate(got["username"], 1), key=lambda x: -len(x[1])):
        put(re.escape(v), f"[username {i}]")
    names = [re.findall(r"\w+", fold(v)) for v in got["name"]]
    for x in names:
        put(r"[\W_]*".join(map(re.escape, x)), "[name]")
    for v in sorted(got["detail"], key=len, reverse=True):
        put(r"[\W_]+".join(map(re.escape, re.findall(r"\w+", fold(v)))), DETAIL)
    for x in names:  # a first or a last name on its own
        for w in x:
            if len(w) >= 3:
                put(re.escape(w), "[name]")
    out.append((re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email]"))  # and any other
    out.append((re.compile(r"\b(?!127\.0\.0\.1\b)\d{1,3}(\.\d{1,3}){3}\b"), "[ip]"))
    out.append((re.compile(r"\b[0-9a-f]{2}([:-][0-9a-f]{2}){5}\b", re.I), "[mac]"))
    out.append((re.compile(r"\b[0-9a-f]{32,64}\b", re.I), "[code]"))  # the fingerprint of an email
    return out


def _step(text, rules):
    """What was searched for is in quotes. What is left there after the masks is from your details too, only written in another way."""
    return re.sub(r'"([^"]*)"', lambda m: m[0] if re.fullmatch(r"(\[[a-z0-9 ]+\]\W*)+", m[1]) else f'"{DETAIL}"', mask(text, rules))


def _hosts(rules):
    """For web addresses: a word such as the name of your school may be in the name of a website that was asked for something else."""
    return [x for x in rules if x[1] != DETAIL]


def mask(text, rules):
    flat = fold(text)  # names are also written without their accents
    if any(r.search(flat) for r, _ in rules):
        text = flat
        for r, word in rules:
            text = r.sub(word, text)
    return text


def address(url, check, rules):
    """A web address without what it says about you. What comes after the ? is never noted, only that there was something."""
    try:
        u = urlsplit(url)
    except ValueError:
        return "?"
    path, host = unquote(u.path), u.netloc.rsplit("@", 1)[-1]
    if check in HOST_ONLY:
        path = "/…" if len(path) > 1 else path
    return mask(f"{u.scheme}://{host}{path}", _hosts(rules)) + ("?…" if u.query else "")


def _sort(x, rules):
    """One note of the helper -> (which log, the line)."""
    check = str(x.get("check") or "")
    if x["what"] == "program":
        ok = x.get("stopped") or (not x["late"] and not x["code"])
        how = "was stopped with the scan" if x.get("stopped") else "took too long and was stopped" if x["late"] else "finished" if x["code"] == 0 else f"ended with code {x['code']}"
        text = f"{x['name']} {how} after {x['ms'] / 1000:.1f} s" + (f": {x['note']}" if x.get("note") else "") + (f": {x['out']}" if x["out"] else "")
        return "system", {"t": x["t"] + x["ms"] / 1000, "kind": "program", "text": mask(text, rules), **({} if ok else {"bad": True})}  # when it ended
    bad = x["status"] not in FINE or (x["status"] == 200 and x["error"])
    return "requests", {"t": x["t"], "check": check, "method": x["method"], "url": address(x["url"], check, rules), "status": x["status"], "type": x["type"], "size": x["size"], "ms": x["ms"],
                        **({"error": mask(x["error"], rules)} if x["error"] and bad else {}), **({"to": address(x["to"], check, rules)} if x.get("to") else {}),
                        **({"wait": str(x["wait"])[:40]} if x.get("wait") else {}), **({"bad": True} if bad else {})}


def _collect():
    """What the helper noted since the last time. It may be busy or not running: then the next time."""
    from . import business as biz
    from . import incognito as inc
    _ask["on"] = False
    out = []
    try:
        at = biz._load(_place(), {})
    except files.Bad:
        at = {}
    for _ in range(10):
        try:
            r = httpx.post(inc.CHECK + "/log", json={"boot": at.get("boot", ""), "after": at.get("last", 0)}, headers={"x-check-key": inc._key()}, timeout=5, trust_env=False)
            got = r.json() if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            got = None
        if not got:
            return out, at, None
        if at.get("boot") not in (None, "", got["boot"]):
            during = bool(inc._run["running"]) and got["started"] > inc._run["started"]  # after an update it is only noticed at the next scan
            add("problem" if during else "start", f"The online helper started again at {datetime.fromtimestamp(got['started']):%H:%M:%S}" + (", in the middle of a scan" if during else ""), during)
            biz._write(_place(), json.dumps({"boot": got["boot"], "last": 0}))  # noted once, also when it has no lines yet
        out += got["rows"]
        at = {"boot": got["boot"], "last": got["last"]}
        if not got["more"]:
            break
    return out, at, got["started"]


def flush(collect=False):
    """Writes what waits. Returns since when the helper runs, or None if it did not answer or was not asked."""
    with _lock:
        rows, at, up = _collect() if collect or _ask["on"] else ([], None, None)
        mine = []
        while _new:
            mine.append(_new.popleft())
        if not rows and not mine:
            return up
        rules, lines = masks(), {k: [] for k in LOGS}
        for x in mine:
            lines["system"].append({**x, "text": (_step if x["kind"] == "step" else mask)(x["text"], rules)})
        for x in rows:
            what, line = _sort(x, rules)
            lines[what].append(line)
        (files.ROOT / "me").mkdir(parents=True, exist_ok=True)
        for what, new in lines.items():
            if new:
                _append(_file(what), sorted(new, key=lambda x: x["t"]))
        if rows:
            from . import business as biz
            biz._write(_place(), json.dumps(at))
        return up


def _append(p, rows):
    text = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    if p.is_symlink():
        raise files.Bad("Links to other places are not used.")
    if not p.exists():
        with files.open_new(p) as f:
            f.write(text.encode())
        return
    with open(p, "ab") as f:
        f.write(text.encode())
    if p.stat().st_size > BIG:
        _tidy(p, half=True)


def _tidy(p, half=False):
    """Drops lines that are too old, and the older half when the file is too big."""
    from . import business as biz
    rows = _read(p)
    keep = [x for x in rows if x["t"] > time.time() - DAYS * 86400]
    if half:
        keep = keep[len(keep) // 2:]
    if len(keep) < len(rows):
        biz._write(p, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in keep))


def _read(p):
    out = []
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                x = json.loads(line)
                if isinstance(x, dict) and isinstance(x.get("t"), (int, float)):
                    out.append(x)
            except ValueError:
                pass  # half a line, after a power cut
    except FileNotFoundError:
        pass
    return sorted(out, key=lambda x: x["t"])


def forever():
    try:
        with _lock:
            for what in LOGS:
                _tidy(_file(what))
    except Exception as e:
        print("log:", type(e).__name__)
    while True:
        _some.wait()
        time.sleep(1.5)  # so that many lines go together
        _some.clear()
        try:
            flush()
        except Exception as e:  # a log must never stop anything
            print("log:", type(e).__name__)


# ---------- reading

def _say(what, x):
    """One line of a log as text."""
    if what == "system":
        return f"{x.get('kind', '')}: {x.get('text', '')}"
    size = x.get("size") or 0
    return " ".join(filter(None, [x.get("method", ""), x.get("url", ""), "->", str(x.get("status") or "no answer"), x.get("type", ""), f"{size} bytes" if size else "", f"{x.get('ms', 0)} ms", f"[{x.get('check', '')}]",
                                  f"-> {x['to']}" if x.get("to") else "", f"wait {x['wait']}" if x.get("wait") else "", x.get("error", "")]))


def rows(what, problems=False, find="", most=200):
    """{rows (newest first), found, total, problems}"""
    with _lock:
        got = _read(_file(what))
    total, bad = len(got), sum(1 for x in got if x.get("bad"))
    if problems:
        got = [x for x in got if x.get("bad")]
    if find.strip():
        f = find.strip().lower()
        got = [x for x in got if f in _say(what, x).lower()]
    return {"rows": got[::-1][:most], "found": len(got), "total": total, "problems": bad}


def clear(what):
    with _lock:
        flush(collect=True)  # otherwise what was not collected yet would come back
        _file(what).unlink(missing_ok=True)


def services(up):
    """The three programs of Incognito: [{name, on, since}]"""
    from . import household
    try:
        httpx.get(household.LAN, timeout=2, trust_env=False)
        lan = True  # any answer will do, it says no to everyone without the key
    except httpx.HTTPError:
        lan = False
    return [{"name": "The page", "on": True, "since": STARTED}, {"name": "Online helper", "on": up is not None, "since": up or 0}, {"name": "Home network check", "on": lan, "since": 0}]


def programs():
    """{name: is it installed}, or {} when the helper does not say."""
    from . import incognito as inc
    try:
        got = httpx.post(inc.CHECK + "/tools", json={}, headers={"x-check-key": inc._key()}, timeout=5, trust_env=False).json()
        return {n: bool(got[k]) for k, n in (("sherlock", "Sherlock"), ("maigret", "Maigret"), ("userscanner", "user-scanner"), ("holehe", "Holehe"), ("ghunt", "GHunt"), ("harvester", "theHarvester"), ("spiderfoot", "SpiderFoot"))}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {}


def export(what):
    """{name, text}: everything in one log, with what one needs to know about this computer."""
    from . import incognito as inc
    up = flush(collect=True)
    with _lock:
        got, rules = _read(_file(what)), masks()
    if what == "requests":
        rules = _hosts(rules)
    s, day = inc.load()["settings"], lambda t: datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    yes = lambda d: ", ".join(f"{k} {'yes' if v else 'no'}" for k, v in d.items()) or "not known"  # noqa: E731
    head = [f"Incognito log: {LOGS[what]}", f"Version: {VERSION}", f"Made: {day(time.time())} {datetime.now().astimezone().strftime('%z')}", f"System: {platform.platform()}, Python {sys.version.split()[0]}",
            "Running: " + yes({x["name"]: x["on"] for x in services(up)}), "Installed: " + yes(programs()), "Switched on: " + yes(s["tools"]),
            "Own keys: " + yes({"Have I Been Pwned": bool(s.get("hibp_key")), **{inc.ENGINES[k]: bool(s["search_keys"].get(k)) for k in inc.PAID}}),
            f"Lines: {len(got)}, of the last {DAYS} days. Names, emails, phone numbers and usernames from Settings were replaced.", ""]
    lines = [day(x["t"]) + (" ! " if x.get("bad") else "   ") + " | ".join(mask(_say(what, x), rules).splitlines()) for x in got]  # once more, with the details of today
    return {"name": f"incognito-{what}-{datetime.now():%Y-%m-%d-%H%M}.txt", "text": "\n".join(head + lines) + "\n"}
