"""The macOS installer, after the app Incognito Setup (tools/mac.swift) asked you what it has to know and system/install-mac.sh got a Python. It
does what install.sh does on Ubuntu and system/windows.py on Windows:

the program in /opt/incognito, which only the system can change; your details in /Library/Application Support/Incognito, where each service can
open only its own folder; three services with users of their own; and walls that keep the page and the home network check off the internet. There
are two kinds. The sandbox of macOS closes the page in, also for name lookups, and keeps all three out of your files. The packet filter (pf) of
macOS looks at the user of a program, and lets the home network check talk to the home network only.

The window reads what is printed here: "2. …" begins a step, "   Tool 3 of 7" says how far it is, and "   Note: …" is shown at the end.

    macos.py install <number of your user>      answers come in INCOGNITO_ANSWERS
    macos.py uninstall <number of your user>
    macos.py switch                             turns Incognito off or on, as the page or the app Incognito asked
"""
import grp
import http.client
import json
import os
import plistlib
import pwd
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
sys.dont_write_bytecode = True
from app import address  # noqa: E402
from app.mac import STATE as S  # noqa: E402
from app.service import SERVICES, WALL, reaches  # noqa: E402
from system import scantools  # noqa: E402
from system.scantools import Stop, python_of, run, uv  # noqa: E402

D = Path("/opt/incognito")
WALLS, PYTHON, READY = D / "walls", D / "python3", D / "ready"
LABEL = "global.muru.incognito."
DAEMONS, AGENTS = Path("/Library/LaunchDaemons"), Path("/Library/LaunchAgents")
APPS = Path("/Applications")
OPENER, SETUP = APPS / "Incognito.app", APPS / "Utilities/Incognito Setup.app"
PARTS = {"Incognito": "page", "IncognitoCheck": "check", "IncognitoLan": "lan"}
USERS = {"Incognito": "_incognito", "IncognitoCheck": "_incognitocheck", "IncognitoLan": "_incognitolan"}
TITLES = {"Incognito": "Incognito", "IncognitoCheck": "Incognito online checks", "IncognitoLan": "Incognito home network check"}
ANCHOR = "com.apple/250.Incognito"  # macOS reads all rules below com.apple/, so its own list of rules stays as it is
NEEDS_PASSWORD = 3


# ---------- users

def number(name):
    """The number of a user that is there, or None."""
    try:
        return pwd.getpwnam(name).pw_uid
    except KeyError:
        return None


def users():
    """A hidden user for each service, without a password and without a home."""
    for name, user in USERS.items():
        if number(user) is not None:
            continue
        taken = {u.pw_uid for u in pwd.getpwall()} | {g.gr_gid for g in grp.getgrall()}
        n = next((i for i in range(430, 500) if i not in taken), None)
        if n is None:
            raise Stop("There is no free number for a user of Incognito on this Mac.")
        dscl = lambda *a: run("/usr/bin/dscl", ".", *a)  # noqa: E731
        dscl("-create", f"/Groups/{user}", "PrimaryGroupID", n)
        dscl("-create", f"/Users/{user}", "UniqueID", n)
        for k, v in (("PrimaryGroupID", n), ("UserShell", "/usr/bin/false"), ("NFSHomeDirectory", "/var/empty"), ("RealName", TITLES[name]), ("Password", "*"), ("IsHidden", 1)):
            dscl("-create", f"/Users/{user}", k, v)
        run("/usr/bin/dscacheutil", "-flushcache", fine=None)
        for _ in range(40):
            if number(user) == n:
                break
            time.sleep(0.25)
        else:
            raise Stop(f"The user {user} could not be made.")


# ---------- the walls

def sandbox(*lines):
    return "(version 1)\n(allow default)\n" + "\n".join(lines) + "\n"


def text(path):
    """A path in the language of the sandbox."""
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def files_for(part):
    """Of files it gets the program, its own folder and nothing of yours. The rule that comes last counts."""
    others = " ".join(f"(subpath {text(S / x)})" for x in ("data", "check", "lan") if x != part)
    return [f'(deny file-read* file-write* (subpath "/Users") (subpath "/Volumes") (subpath "/private/var/root") {others})', "(deny file-write*)",
            f'(allow file-write* (subpath {text(S / part)}) (literal "/dev/null") (literal "/dev/zero") (literal "/dev/tty") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))']


