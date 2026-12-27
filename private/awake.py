"""Keeps an Ubuntu computer awake while a scan runs.

The page has no way to ask for that itself: it is closed off from the system on purpose. It only keeps a small file fresh. The system sees that
file (system/incognito-awake.path) and holds the computer awake for as long as it is fresh (system/incognito-awake.service).
"""
import threading
import time
from pathlib import Path

from . import files

FRESH = 60  # seconds; the service lets go when the file is older than 4 minutes, for example after a crash
HELD = Path("/run/incognito-awake/on")  # there while the computer is held awake


def _file():
    return files.ROOT / "awake"


class Awake:
    """The same three as in app/win.py: made is held, poll() is None while it is, terminate() lets go."""

    def __init__(self):
        self._over, self._lock = threading.Event(), threading.Lock()
        _file().write_text(str(time.time()))
        threading.Thread(target=self._keep, daemon=True).start()

    def _keep(self):
        while not self._over.wait(FRESH):
            with self._lock:
                if self._over.is_set():
                    return
                try:
                    _file().write_text(str(time.time()))
                except OSError:
                    pass  # a full disk, for example; the next try is in a minute

    def poll(self):
        return 0 if self._over.is_set() else None

    def terminate(self):
        with self._lock:
            self._over.set()
            _file().unlink(missing_ok=True)
