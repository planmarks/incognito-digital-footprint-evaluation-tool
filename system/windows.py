"""The Windows installer, after system\\setup.ps1 asked you what it has to know and system\\install.ps1 got a Python. It does what install.sh
does on Ubuntu:

the program in C:\\Program Files\\Incognito, which only administrators can change; your details in C:\\ProgramData\\Incognito, where each
service can open only its own folder; three services with accounts of their own; rules in the Windows firewall that keep the page and the
home network check off the internet; and two small programs that start when you sign in.

The window reads what is printed here: "2. …" begins a step, "   Tool 3 of 7" says how far it is, and "   Note: …" is shown at the end.
"""
import ctypes
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
sys.dont_write_bytecode = True
from app import address  # noqa: E402
from app.service import SERVICES, reaches  # noqa: E402
from app.version import VERSION  # noqa: E402

D = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Incognito"
S = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Incognito"
SYS = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
PYTHON = "3.12"
TITLES = {"Incognito": ("Incognito", "The page, your details and results. It can only talk to this computer."),
          "IncognitoCheck": ("Incognito online checks", "Asks the internet for Incognito. It cannot open your details."),
          "IncognitoLan": ("Incognito home network check", "Looks at the home network for Incognito. It has no internet and cannot open your details.")}
TOOLS = {"sherlock": [["sherlock-project==0.16.2"]], "maigret": [["maigret==0.6.7"]],
         # GHunt without its own list of parts, then our list: the same, but with a newer Pillow that does not need building
         "ghunt": [["--no-deps", "ghunt==2.3.4"], ["-r", str(SOURCE / "system/ghunt-requirements.txt")]],
         "user-scanner": [["user-scanner==1.5.2.8"]], "holehe": [["holehe==1.61"]],
         # exactly this version of theHarvester (4.11.1), from its own project page; it is not on PyPI
         "theHarvester": [["https://github.com/laramies/theHarvester/archive/fd832dee7936458a4f6e2029bf37ba6797228676.tar.gz"]]}
SPIDERFOOT = "0f815a203afebf05c98b605dba5cf0475a0ee5fd"
FULL, CHANGE, READ = "FA", "0x1301bf", "FR"


class Stop(Exception):
    """The installation cannot go on. The text says why."""


def run(*cmd, env=None, fine=(0,), quiet=True, seconds=1800):
    p = subprocess.run([str(c) for c in cmd], capture_output=quiet, text=True, encoding="utf-8", errors="replace", env=env, timeout=seconds, stdin=subprocess.DEVNULL if quiet else None)
    if fine and p.returncode not in fine:
        raise Stop(f"{Path(str(cmd[0])).name} {' '.join(map(str, cmd[1:3]))}: {((p.stderr or '') + (p.stdout or '')).strip()[-600:] or p.returncode}")
    return p


def shell(script, **words):
    """A piece of PowerShell. Words travel beside it, never in it."""
    return run(SYS / "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; " + script,
               env={**os.environ, **{k.upper(): str(v) for k, v in words.items()}})


# ---------- who may open what

def sid(service):
    """The account that Windows makes for a service of this name."""
    h = hashlib.sha1(service.upper().encode("utf-16-le")).digest()
    return "S-1-5-80-" + "-".join(str(int.from_bytes(h[i:i + 4], "little")) for i in range(0, 20, 4))


def seal(path, *who):
    """Only the system, administrators and those named can open it: [(sid, rights)]. What was allowed before counts no more."""
    api, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32")
    flags = "OICI" if Path(path).is_dir() else ""
    text = "D:P" + "".join(f"(A;{flags};{rights};;;{one})" for one, rights in (("SY", FULL), ("BA", FULL), *who))
    p, acl, there, usual = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int(), ctypes.c_int()
    if not api.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, ctypes.byref(p), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not api.GetSecurityDescriptorDacl(p, ctypes.byref(there), ctypes.byref(acl), ctypes.byref(usual)):
            raise ctypes.WinError(ctypes.get_last_error())
        code = api.SetNamedSecurityInfoW(ctypes.c_wchar_p(str(path)), 1, 0x80000004, None, None, acl, None)  # files, DACL and closed to what is above
        if code:
            raise ctypes.WinError(code)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(p)


