"""The desktop notifier: shows normal notifications of Ubuntu, Windows or macOS for Incognito, also when the browser is closed.

It runs in your own desktop session (system/incognito-notify.service, on Windows a task at sign-in, on a Mac a launch agent) and needs only Python itself. It only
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

WIN, MAC = os.name == "nt", sys.platform == "darwin"
if WIN:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app import win
KEY = Path(os.environ.get("INCOGNITO_NOTIFY_KEY_FILE") or (Path(os.environ.get("ProgramData", "C:/ProgramData"), "Incognito/keys/notify.key") if WIN else "/Library/Application Support/Incognito/keys/notify.key" if MAC else "/etc/incognito-notify/incognito.key"))
STATE = Path(os.environ.get("STATE_DIRECTORY") or (Path(os.environ.get("LOCALAPPDATA", Path.home()), "Incognito") if WIN else Path.home() / "Library/Application Support/Incognito" if MAC else Path.home() / ".local" / "state" / "incognito-notify"))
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


TOAST = """$ErrorActionPreference = 'Stop'
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime]
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml($env:INCOGNITO_TOAST)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:INCOGNITO_NAME).Show((New-Object Windows.UI.Notifications.ToastNotification $x))"""


def toast(title, text, url, name="Incognito"):
    """The same on Windows, which opens the page itself on a click. name: as the installer told Windows. -> did it work"""
    e = lambda s, n: html.escape("".join(c for c in str(s)[:n] if c.isprintable()))  # noqa: E731
    xml = f'<toast activationType="protocol" launch="{e(url, 200)}"><visual><binding template="ToastGeneric"><text>{e(title, 200)}</text><text>{e(text, 300)}</text></binding></visual></toast>'
    shell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
    try:  # the words travel beside the command, never in it
        return subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", TOAST], env={**os.environ, "INCOGNITO_TOAST": xml, "INCOGNITO_NAME": name},
                              capture_output=True, timeout=60, creationflags=0x08000000).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


APP = Path("/Applications/Incognito.app/Contents/MacOS/Incognito")
PLAIN = ["-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run"]


def banner(title, text):
    """The same on a Mac, from the app Incognito (tools/mac.swift): a click opens the app, and with it the page. -> how it ended: 3 is that you do
    not want notifications. Without the app, or if macOS does not take them from it, a plain one."""
    words = [str(title)[:200], str(text)[:300]]
    try:
        code = subprocess.run([str(APP), "notify", *words], capture_output=True, timeout=600).returncode if APP.is_file() else 4  # the first time macOS asks you
    except (OSError, subprocess.SubprocessError):
        code = 4
    if code not in (0, 3):
        try:
            subprocess.run(["/usr/bin/osascript", *PLAIN, *words], capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
    return code


def show(title, text, url):
    """One notification. A click opens the page."""
    if MAC:
        threading.Thread(target=banner, args=(title, text), daemon=True).start()
        return
    if WIN:
        toast(title, text, url)
        return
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
        if WIN and win.shut_down():
            return 0  # you turned Incognito off. Opening it in the Start menu starts this again
        time.sleep(EVERY)


if __name__ == "__main__":
    sys.exit(main())
