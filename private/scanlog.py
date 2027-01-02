"""What the System log says about a long scan: what it set out to do, how far it is, what it had to work with, and why it ended.

Only notes. Nothing here changes what a scan does, and nothing that goes wrong here may stop one.
While a scan runs, a small file says so. If it is still there when Incognito starts, the scan before was cut off, and the log says how.
"""
import json
import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import httpx

from app import mac, watch

from . import business as biz
from . import files, log

BEAT = 60  # seconds between two looks at a running scan
TELL = 5  # every so many looks there is a line about it
_at = {"text": "", "since": 0.0, "told": False}
_pulse = {}  # what the online helper last said about itself
_over = threading.Event()


def _file():
    return files.ROOT / "me" / ".incognito-scanning.json"


def _safe(fn):
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            print("scanlog:", type(e).__name__)
    return run


def _boot():
    """Another one each time the computer starts; "" where it is not known."""
    if sys.platform == "darwin":
        return mac.boot()
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def long(seconds):
    s = round(seconds)
    return f"{s} s" if s < 90 else f"{round(s / 60)} min" if s < 5400 else f"{s // 3600} h {s % 3600 // 60} min"


def memory(m):
    if not m:
        return "not known"
    mb = lambda x: f"{x / 1048576:,.0f}"  # noqa: E731
    return f"{mb(m['now'])}" + (f" of {mb(m['most'])}" if m.get("most") else "") + " MB" + (f", at most {mb(m['peak'])}" if m.get("peak") else "") + (f", {m['killed']} programs ended because it ran out" if m.get("killed") else "")


# ---------- before: what the scan sets out to do

@_safe
def plan(parts, depth):
    """How many usernames are checked and with what. The usual reason for "too few" is here."""
    from . import incognito as inc
    if depth == "quick":
        return
    t, s = inc.targets(), inc.load()["settings"]
    names, use = t["usernames"], inc._searched(t, s)["usernames"]
    if "usernames" not in parts:
        if names and depth == "deep":
            why = "Usernames is switched off under Look for" if "usernames" not in s["scope"] else f"all {len(names)} are unticked" if not use else "this check was not chosen"
            log.add("scan", f"Usernames are not part of this scan: {why}")
        return
    left = [u for u in (inc.load()["results"].get("usernames") or {}).get("left", []) if u in use]
    tools = inc._tools()
    odd = 0 if inc._person.get() else sum(1 for u in biz.me()["usernames"] if not re.fullmatch(r"[A-Za-z0-9._-]{2,60}", u.strip().lstrip("@")))
    log.add("scan", f"Usernames: {len(use)} of {len(names)} will be checked" + (f", {len(names) - len(use)} unticked" if len(use) < len(names) else "")
            + (f", {odd} more cannot be searched because of a space or another character that websites do not take" if odd else "")
            + (f". The last scan left {len(left)}, these come first" if left else "")
            + f". Sherlock: {'yes' if tools['sherlock'] else 'no'}. Maigret: {('over 10,000 sites' if tools['maigret_all'] else '500 sites') if tools['maigret'] else 'no'}")


# ---------- during

def at(text):
    """Where the scan is now."""
    _at.update(text=text, since=time.time())
    _mark()


@_safe
def _mark():
    from . import incognito as inc
    if inc._run["running"]:
        (files.ROOT / "me").mkdir(parents=True, exist_ok=True)
        biz._write(_file(), json.dumps({"scan": inc._scan_name(inc._run["depth"]), "started": inc._run["started"], "at": _at["text"], "seen": time.time(), "boot": _boot(), "told": _at["told"], "helper": _pulse.get("memory") or {}, "page": watch.memory()}))


def ask():
    """How the online helper is: {memory, running: [{name, seconds, note}]}, or None if it does not answer."""
    from . import incognito as inc
    try:
        r = httpx.post(inc.CHECK + "/pulse", json={}, headers={"x-check-key": inc._key()}, timeout=10, trust_env=False)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def awake(p):
    """Why the computer may fall asleep in the middle of this scan, or "". p: what holds it awake."""
    if p is None or p.poll() is not None:
        return "it was not asked"
    from .awake import HELD
    return "" if os.name == "nt" or sys.platform == "darwin" or HELD.exists() else "the service incognito-awake does not hold it, run the installer again"


