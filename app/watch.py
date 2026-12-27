"""What this helper did, for the logs in Settings: every request to the internet and every program that it ran.

Only kept in memory, and only the newest. Incognito collects it and takes your details out before it saves anything. What a website
answered is not kept, only how: the status, the kind, the size and the time it took. Keys travel in headers, which are not noted at all.
"""
import re
import secrets
import threading
import time
from collections import deque
from contextvars import ContextVar
from pathlib import Path

BOOT, STARTED = secrets.token_hex(4), time.time()  # a new BOOT tells Incognito that the counting began again
MOST = 4000
check = ContextVar("watch_check", default="")  # which check asked for it
reach = ContextVar("watch_reach", default=None)  # {ok, lost}: how many questions of this check got an answer, for the pause of a scan
_rows, _lock, _n = deque(maxlen=MOST), threading.Lock(), 0


def _add(x):
    global _n
    with _lock:
        _n += 1
        _rows.append({"n": _n, "check": check.get(), **x})


def reached(ok=0, lost=0):
    r = reach.get()
    if r is not None:
        with _lock:
            r["ok"] += ok
            r["lost"] += lost


def web(began, **x):
    """One request. began: time.time() when it started."""
    reached(**{"ok" if x.get("status") else "lost": 1})
    _add({"what": "web", "t": began, "ms": round((time.time() - began) * 1000), **x})


def program(name, began, code, late=False, out="", stopped=False, note=""):
    """A program that ran. stopped: you stopped the scan. Its last words are only kept when it did not end well. note: what it did, in numbers."""
    bad = (late or code != 0) and not stopped
    _add({"what": "program", "t": began, "ms": round((time.time() - began) * 1000), "name": name, "code": code, "late": late, "stopped": stopped, "out": out.strip()[-800:] if bad else "", **({"note": note} if note else {})})


def memory():
    """{now, peak, most (0 is no limit), killed: programs that were ended because it ran out} in bytes, of this service with all it
    started, as Linux counts it. {} where it does not."""
    try:
        own = next(x[3:].strip() for x in Path("/proc/self/cgroup").read_text().splitlines() if x.startswith("0::"))
        at = Path("/sys/fs/cgroup" + own)

        def number(name):
            try:
                x = (at / name).read_text().strip()
            except OSError:  # peak is not there on older systems
                return 0
            return int(x) if x.isdigit() else 0
        killed = re.search(r"^oom_kill (\d+)", (at / "memory.events").read_text(), re.M)
        return {"now": number("memory.current"), "peak": number("memory.peak"), "most": number("memory.max"), "killed": int(killed[1]) if killed else 0}
    except (OSError, StopIteration):
        return {}


def since(boot, after, most=1000):
    with _lock:
        rows = [x for x in _rows if boot != BOOT or x["n"] > after][:most]
        return {"boot": BOOT, "started": STARTED, "rows": rows, "last": rows[-1]["n"] if rows else _n, "more": bool(rows) and rows[-1]["n"] < _n}