def folder(path, *who):
    """A sealed folder. All that is in it takes over its rules."""
    path.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(path):
        for p in (Path(root, n) for n in dirs + files):
            if p.is_symlink() or p.is_junction():  # giving out rights through it would change files somewhere else
                raise Stop(f"{p} points to another folder. Delete it and try again.")
    seal(path, *who)
    if any(path.iterdir()):
        run(SYS / "icacls.exe", str(path) + r"\*", "/reset", "/T", "/C", "/Q")


def ours(path):
    """Anybody may make folders in C:\\ProgramData. One that was not made by an administrator is not used."""
    p = shell("(Get-Acl -LiteralPath $env:WHERE).GetOwner([Security.Principal.SecurityIdentifier]).Value; [int](Get-Item -Force -LiteralPath $env:WHERE).Attributes", where=path).stdout.split()
    return p[0] in ("S-1-5-32-544", "S-1-5-18") and not int(p[1]) & 0x400


# ---------- the program

def uv(*args, **env):
    return run(os.environ["INCOGNITO_UV"], "--quiet", *args, env={**os.environ, **env})


def python_of(venv):
    return venv / "Scripts" / "python.exe"


def tool(d, name, base):
    """One scan program in a folder of its own, so their parts do not clash. -> what went wrong"""
    home = d / "osint" / name
    try:
        if not python_of(home).is_file():
            uv("venv", "--clear", "--python", base, home)
        for parts in TOOLS[name]:
            uv("pip", "install", "--python", python_of(home), *parts)
        return ""
    except (Stop, OSError, subprocess.SubprocessError) as e:
        return str(e)


def spiderfoot(d):
    """SpiderFoot (its master branch of 05/11/2023) does not run on new Pythons, so it gets a Python 3.11 of its own."""
    home = d / "osint/spiderfoot"
    version = home / "version"
    if version.is_file() and version.read_text() == SPIDERFOOT:
        return ""
    try:
        shutil.rmtree(home, ignore_errors=True)
        (home / "app").mkdir(parents=True)
        with urllib.request.urlopen(f"https://codeload.github.com/smicallef/spiderfoot/tar.gz/{SPIDERFOOT}", timeout=120) as r, tarfile.open(fileobj=io.BytesIO(r.read(100_000_000))) as t:
            for m in t.getmembers():
                m.name = m.name.partition("/")[2]
                if m.name:
                    t.extract(m, home / "app", filter="data")
        uv("python", "install", "--no-bin", "3.11")
        uv("venv", "--clear", "--managed-python", "--python", "3.11", home / "venv")
        uv("pip", "install", "--python", python_of(home / "venv"), "-r", SOURCE / "system/spiderfoot-requirements.txt")
        temp = home / "try"
        run(python_of(home / "venv"), home / "app/sf.py", "-V", env={**os.environ, "HOME": str(temp), "SPIDERFOOT_DATA": str(temp), "SPIDERFOOT_CACHE": str(temp / "cache"), "SPIDERFOOT_LOGS": str(temp / "logs")})
        shutil.rmtree(temp, ignore_errors=True)
        version.write_text(SPIDERFOOT)
        return ""
    except (Stop, OSError, tarfile.TarError, subprocess.SubprocessError) as e:
        shutil.rmtree(home, ignore_errors=True)
        return str(e)


def readable(d):
    run(SYS / "icacls.exe", str(d) + r"\*", "/reset", "/T", "/C", "/Q")  # everybody may read the program, only administrators change it


