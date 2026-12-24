"""Where your files are, and safe writing."""
import os
import secrets
import threading
from pathlib import Path

from app import config

ROOT = config.STATE  # everything is in its folder "me", with the same names as in Local AI
_lock = threading.RLock()


class Bad(Exception):
    """Something the user should read."""


def _temp(folder: Path):
    return folder / f".tmp-{secrets.token_hex(8)}"


def open_new(p: Path):
    return os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
                             | getattr(os, "O_NOFOLLOW", 0), 0o660), "wb")
