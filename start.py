"""Starts Incognito without installing it, for trying it out and for development:  python start.py

Three programs start, only on this computer: the page (8091), the online helper (8092) and the home network check (8095).
Your data goes to the folder "data" next to this file. The walls between the programs that the installers set up on Ubuntu,
Windows and macOS are missing here, and Sherlock, Maigret, GHunt and the others are only there after an installation. Ctrl+C stops everything."""
import getpass
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROGRAMS = (("private.main:app", 8091), ("app.check:app", 8092), ("app.lan:app", 8095))


def main():
    os.environ.setdefault("INCOGNITO_DATA", str(HERE / "data"))
    os.environ.update(INCOGNITO_CHECK_KEY=secrets.token_hex(32), INCOGNITO_LAN_KEY=secrets.token_hex(32), INCOGNITO_NOTIFY_KEY=secrets.token_hex(32), PYTHONDONTWRITEBYTECODE="1")
    from app import auth, config
    if not (config.STATE / "auth.json").exists():
        first = getpass.getpass("Choose a password for Incognito (10 or more characters; it does not show while you type): ")
        if first != getpass.getpass("Type it again: "):
            sys.exit("The passwords do not match. Start again.")
        try:
            auth.set_password(first)
        except ValueError as e:
            sys.exit(str(e))
    running = [subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(port), "--no-server-header", "--log-level", "warning"], cwd=HERE)
               for app, port in PROGRAMS]
    running.append(subprocess.Popen([sys.executable, str(HERE / "app" / "claude.py")], cwd=HERE))  # starts your own Claude, if you switch that on
    print("Open http://localhost:8091 in your browser. Ctrl+C here stops Incognito.", flush=True)
    try:
        while all(p.poll() is None for p in running):
            time.sleep(0.5)
        print("One of the programs stopped, so the others stop too. The message above says why.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in running:
            p.terminate()


if __name__ == "__main__":
    main()