# programs of macOS that would look up names, or fetch something, for somebody else
NO_HELP = '(deny mach-lookup (global-name-regex #"^com\\.apple\\.(dnssd|nsurlsessiond|nsurlstorage|networkserviceproxy|cfnetwork|CFNetwork|webkit|WebKit|lsd|coreservices|pasteboard|pboard)"))'
NO_OTHER_WAY = '(deny network-outbound)\n(allow network-outbound (remote tcp "*:*") (remote udp "*:*"))'  # the packet filter sees these two; the rest is name lookups and ping


def sandboxes():
    return {"page": sandbox(*files_for("data"), f"(allow file-write* (literal {text(S / 'switch/page')}))", "(deny network-outbound)", '(allow network-outbound (remote ip "localhost:*"))', NO_HELP),
            "check": sandbox(*files_for("check")),
            "lan": sandbox(*files_for("lan"), NO_OTHER_WAY, NO_HELP),
            "name": sandbox('(deny file-read* file-write* (subpath "/Users") (subpath "/Volumes"))', '(deny file-write*)', '(allow file-write* (literal "/dev/null"))', "(deny network-outbound)")}


HOME = "127.0.0.0/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 224.0.0.251 239.255.255.250"  # this Mac, home networks, and the two group addresses where devices say their names


def rules(page, lan):
    """For the packet filter. page, lan: the numbers of their users."""
    no = "block return out quick"
    return f"""# Incognito: the page talks to this Mac only, and the home network check to the home network only
table <incognito_home> const {{ {HOME} }}
{no} inet proto {{ tcp udp }} from any to ! 127.0.0.0/8 user {page}
{no} inet6 proto {{ tcp udp }} from any to ! ::1 user {page}
{no} inet proto {{ tcp udp }} from any to ! <incognito_home> user {lan}
{no} inet6 proto {{ tcp udp }} from any to ! ::1 user {lan}
"""


# Another program, or an update of macOS, may throw the rules away: so they are put back every five minutes
KEEP = f"""#!/bin/sh
/sbin/pfctl -q -a {ANCHOR} -f {WALLS}/rules.conf || exit 1
/sbin/pfctl -s info 2>/dev/null | /usr/bin/grep -q "Status: Enabled" || /sbin/pfctl -E 2>&1 | /usr/bin/sed -n "s/^Token : //p" > /var/run/incognito-token
/usr/bin/touch {WALL}
"""


def walls():
    """Writes them, and puts up the packet filter."""
    WALLS.mkdir(exist_ok=True)
    for name, t in sandboxes().items():
        (WALLS / f"{name}.sb").write_text(t)
    (WALLS / "rules.conf").write_text(rules(number(USERS["Incognito"]), number(USERS["IncognitoLan"])))
    (WALLS / "keep.sh").write_text(KEEP)
    readable(WALLS)
    WALL.unlink(missing_ok=True)
    run("/bin/sh", WALLS / "keep.sh")


def tested():
    """Each service tries, as itself, what it must not be able to do. -> [what is wrong]"""
    bad = []
    try:
        urllib.request.urlopen("http://1.1.1.1/", timeout=8).close()
        online = True
    except urllib.error.HTTPError:
        online = True
    except OSError:
        online = False
        print("   Note: there is no internet now, so the internet block could not be checked. Run this again later.")
    may = {"Incognito": ["check.key", "lan.key", "notify.key"], "IncognitoCheck": ["check.key"], "IncognitoLan": ["lan.key"]}
    for name, (_, _, mine, _) in SERVICES.items():
        out, label = S / mine / "test.json", LABEL + PARTS[name] + ".test"
        out.unlink(missing_ok=True)
        f = WALLS / "test.plist"
        f.write_bytes(plistlib.dumps({**job(name, "test"), "Label": label, "KeepAlive": False}))
        f.chmod(0o644)
        end(label)
        begin(label, f)
        got = None
        for _ in range(240):
            try:
                got = json.loads(out.read_text(encoding="utf-8"))
                break
            except (OSError, ValueError):  # not there, or not written to the end
                time.sleep(0.25)
        end(label)
        f.unlink()
        if got is None:
            raise Stop(f"The service {name} could not be tested. {last_words(name)}")
        out.unlink()
        title = TITLES[name]
        if got["internet"] and name != "IncognitoCheck":
            bad.append(f"{title} can reach the internet")
        if online and not got["internet"] and name == "IncognitoCheck":
            print("   Note: the online checks cannot reach the internet now. Another program may block them.")
        bad += [f"{title} can open the folder {x}" for x in ("data", "check", "lan") if got[x] and x != mine]
        if not got[mine] or got["keys"] != may[name]:
            bad.append(f"{title} has the wrong keys or cannot open its own folder")
    return bad


