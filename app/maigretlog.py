"""Starts Maigret, notes how the websites answer while it runs, and leaves out sites that are dead. Started by check.py with Maigret's own Python.

Maigret counts what every site said, but only tells what it found. Here the numbers go to progress.json in the folder it runs in, every
few seconds, so that they are also known when it is ended halfway.

Thousands of the sites on its list are gone or never answer, and waiting for them takes most of the time. One that gave no answer at all in
three searches in a row is left out for two weeks and then tried again. A site that answered, also with a refusal, is never left out. The
list is kept next to Maigret's own (~/.maigret/incognito-silent.json): only names of sites, never whom you looked for.

When the internet goes away in the middle, it stops at once, so that thousands of lookups do not keep it away, and hands over what it
found. done.json then says which sites gave an answer; the next run gets them as leave.json and goes on with the others.

Maigret prepares the same security settings, with all certificates a browser trusts, again for every site, and then does not use the
certificates. Here that is done once for all sites: half the work, and a search in which every site fails does not fill the memory.

Some sites say yes to every name, for example because they show a robot check instead of the page. So the sites that found an account are
asked once more, for a name that nobody has. What says yes to that too is left out, and noted in anybody.json. If the internet went away,
that cannot be asked, so the next run looks at the sites that found an account again.
Usage: maigretlog.py (the options of maigret)
"""
import asyncio
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time
from collections import Counter
from itertools import islice

EVERY = 5  # seconds
ROW = 3  # so many searches in a row without any answer
REST = 14 * 86400  # so long a silent site is left out
TROUBLE = 0.3  # when more than this share is silent, it is the internet here and not the sites
LAST, LOST = 100, 0.8  # so many of the last sites without any answer: is the internet still there?
SILENT = os.path.join(os.path.expanduser("~"), ".maigret", "incognito-silent.json")


def count(got):
    """{done, found, absent, unsure, why: {what went wrong: how often}, http: {status: how often}} of the sites checked until now."""
    said, why, http = Counter(), Counter(), Counter()
    for x in list(got.values()):
        s = x.get("status") if isinstance(x, dict) else None
        name = getattr(getattr(s, "status", None), "name", "")
        said[name] += 1
        if name not in ("CLAIMED", "AVAILABLE"):
            why[str(getattr(getattr(s, "error", None), "type", "") or name.lower() or "unknown")[:60]] += 1
            code = x.get("http_status") if isinstance(x, dict) else None
            if isinstance(code, int) and code >= 400:
                http[str(code)] += 1
    return {"done": len(got), "found": said["CLAIMED"], "absent": said["AVAILABLE"], "unsure": sum(why.values()), "why": dict(why.most_common(8)), "http": dict(http.most_common(6))}


def silent():
    """{site: [searches in a row without an answer, when the last one was]}"""
    try:
        with open(SILENT, encoding="utf-8") as f:
            return {k: [int(n), float(t)] for k, (n, t) in json.load(f).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def leave_out(sites):
    """Takes the silent ones out of what is searched, and tells how many."""
    now = time.time()
    away = [k for k, (n, t) in silent().items() if k in sites and n >= ROW and 0 <= now - t < REST]
    if len(away) >= len(sites):
        return 0
    for k in away:
        del sites[k]
    return len(away)


def remember(got):
    """After a whole search: who gave no answer, not even a refusal."""
    quiet, spoke = [], []
    for k, x in got.items():
        if _quiet(x):
            quiet.append(k)
        elif getattr(getattr(x.get("status"), "status", None), "name", "") != "ILLEGAL":  # a username that a site does not allow says nothing about the site
            spoke.append(k)
    if len(quiet) > TROUBLE * (len(quiet) + len(spoke)):
        return
    known, now = silent(), time.time()
    for k in spoke:
        known.pop(k, None)
    for k in quiet:
        known[k] = [known.get(k, [0])[0] + 1, now]
    os.makedirs(os.path.dirname(SILENT), exist_ok=True)
    with open(SILENT + ".new", "w", encoding="utf-8") as f:
        json.dump(known, f)
    os.replace(SILENT + ".new", SILENT)


# ---------- is the internet there?

def _any(jobs, seconds):
    """Does one of them say yes in time?"""
    said, end = queue.Queue(), time.monotonic() + seconds

    def run(job):
        try:
            said.put(job())
        except Exception:
            said.put(False)
    for j in jobs:
        threading.Thread(target=run, args=(j,), daemon=True).start()
    try:
        return any(said.get(timeout=max(0.01, end - time.monotonic())) for _ in jobs)
    except queue.Empty:
        return False


def _answered(zone):
    """Looks up a name that nobody asked for before, so the answer cannot be an old one. "There is no such name" is an answer too."""
    try:
        socket.getaddrinfo(f"{secrets.token_hex(8)}.{zone}.", 443, socket.AF_INET, socket.SOCK_STREAM)
        return True
    except socket.gaierror as e:
        return e.errno in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME))


def _reached(host):
    socket.create_connection((host, 443), 6).close()
    return True


