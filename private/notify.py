"""Notifications: a scan, home check or mailbox read finished (and how much new it found). A process records one here when it
ends; the bell and the desktop notifier ask for them every half minute. Nothing is sent anywhere else."""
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
from . import files

DESKTOP = ("titles", "plain", "off")  # what the desktop notifier may show
PLAIN = {"scan": "🔍 A scan finished", "home": "🏠 A home check finished", "mailbox": "✉️ A mailbox was read",
         **dict.fromkeys(("pages", "letters", "newsletters", "mail", "write"), "🤖 Your assistant did something")}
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


def _housekeep(d):
    week = clock_.time() - 8 * 86400
    d["seen"] = {k: v for k, v in d["seen"].items() if v > week}
    d["items"] = [x for x in d["items"] if not x["done"] or x["at"] > week][-KEEP:]


def record(key, title, text, kind="", tab="incognito"):
    """A process finished, or found something new: show it in the bell, at most once for a given key."""
    with _lock:
        d = _load()
        if key in d["seen"]:
            return
        d["seen"][key] = clock_.time()
        d["items"].append({"id": secrets.token_hex(8), "key": key, "title": title, "text": text, "kind": kind, "tab": tab, "ref": "",
                           "at": clock_.time(), "snooze": 0, "done": False})
        _housekeep(d)
        _save(d)


def job(kind, did, words, quiet):
    """One notification for a job of many small steps. did: {what was worked on: how it ended}. It shows once no step came for `quiet`
    seconds, and later steps are added to it until you press OK. words: {everything so far} -> its title and text."""
    with _lock:
        d, now = _load(), clock_.time()
        x = next((x for x in d["items"] if x["key"] == "job:" + kind and not x["done"]), None)
        if not x:
            x = {"id": secrets.token_hex(8), "key": "job:" + kind, "kind": kind, "tab": "incognito", "ref": "", "done": False, "did": {}}
            d["items"].append(x)
        x["did"].update(did)
        title, text = words(x["did"])
        x.update(title=title, text=text, at=now, snooze=now + quiet)
        _housekeep(d)
        _save(d)


def refresh(now=None):
    """The notifications to show now, newest first."""
    now = now or datetime.now()
    with _lock:
        d = _load()
        _housekeep(d)
        _save(d)
    t = now.timestamp()
    show = [{k: v for k, v in x.items() if k != "did"} for x in d["items"] if not x["done"] and x["snooze"] <= t]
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
            if x["snooze"] <= clock_.time():  # not one that you have not seen yet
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