# ---------- services

def job(name, *words):
    """What launchd has to know about one of the three."""
    part, mine = PARTS[name], S / SERVICES[name][2]
    return {"Label": LABEL + part, "UserName": USERS[name], "GroupName": USERS[name], "Umask": 0o77, "WorkingDirectory": "/",
            "ProgramArguments": ["/usr/bin/sandbox-exec", "-f", str(WALLS / f"{part}.sb"), str(PYTHON), "-I", str(D / "app/service.py"), name, *words],
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 5, "ProcessType": "Interactive" if part == "page" else "Standard",
            "SoftResourceLimits": {"NumberOfFiles": 8192}, "HardResourceLimits": {"NumberOfFiles": 8192},  # usually 256, and a scan has hundreds of websites open
            "StandardOutPath": str(mine / "start.log"), "StandardErrorPath": str(mine / "start.log")}


def jobs():
    """{part: what launchd has to know}: the three, the name incognito.local, the packet filter, and the switch."""
    alone = {"RunAtLoad": True, "WorkingDirectory": "/"}
    all_ = {**{PARTS[n]: job(n) for n in SERVICES},
            "name": {**alone, "Label": LABEL + "name", "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 30,
                     "ProgramArguments": ["/usr/bin/sandbox-exec", "-f", str(WALLS / "name.sb"), str(PYTHON), "-I", str(D / "app/address.py")]},
            "wall": {**alone, "Label": LABEL + "wall", "StartInterval": 300, "ProgramArguments": ["/bin/sh", str(WALLS / "keep.sh")]},
            "switch": {"Label": LABEL + "switch", "WorkingDirectory": "/", "WatchPaths": [str(S / "switch/page"), str(S / "switch/person")], "ThrottleInterval": 1,
                       "ProgramArguments": [str(PYTHON), "-I", str(D / "system/macos.py"), "switch"]}}
    return {k: {**j, "AssociatedBundleIdentifiers": ["global.muru.incognito"]} for k, j in all_.items()}  # so macOS lists them under Incognito


RUNS = ("page", "check", "lan", "name")  # what the switch turns off


def helpers():
    """Two small programs in your own session, with no more rights than you have."""
    return {part: {"Label": LABEL + part, "ProgramArguments": [str(PYTHON), "-I", str(D / "app" / f)], "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 30,
                   "LimitLoadToSessionType": "Aqua", "AssociatedBundleIdentifiers": ["global.muru.incognito"]} for part, f in (("notifications", "notifier.py"), ("claude", "claude.py"))}


def launchctl(*words, fine=None):
    return run("/bin/launchctl", *words, fine=fine)


def there(label, at="system"):
    return launchctl("print", f"{at}/{label}").returncode == 0


def end(label, at="system", seconds=40):
    """-> is it gone"""
    if there(label, at):
        launchctl("bootout", f"{at}/{label}")
    for _ in range(seconds * 4):
        if not there(label, at):
            return True
        time.sleep(0.25)
    return False


def begin(label, plist, at="system"):
    """Starts it. launchd may need a moment to forget the one before."""
    launchctl("enable", f"{at}/{label}")
    for _ in range(10):
        p = launchctl("bootstrap", at, plist)
        if p.returncode == 0 or there(label, at):
            return
        time.sleep(1)
    raise Stop(f"macOS does not start {label}: {(p.stderr or p.stdout).strip()[-300:]}")


