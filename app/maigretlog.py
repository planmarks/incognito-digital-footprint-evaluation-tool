"""Starts Maigret, notes how the websites answer while it runs, and leaves out sites that are dead. Started by check.py with Maigret's own Python.

Maigret counts what every site said, but only tells what it found. Here the numbers go to progress.json in the folder it runs in, every
few seconds, so that they are also known when it is ended halfway.

Thousands of the sites on its list are gone or never answer, and waiting for them takes most of the time. One that gave no answer at all in
three searches in a row is left out for two weeks and then tried again. A site that answered, also with a refusal, is never left out. The
list is kept next to Maigret's own (~/.maigret/incognito-silent.json): only names of sites, never whom you looked for.
Usage: maigretlog.py (the options of maigret)
"""
import asyncio
import json
import os
import time
from collections import Counter

EVERY = 5  # seconds
ROW = 3  # so many searches in a row without any answer
REST = 14 * 86400  # so long a silent site is left out
TROUBLE = 0.3  # when more than this share is silent, it is the internet here and not the sites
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
        name = getattr(getattr(x.get("status"), "status", None), "name", "")
        if name == "UNKNOWN" and not x.get("http_status"):
            quiet.append(k)
        elif name != "ILLEGAL":  # a username that a site does not allow says nothing about the site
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


def _memory():
    """The most this program has used until now, in MB; 0 where it is not known."""
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:  # Windows
        return 0


def follow(search, path, every=EVERY):
    async def run(*a, **k):
        got, sites, began = k.get("output_container"), k.get("site_dict") or {}, time.time()
        if got is None:
            return await search(*a, **k)
        away = 0
        try:
            away = leave_out(sites)
        except Exception:  # then all of them are searched
            pass

        def note():
            try:
                with open(path + ".new", "w", encoding="utf-8") as f:
                    json.dump({"all": len(sites), "skipped": away, **count(got), "seconds": round(time.time() - began), "mb": _memory()}, f)
                os.replace(path + ".new", path)
            except Exception:  # counting must never stop the search
                pass

        async def keep():
            while True:
                note()
                await asyncio.sleep(every)
        t = asyncio.ensure_future(keep())
        try:
            found = await search(*a, **k)
            try:
                remember(got)
            except Exception:
                pass
            return found
        finally:
            t.cancel()
            note()
    return run


if __name__ == "__main__":
    import importlib
    m = importlib.import_module("maigret.maigret")
    if callable(getattr(m, "maigret", None)):  # another version: it runs as it is
        m.maigret = follow(m.maigret, os.path.abspath("progress.json"))
    m.run()