def program(d, base):
    """Incognito itself, under C:\\Program Files\\Incognito: enough to check the walls. base: the Python for it."""
    for name in ("app", "private", "system"):
        shutil.rmtree(d / name, ignore_errors=True)
        if (d / name).exists():
            raise Stop(f"{d / name} is in use. Restart the computer and try again.")
        shutil.copytree(SOURCE / name, d / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("requirements.txt", "install-windows.cmd", "LICENSE"):
        shutil.copyfile(SOURCE / name, d / name)
    if not python_of(d / "venv").is_file():
        uv("venv", "--clear", "--python", base, d / "venv")
    uv("pip", "install", "--python", python_of(d / "venv"), "-r", d / "requirements.txt")
    run(python_of(d / "venv"), "-m", "compileall", "-q", d / "app", d / "private", fine=None)
    readable(d)


def tools(d, base):
    """The scan programs and the list of makers: the long part."""
    names = [*TOOLS, "SpiderFoot"]
    with ThreadPoolExecutor(4) as pool:
        jobs = dict(zip([pool.submit(tool, d, n, base) for n in TOOLS] + [pool.submit(spiderfoot, d)], names))
        for i, j in enumerate(as_completed(jobs), 1):
            print(f"   Tool {i} of {len(jobs)}")
            if why := j.result():
                print(f"   Note: {jobs[j]} could not be installed. Incognito works without it; run the installer again later.\n   {why[-300:]}")
    # work out which Sherlock sites Maigret already covers, so a scan that runs both does not check the same site twice
    try:
        run(python_of(d / "venv"), "-c", "import sys; sys.path.insert(0, sys.argv[1]); from app import toolmap; sys.exit(toolmap.main(sys.argv[2]))", d, d / "osint")
    except Stop:
        print("   Note: could not work out the Sherlock/Maigret overlap; both will run in full.")
    new = d / "oui.new"
    try:  # who makes which network card. The site does not answer Python, but it does answer Windows' own curl
        run(SYS / "curl.exe", "-fsSL", "--max-time", "120", "-o", new, "https://standards-oui.ieee.org/oui/oui.txt")
        if new.read_bytes().count(b"(hex)") > 10_000:
            new.replace(d / "oui.txt")
    except (Stop, OSError, subprocess.SubprocessError):
        pass
    new.unlink(missing_ok=True)
    if not (d / "oui.txt").is_file():
        print("   Note: the list of makers could not be downloaded, so the home network check cannot name the makers of network cards.")
    readable(d)


# ---------- services and walls

def service(name, *words, fine=(0,)):
    return run(SYS / "sc.exe", *words[:1], name, *words[1:], fine=fine)


def there(name):
    return service(name, "query", fine=None).returncode == 0


def state_of(text):
    """1 stopped, 4 running. By its place, as the words are in the language of the computer: the kind of service comes first, then its state."""
    n = re.findall(r":\s+([0-9a-f]+)\s", text)
    return int(n[1], 16) if len(n) > 1 else 0


def wait(name, state, seconds=40):
    for _ in range(seconds * 2):
        if state_of(service(name, "query", fine=None).stdout) == state:
            return True
        time.sleep(0.5)
    return False


def halt():
    """Stops everything of Incognito that runs, so its files can be changed."""
    shell("Get-ScheduledTask -TaskPath '\\Incognito\\' -ErrorAction SilentlyContinue | Stop-ScheduledTask; exit 0")
    for name in SERVICES:
        if there(name):
            service(name, "stop", fine=None)
    for name in SERVICES:
        if there(name) and not wait(name, 1):
            raise Stop(f"The service {name} does not stop. Restart the computer and try again.")
    for _, port, _, _ in SERVICES.values():
        if reaches("127.0.0.1", port):
            raise Stop(f"Another program uses port {port}. If the try-out version of Incognito is open, close its window and try again.")


def off():
    """Nothing of Incognito starts any more, until the installer has done all of its work."""
    for name in SERVICES:
        if there(name):
            service(name, "config", "start=", "disabled", fine=None)
    halt()


def rights(person):
    """Who may do what with the services: as usual, but the person who installed them and the page itself may also turn them off and on."""
    usual = "(A;;CCLCSWRPWPDTLOCRRC;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)"
    for name in SERVICES:
        service(name, "sdset", "D:" + usual + "".join(f"(A;;CCLCSWRPWPLOCRRC;;;{who})" for who in (person, sid("Incognito"))))


def services(base):
    """They start by themselves only after the walls were checked."""
    for name in SERVICES:
        title, about = TITLES[name]
        how = ["binPath=", f'"{base}" -I "{D / "app/service.py"}" {name}', "start=", "demand", "depend=", "mpssvc", "obj=", "NT SERVICE\\" + name, "DisplayName=", title]  # mpssvc: not before the Windows firewall, which is their wall
        service(name, "config" if there(name) else "create", *how)
        service(name, "description", about)
        service(name, "sidtype", "unrestricted")
        service(name, "failure", "reset=", "86400", "actions=", "restart/5000/restart/5000/restart/60000")
        service(name, "failureflag", "1")


# all addresses, but not this computer (127...) and for the home network check not the home networks and the two group addresses where devices say their names
NOT_HERE = "1.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255,::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"
NOT_HOME = ("1.0.0.0-9.255.255.255,11.0.0.0-126.255.255.255,128.0.0.0-172.15.255.255,172.32.0.0-192.167.255.255,192.169.0.0-224.0.0.250,"
            "224.0.0.252-239.255.255.249,239.255.255.251-255.255.255.255,::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff")


def firewall():
    shell("""Get-NetFirewallRule -Group 'Incognito' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
      $all = @{ Group = 'Incognito'; Profile = 'Any'; Enabled = 'True' }
      $null = New-NetFirewallRule @all -DisplayName 'Incognito: the page stays on this computer' -Direction Outbound -Action Block -Service Incognito -RemoteAddress ($env:NOT_HERE -split ',')
      $null = New-NetFirewallRule @all -DisplayName 'Incognito: the home network check stays at home' -Direction Outbound -Action Block -Service IncognitoLan -RemoteAddress ($env:NOT_HOME -split ',')
      $null = New-NetFirewallRule @all -DisplayName 'Incognito: devices at home may answer' -Direction Inbound -Action Allow -Protocol UDP -Service IncognitoLan -RemoteAddress LocalSubnet""",
          not_here=NOT_HERE, not_home=NOT_HOME)


def at_sign_in(person, base):
    """The notifications and the helper for Claude run in your own session, with no more rights than you have."""
    shell("""$who = (New-Object Security.Principal.SecurityIdentifier $env:PERSON).Translate([Security.Principal.NTAccount]).Value
      $p = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
      $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval ([TimeSpan]::FromMinutes(1)) -MultipleInstances IgnoreNew
      foreach ($x in @(@('Notifications', 'notifier.py'), @('Claude', 'claude.py'))) {
        $a = New-ScheduledTaskAction -Execute $env:PYTHONW -Argument ('-I "' + (Join-Path $env:PROGRAM $x[1]) + '"')
        $null = Register-ScheduledTask -Force -TaskPath '\\Incognito\\' -TaskName $x[0] -Action $a -Principal $p -Settings $s -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $who)
      }
      $t = New-Object -ComObject Schedule.Service; $t.Connect()  # you may start them again after you turned Incognito off
      foreach ($x in $t.GetFolder('\\Incognito').GetTasks(1)) { $x.SetSecurityDescriptor('D:(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;' + $env:PERSON + ')', 0) }
      $k = 'HKLM:\\SOFTWARE\\Classes\\AppUserModelId\\Incognito'
      $null = New-Item -Force $k; $null = New-ItemProperty -Force $k -Name DisplayName -Value 'Incognito'""", person=person, pythonw=Path(base).with_name("pythonw.exe"), program=D / "app")


HOSTS = SYS / "drivers/etc/hosts"
OURS = f"{address.IP} {address.NAME} # Incognito"


def nickname(on=True):
    """The name incognito.local in the hosts file of this computer, or out of it. The installation goes on without it."""
    try:
        was = HOSTS.read_bytes() if HOSTS.is_file() else b""
        now = was.decode("latin-1")  # every byte comes back as it was
        if on and not re.search(rf"^[^#\r\n]*\s{re.escape(address.NAME)}(?=\s|#|$)", now, re.M):
            now += ("\r\n" if now and not now.endswith("\n") else "") + OURS + "\r\n"
        if not on:
            now = re.sub(rf"^{re.escape(OURS)}[ \t]*(\r?\n|\Z)", "", now, flags=re.M)
        if (new := now.encode("latin-1")) != was:
            with open(HOSTS, "r+b" if HOSTS.is_file() else "wb") as f:  # in place: it keeps its rights
                f.write(new)
                f.truncate()
    except OSError:
        print(f"   Note: The name {address.NAME} could not be {'set up' if on else 'removed from the file ' + str(HOSTS)}. Another program may protect that file." + (f" Incognito opens at {address.PAGE}" if on else ""))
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


LINKS = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs"


def menu(base):
    """In the Start menu, and in the list of installed programs."""
    (LINKS / "Incognito.url").unlink(missing_ok=True)  # from an older version
    shell("""$s = New-Object -ComObject WScript.Shell
      foreach ($x in @(@('Incognito', 'open', 'Opens Incognito, and turns it on if it is off'), @('Shut down Incognito', 'stop', 'Turns Incognito off'))) {
        $l = $s.CreateShortcut((Join-Path $env:LINKS ($x[0] + '.lnk')))
        $l.TargetPath = $env:PYTHONW; $l.Arguments = '-I "' + $env:PROGRAM + '\\app\\desk.py" ' + $x[1]; $l.WorkingDirectory = $env:PROGRAM
        $l.IconLocation = $env:PROGRAM + '\\system\\incognito.ico'; $l.Description = $x[2]; $l.Save()
      }""", links=LINKS, pythonw=Path(base).with_name("pythonw.exe"), program=D)
    (D / "ghunt-login.cmd").unlink(missing_ok=True)  # from an older version: GHunt is signed in on the page now
    listed()


LIST = "HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Incognito"


def listed(half=False):
    """In Windows' list of installed programs, so it can be removed there. half: the installation has only begun; one that was finished before stays as it is."""
    shell("""$k = $env:LIST
      if ($env:HALF) { if (Test-Path $k) { exit 0 } }
      $null = New-Item -Force $k  # empties it too
      foreach ($x in @{ DisplayName = 'Incognito'; DisplayVersion = $env:VERSION; Publisher = 'Muru Global'; DisplayIcon = $env:PROGRAM + '\\system\\incognito.ico'; InstallLocation = $env:PROGRAM; UninstallString = '"' + $env:PROGRAM + '\\install-windows.cmd" uninstall' }.GetEnumerator()) { $null = New-ItemProperty -Force $k -Name $x.Key -Value $x.Value }
      foreach ($x in 'NoModify', 'NoRepair') { $null = New-ItemProperty -Force $k -Name $x -Value 1 -PropertyType DWord }
      if ($env:HALF) { $null = New-ItemProperty -Force $k -Name DisplayName -Value 'Incognito (installation not finished)'; $null = New-ItemProperty -Force $k -Name Unfinished -Value 1 -PropertyType DWord }""",
          program=D, list=LIST, version=VERSION, half="1" if half else "")


def walls():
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
        out = S / mine / "test.json"
        out.unlink(missing_ok=True)
        service(name, "start", "test")
        if not wait(name, 1, 60) or not out.is_file():
            raise Stop(f"The service {name} could not be tested. {last_words(name)}")
        got = json.loads(out.read_text(encoding="utf-8"))
        out.unlink()
        if got["internet"] and name != "IncognitoCheck":
            bad.append(f"{TITLES[name][0]} can reach the internet")
        if online and not got["internet"] and name == "IncognitoCheck":
            print("   Note: the online checks cannot reach the internet now. A firewall of another program may block them.")
        bad += [f"{TITLES[name][0]} can open the folder {x}" for x in ("data", "check", "lan") if got[x] and x != mine]
        if not got[mine] or got["keys"] != may[name]:
            bad.append(f"{TITLES[name][0]} has the wrong keys or cannot open its own folder")
    return bad


def other_firewall():
    """The programs that told Windows that they are its firewall now: then our rules are kept but not followed. Windows still says that its own is on."""
    try:
        return shell("(@((New-Object -ComObject HNetCfg.FwProducts) | Where-Object { $_.RuleCategories -contains 2 } | ForEach-Object { $_.DisplayName }) | Select-Object -Unique) -join ', '").stdout.strip()
    except (Stop, OSError, subprocess.SubprocessError):
        return ""


def last_words(name):
    try:
        return (S / SERVICES[name][2] / "service.log").read_text(encoding="utf-8", errors="replace")[-1500:]
    except OSError:
        return ""


# ---------- your details and the password

def bring_from(source):
    """Copies the data of the try-out version (start.py). It keeps everything it has."""
    old = Path(source)
    old = old if (old / "auth.json").is_file() else old / "data"
    if not (old / "auth.json").is_file():
        return False
    shutil.copytree(old, S / "data", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.log", ".tmp-*"))
    return True


def details(said):
    """said: what you answered in the window. copy: the folder of a try-out version, password: a new one."""
    if (S / "data/auth.json").is_file():
        return
    if said.get("copy") and not (S / "data/me").is_dir():  # with details, only the password was removed because it was forgotten: never copy older ones over these
        if not bring_from(said["copy"]):
            raise Stop("There are no details of Incognito in the folder you chose.")
        return
    os.environ["INCOGNITO_DATA"] = str(S / "data")
    from app import auth
    try:
        auth.set_password(said.get("password") or "")
    except ValueError as e:
        raise Stop(f"The password was not accepted. {e}")


def key(name, *who):
    f = S / "keys" / name
    if not f.is_file() or len(f.read_text().strip()) < 32:
        f.write_text(secrets.token_hex(32))
    seal(f, *((x, READ) for x in who))


# ---------- all of it

def install(person, said):
    try:
        _install(person, said)
    except BaseException:
        try:
            off()
        except (Stop, OSError, subprocess.SubprocessError):
            pass
        raise


def _install(person, said):
    if not re.fullmatch(r"S-1-5-21-[\d-]+|S-1-12-1-[\d-]+", person):
        raise Stop("Start the installer from your normal account.")
    base = sys.executable
    print("2. Installing the program")
    halt()
    D.mkdir(exist_ok=True)
    program(D, base)
    listed(half=True)
    print("3. Creating the services")
    services(base)
    rights(person)
    print("4. The folders for your details")
    if S.exists() and not ours(S):
        raise Stop(f"The folder {S} was not made by this installer. Look what is in it, move it away, and try again.")
    S.mkdir(exist_ok=True)
    run(SYS / "icacls.exe", S, "/setowner", "*S-1-5-32-544", "/Q")
    seal(S)
    for name, (_, _, mine, _) in SERVICES.items():
        folder(S / mine, (sid(name), CHANGE))
    (S / "keys").mkdir(exist_ok=True)
    seal(S / "keys")
    key("check.key", sid("Incognito"), sid("IncognitoCheck"))
    key("lan.key", sid("Incognito"), sid("IncognitoLan"))
    key("notify.key", sid("Incognito"), person)
    print("5. Closing off your details")  # before anything of yours is there, and before the long downloads
    firewall()
    if bad := walls():
        other = other_firewall()
        raise Stop("The walls do not work on this computer, so Incognito stays off:\n   " + "\n   ".join(bad) + "\n   " + (
            f"Another program has taken over from the Windows firewall: {other}. Turn off its firewall (its virus protection can stay on), then try again." if other
            else "Is the Windows firewall switched off, or replaced by another program?"))
    print("   Good: the page cannot reach the internet, and the helpers cannot see your details.")
    details(said)
    folder(S / "data", (sid("Incognito"), CHANGE))  # what was copied takes over the rules too
    print("6. Installing the scan tools. This takes some minutes")
    tools(D, base)
    print("7. Starting")
    for name in SERVICES:
        service(name, "config", "start=", "auto")
        service(name, "start")
    for name in SERVICES:
        if not wait(name, 4, 60):
            raise Stop(f"{name} did not start. Send this output:\n{last_words(name)}")
    at_sign_in(person, base)
    nickname()
    menu(base)
    shell("Get-ScheduledTask -TaskPath '\\Incognito\\' | Start-ScheduledTask")
    print("Done.")


def uninstall(_, said):
    print("1. Turning Incognito off")
    halt()
    print("2. Removing the program")
    for name in SERVICES:
        if there(name):
            service(name, "delete")
    shell("""Get-NetFirewallRule -Group 'Incognito' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
      Get-ScheduledTask -TaskPath '\\Incognito\\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
      try { $t = New-Object -ComObject Schedule.Service; $t.Connect(); $t.GetFolder('\\').DeleteFolder('Incognito', 0) } catch { }
      Remove-Item -Recurse -ErrorAction SilentlyContinue 'HKLM:\\SOFTWARE\\Classes\\AppUserModelId\\Incognito', 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Incognito'; exit 0""")
    nickname(False)
    for name in ("Incognito.url", "Incognito.lnk", "Shut down Incognito.lnk"):
        (LINKS / name).unlink(missing_ok=True)
    os.chdir(SYS)
    shutil.rmtree(D, ignore_errors=True)
    if D.exists():
        print(f"   Note: Some files are still in use. Delete the folder {D} after a restart.")
    if said.get("delete") is True:
        print("3. Deleting your details")
        shutil.rmtree(S, ignore_errors=True)
        if S.exists():
            print(f"   Note: Some of your details could not be deleted. Delete the folder {S} yourself.")
    print("Done.")


if __name__ == "__main__":
    try:
        answers = json.loads(os.environ.pop("INCOGNITO_ANSWERS", "") or "{}")  # taken away at once: the programs started from here do not get it
        {"install": install, "uninstall": uninstall}[sys.argv[1]](sys.argv[2], answers)
    except (Stop, OSError, subprocess.SubprocessError) as e:
        print(f"It did not work: {e}")
        sys.exit(1)