def halt():
    """Stops everything of Incognito that runs, and nothing of it starts any more until the installer has done all of its work."""
    for part in jobs():
        if not end(LABEL + part):
            raise Stop(f"{LABEL + part} does not stop. Restart the Mac and try again.")
        (DAEMONS / f"{LABEL + part}.plist").unlink(missing_ok=True)
    for _, port, _, _ in SERVICES.values():
        for _ in range(20):
            if not reaches("127.0.0.1", port):
                break
            time.sleep(0.5)
        else:
            raise Stop(f"Another program uses port {port}. If the try-out version of Incognito is open, close its window and try again.")


def written(folder, job_):
    f = folder / f"{job_['Label']}.plist"
    f.write_bytes(plistlib.dumps(job_))
    f.chmod(0o644)
    os.chown(f, 0, 0)
    return f


def start():
    for part, j in jobs().items():
        begin(j["Label"], written(DAEMONS, j))
    for name, (_, port, _, _) in SERVICES.items():
        for _ in range(120):
            if reaches("127.0.0.1", port):
                break
            time.sleep(0.5)
        else:
            raise Stop(f"{name} did not start. Send this output:\n{last_words(name)}")


def at_sign_in(person):
    for j in helpers().values():
        f = written(AGENTS, j)
        end(j["Label"], f"gui/{person}", 10)
        try:
            begin(j["Label"], f, f"gui/{person}")
        except Stop:
            print("   Note: Notifications and the helper for Claude start the next time you sign in to this Mac.")