def online(seconds=8):
    """Can addresses be looked up, and websites be reached? Nothing about you or your search is in it."""
    return _any([lambda: _answered("example.com"), lambda: _answered("wikipedia.org")], seconds) and _any([lambda: _reached("www.wikipedia.org"), lambda: _reached("github.com")], seconds)


def _quiet(x):
    return getattr(getattr(x.get("status"), "status", None), "name", "") == "UNKNOWN" and not x.get("http_status")


def made_up():
    """A username that nobody has: letters only, as every site allows those."""
    return "q" + "".join(secrets.choice("bcdfghjklmnpqrstvwxz") for _ in range(11))


def _claimed(x):
    return getattr(getattr(x.get("status"), "status", None), "name", "") == "CLAIMED"


async def not_anybody(found, search, a, k):
    """(what was found without the sites that find anybody, {site: address} of those)"""
    ask = {n: s for n, s in (k.get("site_dict") or {}).items() if n in found and _claimed(found[n])}
    if not ask or "username" not in k:
        return found, {}
    got = {}
    await search(*a, **{**k, "username": made_up(), "site_dict": ask, "output_container": got})
    out = [n for n in ask if n in got and _claimed(got[n])]
    return {n: x for n, x in found.items() if n not in out}, {n: str(found[n].get("url_user") or "") for n in out}


def lost(got):
    """Did nearly all of the last sites give no answer? Normally that is one in ten."""
    last = list(islice(reversed(list(got.values())), LAST))
    return len(last) == LAST and sum(map(_quiet, last)) >= LOST * LAST


# ---------- one preparation for all sites

class Once:
    """Python's ssl as Maigret's checking.py sees it: the settings that it makes for every site are the same ones each time."""

    def __init__(self, real):
        self._real, self._one, self.given = real, None, 0

    def __getattr__(self, k):
        return getattr(self._real, k)

    def create_default_context(self, *a, **k):
        if a or k:
            return self._real.create_default_context(*a, **k)
        self._one = self._one or self._real.create_default_context()
        self.given += 1
        return self._one


def _memory():
    """The most this program has used until now, in MB; 0 where it is not known."""
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // (1 << 20 if sys.platform == "darwin" else 1024)  # macOS counts bytes
    except ImportError:  # Windows
        return 0


def _read(path):
    """Names of sites, from a file that may not be there."""
    try:
        with open(path, encoding="utf-8") as f:
            return {k for k in json.load(f) if isinstance(k, str)}
    except (OSError, ValueError, TypeError):
        return set()


def follow(search, path, every=EVERY, look=1, once=None):
    """look: seconds between two looks if the internet is still there. once: see Once."""
    folder = os.path.dirname(path)

    async def run(*a, **k):
        got, sites, began = k.get("output_container"), k.get("site_dict") or {}, time.time()
        if got is None:
            return await search(*a, **k)
        before = [x for x in _read(os.path.join(folder, "leave.json")) if x in sites][:len(sites) - 1]  # done by an earlier run for this username
        for x in before:
            del sites[x]
        away, gone = 0, False
        try:
            away = leave_out(sites)
        except Exception:  # then all of them are searched
            pass

        def note():
            try:
                more = {**({"before": len(before)} if before else {}), **({"gone": True} if gone else {}), **({"each": True} if once and not once.given and len(got) >= LAST else {})}
                with open(path + ".new", "w", encoding="utf-8") as f:
                    json.dump({"all": len(sites), "skipped": away, **count(got), "seconds": round(time.time() - began), "mb": _memory(), **more}, f)
                os.replace(path + ".new", path)
            except Exception:  # counting must never stop the search
                pass

        async def keep():
            while True:
                note()
                await asyncio.sleep(every)

        async def guard():
            nonlocal gone
            while True:
                await asyncio.sleep(look)
                if lost(got) and not await asyncio.to_thread(online):
                    gone = True
                    job.cancel()  # with all its requests
                    return
        t = asyncio.ensure_future(keep())
        job, g = asyncio.ensure_future(search(*a, **k)), asyncio.ensure_future(guard())
        try:
            try:
                found = await job
            except asyncio.CancelledError:
                if not gone:
                    job.cancel()
                    raise
                found = got  # Maigret writes its report with what there is
            try:
                found, out = (found, {}) if gone else await not_anybody(found, search, a, k)
                with open(os.path.join(folder, "anybody.json"), "w", encoding="utf-8") as f:
                    json.dump(out, f)
            except Exception:  # then everything that was found counts
                pass
            try:
                with open(os.path.join(folder, "done.json"), "w", encoding="utf-8") as f:
                    json.dump([x for x, r in list(got.items()) if not gone or not (_quiet(r) or _claimed(r))], f)
                if not gone:
                    remember(got)
            except Exception:
                pass
            return found
        finally:
            t.cancel()
            g.cancel()
            note()
    return run


if __name__ == "__main__":
    import importlib
    import ssl
    m, once = importlib.import_module("maigret.maigret"), None
    checking = importlib.import_module("maigret.checking")
    if getattr(checking, "ssl", None) is ssl:
        once = checking.ssl = Once(ssl)
    if callable(getattr(m, "maigret", None)):  # another version: it runs as it is
        m.maigret = follow(m.maigret, os.path.abspath("progress.json"), once=once)
    m.run()
