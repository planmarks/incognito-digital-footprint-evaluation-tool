"""Runs Incognito's three programs as services of Windows or macOS, as systemd does on Ubuntu. Started by the system:  python -I service.py Incognito

Each has an account of its own that Windows makes for it (NT SERVICE\\Incognito and so on), without a password and without rights. What each
may open is set by system/windows.py: the page may open your details and reach only this computer, the online helper may reach the internet
but not your details, and the home network check neither.

Started with the word "test", a service only tries what it must not be able to do, writes down how that went, and ends. The page also tries
the internet every hour while it runs: another program may take the place of the Windows firewall long after the installation.

On a Mac each has a user of its own, and system/macos.py builds the walls: the sandbox of macOS and its packet filter.
"""
import ctypes
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # C:\Program Files\Incognito
MAC = sys.platform == "darwin"
STATE = Path("/Library/Application Support/Incognito") if MAC else Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Incognito"
WALL = Path("/var/run/incognito-wall")  # there once the packet filter of this Mac has our rules; gone after a restart
SERVICES = {  # its program, port, folder, and the keys it may read
    "Incognito": ("private.main:app", 8091, "data", {"check.key": "INCOGNITO_CHECK_KEY", "lan.key": "INCOGNITO_LAN_KEY", "notify.key": "INCOGNITO_NOTIFY_KEY"}),
    "IncognitoCheck": ("app.check:app", 8092, "check", {"check.key": "INCOGNITO_CHECK_KEY"}),
    "IncognitoLan": ("app.lan:app", 8095, "lan", {"lan.key": "INCOGNITO_LAN_KEY"})}
STOPPED, STARTING, STOPPING, RUNNING = 1, 2, 3, 4
OUTSIDE = ("1.1.1.1", "8.8.8.8", "9.9.9.9")


def prepare(name):
    """Its surroundings. What it prints goes to a small file in its own folder."""
    _, _, folder, keys = SERVICES[name]
    mine = STATE / folder
    log = mine / "service.log"
    try:
        if log.is_file() and log.stat().st_size > 1_000_000:
            log.unlink()
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    temp = mine / "temp"
    temp.mkdir(exist_ok=True)
    sys.dont_write_bytecode = True
    os.environ.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), PYTHONDONTWRITEBYTECODE="1", INCOGNITO_OUI=str(HERE / "oui.txt"), INCOGNITO_OSINT=str(HERE / "osint"))
    if name == "Incognito":
        os.environ.update(INCOGNITO_DATA=str(mine), INCOGNITO_SERVICE="1")  # the second: the page can turn everything off
    else:
        os.environ.update(HOME=str(mine), USERPROFILE=str(mine), STATE_DIRECTORY=str(mine))
    for file, env in keys.items():
        os.environ[env] = (STATE / "keys" / file).read_text().strip()
    if MAC and Path("/etc/ssl/cert.pem").is_file():
        os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"  # the certificates that macOS keeps for programs like these
    import site
    site.addsitedir(str(next((HERE / "venv/lib").glob("python3.*/site-packages")) if MAC else HERE / "venv" / "Lib" / "site-packages"))
    sys.path.insert(0, str(HERE))
    os.chdir(mine)


def reaches(ip, port=80):
    try:
        socket.create_connection((ip, port), 5).close()
        return True
    except OSError:
        return False


def finds(name="example.com"):
    """Can it look up a name? Another program does that on a Mac, so it would be a way around the packet filter."""
    try:
        return bool(socket.getaddrinfo(name, 80))
    except OSError:
        return False


def outside():
    """Does it reach the internet?"""
    return any(reaches(ip) for ip in OUTSIDE) or (MAC and finds())


def opens(p):
    """Can it look into that folder, or read that file?"""
    try:
        if p.is_dir():
            list(p.iterdir())
        else:
            p.read_bytes()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def test(name):
    """{what: was it possible}"""
    out = {"internet": outside()}
    out.update({folder: opens(STATE / folder) for _, _, folder, _ in SERVICES.values()}, keys=[f for f in ("check.key", "lan.key", "notify.key") if opens(STATE / "keys" / f)])
    (STATE / SERVICES[name][2] / "test.json").write_text(json.dumps(out), encoding="utf-8")


def look(before):
    """Does the wall around the page still stand? You are told once a day while it does not. -> is it open"""
    from private import log, notify
    is_open, wall = outside(), "protection of macOS" if MAC else "Windows firewall"
    if is_open:
        notify.record("wall:" + time.strftime("%Y-%m-%d"), f"⚠️ The {wall} no longer keeps Incognito off the internet",
                      "Your details are still only on this computer, but this protection is gone. " + ("" if MAC else "Did another program replace the firewall? ") + "Run the installer again: it checks everything.")
    if is_open != before:
        log.add("problem" if is_open else "start", f"The page can reach the internet: the {wall} does not block it" if is_open else "The page cannot reach the internet, as it should be", is_open)
    return is_open


