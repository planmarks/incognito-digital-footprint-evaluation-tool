"""Notifications: letters without an answer, removed things that were found again, and news from the home network check.
The bell and the desktop notifier ask for them every half minute; nothing is sent anywhere else."""
import hmac
import json
import os
import secrets
import threading
import time as clock_
from datetime import date, datetime, time, timedelta
from pathlib import Path

from app import config

from . import business as biz
from . import dossier, files, household, letters

DESKTOP = ("titles", "plain", "off")  # what the desktop notifier may show
PLAIN = {"home check": "🏠 Your home check", "letter": "✉️ A letter has no answer", "back": "↩️ Something was found again"}
MORNING = time(9, 0)  # when "Tomorrow" comes
KEEP = 300
_lock = threading.Lock()
_asked = 0.0


def _settings_file():
    return files.ROOT / "me" / ".notify.json"


def _state_file():
    return config.STATE / "notifications.json"


def settings():
    how = biz._load(_settings_file(), {}).get("desktop", "titles")
    return {"desktop": how if how in DESKTOP else "off"}  # a broken file: show nothing


def save_settings(how):
    _settings_file().parent.mkdir(parents=True, exist_ok=True)
    biz._write(_settings_file(), json.dumps({"desktop": how}))
    return settings()


def _load():
    try:
        d = json.loads(_state_file().read_text(encoding="utf-8"))
        if isinstance(d.get("items"), list) and isinstance(d.get("seen"), dict):
            return d
    except (OSError, ValueError, AttributeError):
        pass
    return {"items": [], "seen": {}}


def _save(d):
    config.atomic_write(_state_file(), json.dumps(d, ensure_ascii=False))


def refresh(now=None):
    """Makes the new notifications. Returns the ones to show now, newest first."""
    now = now or datetime.now()
    with _lock:
        d = _load()
        try:
            due = household.notices(now) + letters.notices(now) + dossier.notices(now)
        except files.Bad:  # a broken settings file: show what there was
            due = []
        for x in due:
            if x["key"] in d["seen"]:
                continue
            d["seen"][x["key"]] = clock_.time()
            d["items"].append({"id": secrets.token_hex(8), **{k: x[k] for k in ("key", "title", "text", "kind", "tab", "ref")},
                               "at": x["at"].timestamp(), "snooze": 0, "done": False})
        week = clock_.time() - 8 * 86400
        d["seen"] = {k: v for k, v in d["seen"].items() if v > week}
        d["items"] = [x for x in d["items"] if not x["done"] or x["at"] > week][-KEEP:]
        _save(d)
    t = now.timestamp()
    show = [x for x in d["items"] if not x["done"] and x["snooze"] <= t]
    return sorted(show, key=lambda x: -max(x["at"], x["snooze"]))


def _change(i, fn):
    with _lock:
        d = _load()
        x = next((x for x in d["items"] if x["id"] == i), None)
        if not x:
            raise files.Bad("That notification is gone.")
        fn(x)
        _save(d)


def done(i):
    _change(i, lambda x: x.update(done=True))


def snooze(i, minutes=0, tomorrow=False):
    t = datetime.combine(date.today() + timedelta(days=1), MORNING).timestamp() if tomorrow else clock_.time() + minutes * 60
    _change(i, lambda x: x.update(snooze=t))


def done_all():
    with _lock:
        d = _load()
        for x in d["items"]:
            x["done"] = True
        _save(d)


# ---------- the desktop notifier (app/notifier.py), with its own key

def _key():
    d = os.environ.get("CREDENTIALS_DIRECTORY")
    if d and (Path(d) / "notify-key").is_file():
        return (Path(d) / "notify-key").read_text().strip()
    return os.environ.get("INCOGNITO_NOTIFY_KEY", "")


def allowed(got):
    k = _key()
    return len(k) >= 32 and hmac.compare_digest(str(got).encode(), k.encode())


def running():
    """True while the notifier is asking; the page then leaves the pop-ups to it."""
    return clock_.time() - _asked < 45


def desktop():
    """Titles, or only the kind of thing. Never the text."""
    global _asked
    _asked = clock_.time()
    how = settings()["desktop"]
    if how == "off":
        return []
    return [{"key": f"{x['id']}:{x['snooze']:g}", "tab": x["tab"], "title": x["title"] if how == "titles" else PLAIN.get(x["kind"], "Something")}
            for x in refresh()]