def switch():
    """Turns the services off or on. They come back by themselves when the Mac starts again."""
    asked = []
    for who in ("page", "person"):
        try:
            f = os.open(S / "switch" / who, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            continue
        with open(f, "rb") as f:
            asked.append((os.fstat(f.fileno()).st_mtime, f.read(10).strip()))
    when, what = max(asked, default=(0, b""))
    if abs(time.time() - when) > 120:  # from another day
        return
    if what == b"off":
        for part in RUNS:
            end(LABEL + part)
    if what == b"on":
        for part in RUNS:
            if not there(LABEL + part):
                begin(LABEL + part, DAEMONS / f"{LABEL + part}.plist")


def last_words(name):
    out = ""
    for f in ("start.log", "service.log"):
        try:
            out += (S / SERVICES[name][2] / f).read_text(encoding="utf-8", errors="replace")[-1500:]
        except OSError:
            pass
    return out


# ---------- the program

def readable(path):
    """Everybody may read it, only the system may change it."""
    run("/usr/sbin/chown", "-RhP", "root:wheel", path)
    run("/bin/chmod", "-RP", "u=rwX,go=rX", path)


def program(base):
    """Incognito itself: enough to check the walls. base: the Python for it."""
    PYTHON.unlink(missing_ok=True)
    PYTHON.symlink_to(base)  # a name that stays when Python gets a new version: your assistant has it in its settings
    for name in ("app", "private", "system"):
        shutil.rmtree(D / name, ignore_errors=True)
        shutil.copytree(SOURCE / name, D / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("requirements.txt", "LICENSE"):
        shutil.copyfile(SOURCE / name, D / name)
    if not python_of(D / "venv").exists():
        uv("venv", "--clear", "--python", base, D / "venv")
    uv("pip", "install", "--python", python_of(D / "venv"), "-r", D / "requirements.txt")
    run(python_of(D / "venv"), "-m", "compileall", "-q", D / "app", D / "private", fine=None)
    readable(D)


HOSTS = Path("/etc/hosts")
OURS = [f"{ip} {address.NAME} # Incognito" for ip in (address.IP, address.IP6)]


def nickname(on=True):
    """The name incognito.local in the hosts file of this Mac, or out of it. The installation goes on without it."""
    try:
        was = HOSTS.read_bytes().decode("latin-1")  # every byte comes back as it was
        now = "".join(x for x in was.splitlines(True) if x.strip() not in OURS)
        if on and not re.search(rf"^[^#\n]*\s{re.escape(address.NAME)}(?=\s|#|$)", now, re.M):
            now += ("\n" if now and not now.endswith("\n") else "") + "\n".join(OURS) + "\n"
        if now != was:
            with open(HOSTS, "r+", encoding="latin-1", newline="") as f:  # in place: it keeps its rights
                f.write(now)
                f.truncate()
    except OSError:
        print(f"   Note: The name {address.NAME} could not be {'set up' if on else f'removed from the file {HOSTS}'}." + (f" Incognito opens at {address.PAGE}" if on else ""))
        return
    if on and not handed_over():
        print(f"   Note: http://{address.NAME} does not work here, most likely because another program uses port 80. Incognito opens at {address.PAGE}")


def handed_over():
    """Does http://incognito.local lead to the page?"""
    for _ in range(20):
        try:
            c = http.client.HTTPConnection(address.IP, 80, timeout=3)
            c.request("GET", "/", headers={"Host": address.NAME})
            return c.getresponse().getheader("Location") == address.PAGE
        except (OSError, http.client.HTTPException):
            time.sleep(0.5)
    return False


def apps():
    """Incognito in Applications, and this installer in Utilities, for updates and to remove it. Both are only there if the installer was the app."""
    inside = SOURCE.parent
    if inside.name != "Resources":
        return
    for new, at in ((inside / "Incognito.app", OPENER), (inside.parents[1], SETUP)):
        if new == at:
            continue
        try:
            shutil.rmtree(at, ignore_errors=True)
            run("/usr/bin/ditto", "--noqtn", new, at)
            readable(at)
        except (Stop, OSError, subprocess.SubprocessError) as e:
            print(f"   Note: {at.stem} could not be put into {at.parent}. Incognito opens at {address.PAGE}\n   {str(e)[-300:]}")


# ---------- your details and the password

def owned(path, user, mode=0o700):
    """A folder that only this user can open, with all that is in it."""
    if path.is_symlink():
        raise Stop(f"{path} points to another folder. Delete it and try again.")
    path.mkdir(exist_ok=True)
    run("/bin/chmod", "-RN", path, fine=None)
    run("/usr/sbin/chown", "-RhP", f"{user}:{user}", path)
    run("/bin/chmod", "-RP", "u=rwX,go=", path)
    path.chmod(mode)


def key(name, *who):
    """Only the system and these users can read it."""
    f = S / "keys" / name
    if not f.is_file() or len(f.read_text().strip()) < 32:
        f.write_text(secrets.token_hex(32))
    os.chown(f, 0, 0)
    f.chmod(0o600)
    run("/bin/chmod", "-N", f)
    for user in who:
        run("/bin/chmod", "+a", f"user:{user} allow read", f)


def folders(person):
    if S.is_symlink() or (S.exists() and S.stat().st_uid != 0):
        raise Stop(f"The folder {S} was not made by this installer. Look what is in it, move it away, and try again.")
    for p, mode in ((S, 0o755), (S / "keys", 0o711), (S / "switch", 0o711)):
        p.mkdir(exist_ok=True)
        os.chown(p, 0, 0)
        p.chmod(mode)
    for name, (_, _, mine, _) in SERVICES.items():
        owned(S / mine, USERS[name])
    you = pwd.getpwuid(person).pw_name
    key("check.key", USERS["Incognito"], USERS["IncognitoCheck"])
    key("lan.key", USERS["Incognito"], USERS["IncognitoLan"])
    key("notify.key", USERS["Incognito"], you)
    for name, owner in (("page", number(USERS["Incognito"])), ("person", person)):
        f = S / "switch" / name
        f.unlink(missing_ok=True)
        f.touch(0o600)
        os.chown(f, owner, 0)


def missing_password(said):
    """Your details are there, but the password was deleted because it was forgotten, and no new one came with the answers."""
    return (S / "data/me").is_dir() and not (S / "data/auth.json").is_file() and not said.get("password")


def details(said):
    """said: what you answered in the window. copy: the data of a try-out version, password: a new one."""
    data = S / "data"
    if (data / "auth.json").is_file():
        return
    if said.get("copy") and not (data / "me").is_dir():  # never older details over these
        old = Path(said["copy"])
        if not (old / "auth.json").is_file():
            raise Stop("There are no details of Incognito in the folder you chose.")
        shutil.copytree(old, data, symlinks=True, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.log", ".tmp-*"))
    else:
        os.environ["INCOGNITO_DATA"] = str(data)
        from app import auth
        try:
            auth.set_password(said.get("password") or "")
        except ValueError as e:
            raise Stop(f"The password was not accepted. {e}")
    owned(data, USERS["Incognito"])


# ---------- all of it

def install(person, said):
    try:
        _install(person, said)
    except BaseException:
        try:
            halt()
        except (Stop, OSError, subprocess.SubprocessError):
            pass
        raise


def _install(person, said):
    try:
        if person < 500 or person in {number(u) for u in USERS.values()}:
            raise KeyError
        pwd.getpwuid(person)
    except KeyError:
        raise Stop("Start the installer from your normal account.")
    base = os.path.realpath(sys.executable)
    print("2. Installing the program")
    halt()
    READY.unlink(missing_ok=True)
    program(base)
    print("3. Creating the services")
    users()
    print("4. The folders for your details")
    folders(person)
    print("5. Closing off your details")  # before anything of yours is there, and before the long downloads
    walls()
    if bad := tested():
        raise Stop("The walls do not work on this Mac, so Incognito stays off:\n   " + "\n   ".join(bad) + "\n   Does another program change the network, such as a VPN or a firewall? Turn it off for a moment and try again.")
    print("   Good: the page cannot reach the internet, and the helpers cannot see your details.")
    details(said)
    print("6. Installing the scan tools. This takes some minutes")
    scantools.install(D, base, "/usr/bin/curl")
    readable(D)
    print("7. Starting")
    start()
    apps()
    at_sign_in(person)
    nickname()
    READY.touch(0o644)
    print("Done.")


def uninstall(person, said):
    print("1. Turning Incognito off")
    halt()
    for part, j in helpers().items():
        end(j["Label"], f"gui/{person}", 10)
        (AGENTS / f"{j['Label']}.plist").unlink(missing_ok=True)
    print("2. Removing the program")
    run("/sbin/pfctl", "-q", "-a", ANCHOR, "-F", "all", fine=None)
    token = Path("/var/run/incognito-token")
    if token.is_file() and (t := token.read_text().strip()).isdigit():
        run("/sbin/pfctl", "-X", t, fine=None)  # the packet filter goes off again, unless somebody else wants it on
    for f in (token, WALL):
        f.unlink(missing_ok=True)
    nickname(False)
    for more in (("-alias", address.IP), ("inet6", address.IP6, "-alias")):
        run("/sbin/ifconfig", "lo0", *more, fine=None)
    gone = said.get("delete") is True
    for name in ("check", "lan", "keys", "switch"):
        shutil.rmtree(S / name, ignore_errors=True)
    if gone:
        print("3. Deleting your details")
        shutil.rmtree(S, ignore_errors=True)
        try:
            mine = Path(pwd.getpwuid(person).pw_dir) / "Library/Application Support/Incognito"  # which notifications you saw
            subprocess.run(["/bin/rm", "-rf", str(mine)], user=person, group=pwd.getpwuid(person).pw_gid, extra_groups=[], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
        except (KeyError, OSError, subprocess.SubprocessError):
            pass
        if S.exists():
            print(f"   Note: Some of your details could not be deleted. Delete the folder {S} yourself.")
    for name, user in USERS.items():  # the user of the page stays while your details do: another program could otherwise get its number, and with it your files
        if number(user) is not None and (gone or name != "Incognito"):
            for kind in ("Users", "Groups"):
                run("/usr/bin/dscl", ".", "-delete", f"/{kind}/{user}", fine=None)
    for p in (OPENER, SETUP, D):
        shutil.rmtree(p, ignore_errors=True)
        if p.exists():
            print(f"   Note: {p} could not be deleted. Delete it yourself.")
    print("Done.")


def main(what, person="0"):
    if what == "switch":
        return switch()
    said = json.loads(os.environ.pop("INCOGNITO_ANSWERS", "") or "{}")  # taken away at once: the programs started from here do not get it
    if what == "install" and missing_password(said):
        print("Choose a new password.")
        return NEEDS_PASSWORD
    {"install": install, "uninstall": uninstall}[what](int(person), said)


if __name__ == "__main__":
    try:
        sys.exit(main(*sys.argv[1:3]))
    except (Stop, OSError, subprocess.SubprocessError) as e:
        print(f"It did not work: {e}")
        sys.exit(1)