def watch(every=3600):
    before = None
    while True:
        try:
            before = look(before)
        except Exception:  # the page goes on without it
            import traceback
            traceback.print_exc()
        time.sleep(every)


def nickname():
    """http://incognito.local, while the page runs."""
    from app import address
    try:
        address.serve()
    except OSError:  # another program has port 80 and keeps it. The page is at http://localhost:8091 as ever
        pass


def server(name):
    import uvicorn
    program, port, _, _ = SERVICES[name]
    return uvicorn.Server(uvicorn.Config(program, host="127.0.0.1", port=port, server_header=False, access_log=False, log_level="warning", timeout_graceful_shutdown=5))


# ---------- on a Mac, where launchd needs no more than a program that runs

def closed(every=60):
    """Waits until the packet filter keeps the home network check at home. After a start of the computer that takes a moment."""
    while not WALL.exists() or outside():
        time.sleep(1 if not WALL.exists() else every)


def serve_mac(name, what=""):
    prepare(name)
    if what == "test":
        return test(name)
    if name == "IncognitoLan":
        closed()
    s = server(name)

    def then():
        while not s.started:
            time.sleep(0.1)
        if name == "Incognito":
            watch()
        while name == "IncognitoLan":  # it has nobody to tell, so it goes: it is started again, and waits above
            time.sleep(3600)
            if outside():
                print("The home network check can reach the internet, so it ends")
                os._exit(1)
    threading.Thread(target=then, daemon=True).start()
    s.run()


# ---------- how a service talks to Windows

class _Status(ctypes.Structure):
    _fields_ = [(k, ctypes.c_uint32) for k in ("type", "state", "accepts", "code", "own", "point", "hint")]


def serve(name):
    """Hands this program over to Windows, and comes back when the service has ended. OSError: Windows did not start it."""
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.RegisterServiceCtrlHandlerExW.restype = ctypes.c_void_p
    api.SetServiceStatus.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Status)]
    Main = ctypes.WINFUNCTYPE(None, ctypes.c_uint32, ctypes.POINTER(ctypes.c_wchar_p))
    Handler = ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p)
    now = {"server": None, "handle": None, "stop": False, "over": False}

    def say(state, code=0):
        s = _Status(0x10, state, 0x5 if state == RUNNING else 0, 1066 if code else 0, code, 0, 30_000 if state in (STARTING, STOPPING) else 0)  # 5: stop, and the computer shuts down
        api.SetServiceStatus(now["handle"], ctypes.byref(s))

    def handle(what, *_):
        if what in (1, 5):
            now["stop"] = True
            say(STOPPING)
            if now["server"]:
                now["server"].should_exit = True
        return 0 if what in (1, 4, 5) else 120

    def run(n, words):
        code = 1
        now["handle"] = api.RegisterServiceCtrlHandlerExW(name, handler, None)
        say(STARTING)
        try:
            prepare(name)
            if "test" in [words[i] for i in range(1, n)]:
                say(RUNNING)
                test(name)
                code = 0
                return
            now["server"] = s = server(name)

            def started():
                while not s.started and not s.should_exit:
                    time.sleep(0.1)
                if s.started and not now["stop"] and not now["over"]:
                    say(RUNNING)
                    if name == "Incognito":
                        threading.Thread(target=nickname, daemon=True).start()
                        watch()
            threading.Thread(target=started, daemon=True).start()
            if now["stop"]:
                s.should_exit = True
            s.run()
            code = 0 if now["stop"] else 1  # it ended by itself: Windows starts it again
        except BaseException:  # also SystemExit, when its port is taken
            import traceback
            traceback.print_exc()
        finally:
            now["over"] = True
            say(STOPPED, code)
    handler, main = Handler(handle), Main(run)

    class Entry(ctypes.Structure):
        _fields_ = [("name", ctypes.c_wchar_p), ("main", Main)]
    if not api.StartServiceCtrlDispatcherW((Entry * 2)(Entry(name, main), Entry(None, ctypes.cast(None, Main)))):
        raise ctypes.WinError(ctypes.get_last_error())


if __name__ == "__main__":
    if len(sys.argv) != 2 and not (MAC and sys.argv[2:] == ["test"]) or sys.argv[1] not in SERVICES:
        sys.exit(f"The system starts this by itself, with one of these names: {', '.join(SERVICES)}")
    if MAC:
        sys.exit(serve_mac(*sys.argv[1:]))
    try:
        serve(sys.argv[1])
    except OSError as e:
        sys.exit(f"Only Windows can start this, as a service ({e.winerror}).")
