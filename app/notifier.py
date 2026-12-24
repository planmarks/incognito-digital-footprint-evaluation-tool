"""The desktop notifier: shows normal Ubuntu notifications for Incognito, also when the browser is closed.

It runs in your own desktop session (system/incognito-notify.service) with the system's Python and nothing else. It only
asks this computer's Incognito, with a key that only you and Incognito can read, and learns titles, never what is in them."""
import html
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

KEY = Path(os.environ.get("INCOGNITO_NOTIFY_KEY_FILE", "/etc/incognito-notify/incognito.key"))
STATE = Path(os.environ.get("STATE_DIRECTORY") or Path.home() / ".local" / "state" / "incognito-notify")
PAGE = os.environ.get("INCOGNITO_PAGE", "http://127.0.0.1:8091")
EVERY = 30  # seconds
MANY = 3  # more at once become one notification
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open  # never through a proxy


def ask(base, path, key):
    """The program's answer, or None when it is off or does not answer well."""
    try:
        with _open(urllib.request.Request(base + path, headers={"x-notify-key": key}), timeout=15) as r:
            d = json.loads(r.read(1_000_000))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def show(title, text, url):
    """One notification. A click opens the page."""
    cmd = ["notify-send", "--app-name=Incognito", "--icon=dialog-information", "--action=default=Open", "--",
           str(title)[:200], html.escape(str(text)[:300])]

    def run():  # notify-send waits for the click, so each has its own thread
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=6 * 3600)
        except (OSError, subprocess.TimeoutExpired):
            return
        if r.stdout.strip() == "default":  # on its own, so the browser does not end when this program does
            subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "xdg-open", url], capture_output=True, timeout=30)
    threading.Thread(target=run, daemon=True).start()


def look(key, shown):
    """Shows what was not shown yet. Returns all that were shown."""
    d = ask(PAGE, "/api/desktop", key)
    if d is None:
        return shown
    fresh = [x for x in d.get("items") or [] if x.get("key") and x["key"] not in shown]
    if len(fresh) > MANY:
        show(f"{len(fresh)} things are waiting", "Open Incognito to see them.", "http://localhost:8091/")
    else:
        for x in fresh:
            show(x.get("title", ""), "Incognito", "http://localhost:8091/")
    return (shown + [x["key"] for x in fresh])[-500:]


def load():
    try:
        d = json.loads((STATE / "shown.json").read_text())
        return [str(x) for x in d] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save(shown):
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        tmp = STATE / "shown.tmp"
        tmp.write_text(json.dumps(shown))
        os.replace(tmp, STATE / "shown.json")
    except OSError:
        pass  # they may show once more after a restart


def main():
    try:
        key = KEY.read_text().strip()
    except OSError:
        print("No key for this account; nothing to show.")
        return 0  # another account on this computer
    shown = load()
    while True:
        now = look(key, shown)
        if now != shown:
            shown = now
            save(shown)
        time.sleep(EVERY)


if __name__ == "__main__":
    sys.exit(main())
