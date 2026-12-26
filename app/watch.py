"""What this helper did, for the logs in Settings: every request to the internet and every program that it ran.

Only kept in memory, and only the newest. Incognito collects it and takes your details out before it saves anything. What a website
answered is not kept, only how: the status, the kind, the size and the time it took. Keys travel in headers, which are not noted at all.
"""
import secrets
import threading
import time
from collections import deque
from contextvars import ContextVar

BOOT, STARTED = secrets.token_hex(4), time.time()  # a new BOOT tells Incognito that the counting began again
MOST = 4000
check = ContextVar("watch_check", default="")  # which check asked for it
_rows, _lock, _n = deque(maxlen=MOST), threading.Lock(), 0


def _add(x):
    global _n
    with _lock:
        _n += 1
        _rows.append({"n": _n, "check": check.get(), **x})


def web(began, **x):
    """One request. began: time.time() when it started."""
    _add({"what": "web", "t": began, "ms": round((time.time() - began) * 1000), **x})


def program(name, began, code, late=False, out="", stopped=False):
    """A program that ran. stopped: you stopped the scan. Its last words are only kept when it did not end well."""
    bad = (late or code != 0) and not stopped
    _add({"what": "program", "t": began, "ms": round((time.time() - began) * 1000), "name": name, "code": code, "late": late, "stopped": stopped, "out": out.strip()[-800:] if bad else ""})


def since(boot, after, most=1000):
    with _lock:
        rows = [x for x in _rows if boot != BOOT or x["n"] > after][:most]
        return {"boot": BOOT, "started": STARTED, "rows": rows, "last": rows[-1]["n"] if rows else _n, "more": bool(rows) and rows[-1]["n"] < _n}
