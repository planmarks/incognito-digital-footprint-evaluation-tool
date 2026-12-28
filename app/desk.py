"""Incognito in the Start menu of Windows:  pythonw -I desk.py open|stop

open turns Incognito on when it is off, and shows the page. stop turns all of it off: the three services, and with them the notifications and
the helper for Claude, which end by themselves (win.shut_down). The installer gave the person who installed it the right to do that, and only
that: stopping and starting. Only Python's own parts are used.
"""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import win  # noqa: E402
from app.service import RUNNING, SERVICES, STOPPED, STOPPING, reaches  # noqa: E402

PAGE = "http://localhost:8091/"
YES = 6
NO_RIGHT, DISABLED, NOT_THERE = 5, 1058, 1060


def say(text, ask=False, bad=False):
    """A small window. -> was the answer yes"""
    kind = (0x4 | 0x20 if ask else 0x30 if bad else 0x40) | 0x10000 | 0x40000  # the sign in it; in front, above the other windows
    return ctypes.windll.user32.MessageBoxW(None, text, "Incognito", kind) == YES


def why(code):
    return {NO_RIGHT: "Only the person who installed Incognito, or an administrator, can turn it on or off.",
            DISABLED: "The last installation did not finish. Open Incognito-Setup.exe again.",
            NOT_THERE: "Incognito is not installed completely. Open Incognito-Setup.exe again."}.get(code, f"Windows said no (error {code}). Restart the computer and try again.")


def wait(done, seconds=45):
    until = time.monotonic() + seconds
    while not done():
        if time.monotonic() > until:
            return False
        time.sleep(0.3)
    return True


def turn_on():
    """-> what went wrong, or nothing"""
    wait(lambda: all((win.state(n) or (STOPPED, 0))[0] != STOPPING for n in SERVICES))  # turned off a moment ago
    for name in SERVICES:
        code = win.start(name)
        if code:
            return why(code)
    for task in ("Notifications", "Claude"):  # they end when Incognito is turned off
        subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\schtasks.exe"), "/Run", "/TN", "\\Incognito\\" + task], capture_output=True, creationflags=win.QUIET)
    return "" if wait(lambda: reaches("127.0.0.1", 8091)) else "Incognito does not start. Restart the computer and try again."


def turn_off():
    for name in SERVICES:
        code = win.stop(name)
        if code:
            return why(code)
    return "" if wait(lambda: all((win.state(n) or (STOPPED, 0))[0] == STOPPED for n in SERVICES)) else "A part of Incognito does not stop. Restart the computer to end it."


def main(what):
    on = any((win.state(n) or (STOPPED, 0))[0] != STOPPED for n in SERVICES)
    if what == "open":
        if (win.state("Incognito") or (STOPPED, 0))[0] != RUNNING or not reaches("127.0.0.1", 8091):
            if bad := turn_on():
                return say(bad, bad=True)
        return os.startfile(PAGE)
    if not on:
        return say("Incognito is off already.\n\nTo turn it on, open Incognito in the Start menu.")
    if say("Shut down Incognito?\n\nA scan that is running is cut off, and there are no notifications. Your details stay.\n\nIt stays off until you open Incognito in the Start menu or restart the computer.", ask=True):
        bad = turn_off()
        say(bad or "Incognito is off.\n\nTo turn it on again, open Incognito in the Start menu.", bad=bool(bad))


if __name__ == "__main__":
    if sys.argv[1:] not in (["open"], ["stop"]):
        sys.exit("Use: desk.py open, or desk.py stop")
    main(sys.argv[1])
