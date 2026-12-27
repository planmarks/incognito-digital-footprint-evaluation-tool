"""Starts Maigret, and notes how the websites answer while it runs. Started by check.py with Maigret's own Python.

Maigret counts what every site said, but only tells what it found. Here the numbers go to progress.json in the folder it runs in, every
few seconds, so that they are also known when it is ended halfway. The search itself is Maigret's own, unchanged.
Usage: maigretlog.py (the options of maigret)
"""
import asyncio
import json
import os
import time
from collections import Counter

EVERY = 5  # seconds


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

        def note():
            try:
                with open(path + ".new", "w", encoding="utf-8") as f:
                    json.dump({"all": len(sites), **count(got), "seconds": round(time.time() - began), "mb": _memory()}, f)
                os.replace(path + ".new", path)
            except Exception:  # counting must never stop the search
                pass

        async def keep():
            while True:
                note()
                await asyncio.sleep(every)
        t = asyncio.ensure_future(keep())
        try:
            return await search(*a, **k)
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
