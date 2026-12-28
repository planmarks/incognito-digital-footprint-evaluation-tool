"""Starting over: everything Incognito saved about you and your family is deleted.

From the sign-in page it works without the old password, as it is there for those who forgot it, and sets a new one. So it shows nothing, and
the old password counts until all is gone. From Settings the password stays as it is.
"""
import shutil
import threading
import time

from app import auth, config

from . import assistant, claude, company, files, household, log, notify, vault
from . import incognito as inc

PATIENCE = 30  # seconds for what is running to stop
_one = threading.Lock()


def _delete(p, new):
    for left in range(20, -1, -1):  # on Windows a virus scanner may hold a new file for a moment
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            else:
                p.unlink(missing_ok=True)
            return
        except OSError:
            if not left:
                raise files.Bad("Not everything could be deleted" + (", so your old password still counts" if new else "") + ". Restart the computer and try again.")
            time.sleep(0.1)


def _busy():
    return any((inc._run["running"], household._run["running"], company._run["running"], assistant._search["running"]))


def _quiet():
    """Ends what runs, as it would save its findings later."""
    claude.stop()
    asked, until = False, time.time() + PATIENCE
    while True:
        with inc._lock:
            inc._given.clear()
            inc._queue.clear()
        if not _busy():
            return
        inc.stop("Incognito is being reset")
        if company._run["running"] and not asked:
            asked = True
            try:
                inc.call("/stop", {}, 10)
            except (inc.Off, files.Bad):
                pass
        if time.time() > until:
            raise files.Bad("A check is still running and could not be stopped. Nothing was deleted. Try again in a few minutes.")
        time.sleep(0.2)


def _google_out():
    """What stays behind of GHunt's Google sign-in, which the online helper keeps, as a sentence for you. "" if nothing."""
    try:
        inc.google_sign_out()
        return ""
    except (inc.Off, files.Bad):
        return "The online helper did not answer. If you signed GHunt in to Google, it still is: sign it out under Settings, Scans."


def reset(password=None):
    """Deletes your details, results, letters, password vault, settings, notifications and logs, then sets the new password. None keeps the
    one you have. Returns what could not be deleted, as a sentence, or ""."""
    if password is not None:
        auth.strong(password)
    if not _one.acquire(blocking=False):
        raise files.Bad("Incognito is being reset already.")
    try:
        auth.sign_out_all()  # nobody saves anything meanwhile
        _quiet()
        with files._lock, vault._lock, notify._lock, log._lock:
            try:
                log.flush(collect=True)
                at = log._place().read_bytes()  # up to where the helper's notes were read: they name what it looked for, so they must not come back
            except (OSError, files.Bad):
                at = b""
            me = files.ROOT / "me"
            for p in [*(me.iterdir() if me.is_dir() else ()), files.ROOT / "notifications.json", *files.ROOT.glob(".tmp-*")]:
                _delete(p, password is not None)
            vault._open.clear()
            vault._tries.update(n=0, until=0.0)
            if at:
                me.mkdir(exist_ok=True)
                log._place().write_bytes(at)
            for run in (household._run, company._run):
                run.update(step="", error="", time=0.0)
            inc._run.update(step="", done=0, total=0, errors=[], started=0.0, live={}, events=[], last=0, depth="", stop=False, why="", person="", name="", parts=[])
            assistant._search["note"] = ""
            claude._job.clear()
            if password is not None:
                auth.set_password(password)
        try:  # on Windows: what the program printed
            with open(files.ROOT / "service.log", "r+b") as f:
                f.truncate(0)
        except OSError:
            pass
        left = _google_out()
        log.add("start", "Incognito was reset: everything was deleted" + (", and a new password was set" if password is not None else ""))
        return left
    finally:
        _one.release()


assert config.STATE == files.ROOT  # the password and the details are in the same folder