@_safe
def look(n, gap):
    """One look at a running scan. n: how many there were; gap: seconds since the one before."""
    from . import incognito as inc
    if gap > BEAT + 90:
        log.add("problem", f"The scan stood still for {long(gap - BEAT)}, while at {_at['text'] or 'its start'}: the computer slept or was frozen", True)
    if n == 1 and (why := awake(inc._awake["proc"])):
        log.add("problem", f"The computer could not be asked to stay awake during the scan ({why}). If it goes to sleep, the scan stands still", True)
    got, was = ask(), _pulse.get("up", True)
    if got is None and was:
        log.add("problem", f"The online helper does not answer, while at {_at['text'] or 'its start'}. Its memory before that: {memory(_pulse.get('memory'))}", True)
    elif got and not was:
        log.add("scan", "The online helper answers again")
    _pulse.update(got or {}, up=got is not None)
    if n % TELL == 0:
        now = "; ".join(f"{x['name']} for {long(x['seconds'])}" + (f", {x['note']}" if x.get("note") else "") for x in (got or {}).get("running", []))
        log.add("scan", f"Still at {_at['text'] or 'the start'}, for {long(time.time() - _at['since'])}" + (f". At work: {now}" if now else "")
                + f". Memory: online helper {memory((got or {}).get('memory'))}; the page {memory(watch.memory())}")
    _mark()


def _follow(over):
    n, last = 0, time.time()
    while not over.wait(BEAT):
        n, gap, last = n + 1, time.time() - last, time.time()
        look(n, gap)


def begin():
    global _over
    _over.set()
    _over = threading.Event()
    _at.update(text="", since=time.time(), told=False)
    _pulse.clear()
    _mark()
    threading.Thread(target=_follow, args=(_over,), daemon=True).start()


@_safe
def end():
    _over.set()
    _file().unlink(missing_ok=True)


def username(i, n, u, row, seconds, before, again=False, main=False):
    """One username is done, was cut short, or a program did not work for it."""
    if row is None:
        return
    now = [s for s in row["sites"] if s.get("found") is True and not s.get("old")]
    old = {s["url"] for s in before.get("sites", []) if s.get("found") is True}
    log.add("scan", f"Username {i} of {n} ({u}{', second try' if again else ', the most popular sites' if main else ''}) {'was cut short' if row.get('cut') else 'is not complete' if row.get('failed') else 'is done'} after {long(seconds)}: {len(now)} accounts found, {sum(1 for s in now if s['url'] not in old)} of them new"
            + (f", {sum(1 for s in row['sites'] if s.get('old'))} kept from earlier" if any(s.get("old") for s in row["sites"]) else "")
            + (f", {len(row['nobody'])} left out: no account, or a site that says yes to every name" if row.get("nobody") else "") + (f". Did not work: {'; '.join(row['errors'])}" if row["errors"] else ""), bool(row["errors"]))


# ---------- after

@_safe
def told_to_stop():
    """Incognito itself is asked to end: by an update, a restart or a shutdown of the computer."""
    from . import incognito as inc
    if inc._run["running"]:
        _at["told"] = True
        _mark()
        log.add("problem", f"Incognito was told to stop while a scan was running, at {_at['text'] or 'its start'}. An update, a restart or turning the computer off does that", True)


@_safe
def cut_off():
    """At the start: did the last scan end with Incognito?"""
    x = biz._load(_file(), {})
    if not x:
        return
    _file().unlink(missing_ok=True)
    day, other = lambda t: datetime.fromtimestamp(t).strftime("%d/%m %H:%M:%S"), bool(x.get("boot")) and x["boot"] != _boot()  # noqa: E731
    why = {(True, False): "Incognito was told to stop, as an update or a restart of it does", (True, True): "the computer was restarted or turned off",
           (False, True): "the computer went off without warning, for example a power cut or a freeze",
           (False, False): "Incognito ended without warning: it crashed, ran out of memory" + ("" if x.get("boot") else ", or the computer went off")}[bool(x.get("told")), other]
    log.add("problem", f"The last scan was cut off ({x.get('scan')}, started {day(x['started'])}) at {x.get('at') or 'its start'}: {why}. Last sign of life {day(x['seen'])}. "
            f"Memory then: online helper {memory(x.get('helper'))}; the page {memory(x.get('page'))}", True)
