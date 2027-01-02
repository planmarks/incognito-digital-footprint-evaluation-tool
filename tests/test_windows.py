"""Incognito on Windows: the same work, asked of Windows. What needs Windows itself is skipped elsewhere."""
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_private import c  # noqa: F401

from app import address, auth, check, claude, lan, notifier, service, win
from private import incognito as inc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "system"))
import windows  # noqa: E402

if os.name == "nt":
    from app import desk
only = pytest.mark.skipif(os.name != "nt", reason="needs Windows")


def ie(kind, body):
    return bytes([kind, len(body)]) + body


def rsn(*how):
    return ie(48, b"\x01\x00\x00\x0f\xac\x04\x01\x00\x00\x0f\xac\x04" + bytes([len(how), 0]) + b"".join(b"\x00\x0f\xac" + bytes([h]) for h in how))


@pytest.mark.parametrize("info, closed, says", [
    (rsn(2), True, "WPA2"), (rsn(8), True, "WPA3"), (rsn(2, 8), True, "WPA2 WPA3"), (rsn(18), True, "OWE"), (rsn(1), True, "WPA2 802.1X"), (b"", True, "WEP"), (b"", False, ""),
    (ie(0, b"Home") + ie(221, b"\x00\x50\xf2\x01\x01\x00") + rsn(2), True, "WPA1 WPA2"), (ie(221, b"\x00\x50\xf2\x02\x01\x01"), False, ""), (rsn(2)[:9], True, "WEP")])
def test_wifi_protection_in_the_words_the_page_knows(info, closed, says):
    assert win.protection(info, closed) == says


def test_home_network(monkeypatch):
    net = lambda a, g, n: ("5", a, g, ipaddress.ip_network(n))  # noqa: E731
    monkeypatch.setattr(lan, "WIN", True)
    monkeypatch.setattr(lan, "win", win, raising=False)
    monkeypatch.setattr(win, "networks", lambda: [net("100.64.0.2", "100.64.0.1", "100.64.0.0/16"), net("10.1.2.3", "10.0.0.1", "10.0.0.0/8")])
    assert lan.network() == {"card": "5", "ip": "10.1.2.3", "gateway": "10.0.0.1", "range": ipaddress.ip_network("10.1.2.0/24")}  # a public one is no home; a very large one is cut
    monkeypatch.setattr(win, "networks", list)
    with pytest.raises(lan.HTTPException, match="409"):
        lan.network()


@only
def test_windows_answers():
    assert isinstance(win.networks(), list) and isinstance(win.neighbours("0"), dict) and win.mac("0") == "" and isinstance(win.wifi(), dict)
    assert win._table(win.ctypes.windll.iphlpapi.GetAdaptersInfo) is not None
    assert win.ctypes.sizeof(win._Seen) == 360


@only
def test_awake_while_a_scan_runs():
    inc._hold_awake()
    held = inc._awake["proc"]
    inc._hold_awake()
    assert held.poll() is None and inc._awake["proc"] is held  # one at a time
    inc._release_awake()
    assert held.poll() == 0 and inc._awake["proc"] is None


@only
def test_a_scan_program_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(check, "OSINT", tmp_path)
    exe = tmp_path / "holehe/Scripts/holehe.exe"
    exe.parent.mkdir(parents=True)
    assert check._bin("holehe") is None
    exe.write_text("")
    assert check._bin("holehe") == exe and check._python(exe).name == "python.exe" and check._name([exe]) == "holehe"
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", "secret")
    code, said = check._run([sys.executable, "-c", "import os, socket, pathlib; print(pathlib.Path.home(), os.environ.get('INCOGNITO_CHECK_KEY'), 'õ'); socket.socket()"], tmp_path, 30)
    assert code == 0 and said.split() == [str(tmp_path), "None", "õ"]  # its home is the helper's, it gets no key, and the network works


@only
def test_stopping_ends_all_of_it(tmp_path):
    out = tmp_path / "child.txt"
    child = f"import time; time.sleep(3); open({str(out)!r}, 'w').write('still here')"
    p = subprocess.Popen([sys.executable, "-c", f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(30)"])
    time.sleep(1.2)
    win.end(p)
    p.wait(10)
    time.sleep(2.5)
    assert not out.exists()


def test_notification(monkeypatch):
    ran = []
    monkeypatch.setattr(notifier.subprocess, "run", lambda cmd, **k: ran.append((cmd, k["env"])) or subprocess.CompletedProcess(cmd, 0))
    monkeypatch.setattr(notifier, "WIN", True)
    monkeypatch.setattr(notifier, "MAC", False)
    notifier.show("'; calc; <b>", 'x" onclick="', "http://localhost:8091/")
    [(cmd, env)] = ran
    assert not any("calc" in x for x in cmd) and "&#x27;; calc; &lt;b&gt;" in env["INCOGNITO_TOAST"] and 'onclick="' not in env["INCOGNITO_TOAST"] and 'launch="http://localhost:8091/"' in env["INCOGNITO_TOAST"]


def test_claude_talks_to_a_python_that_can_talk(monkeypatch, tmp_path):
    monkeypatch.setattr(claude.sys, "executable", r"C:\Program Files\Incognito\python\pythonw.exe")
    claude.command("claude", {"key": "k", "tools": [], "system": ""}, tmp_path)
    assert json.loads((tmp_path / "tools.json").read_text())["mcpServers"]["incognito"]["command"].endswith("python.exe")


def test_you_are_told_when_the_wall_is_gone(monkeypatch):
    from private import log, notify
    told, noted, now = [], [], {"open": False}
    monkeypatch.setattr(service, "reaches", lambda ip, port=80: now["open"])
    monkeypatch.setattr(service, "finds", lambda: now["open"])
    monkeypatch.setattr(notify, "record", lambda key, *a, **k: told.append(key))
    monkeypatch.setattr(log, "add", lambda kind, text, bad=False: noted.append(bad))
    before = service.look(None)
    assert before is False and told == [] and noted == [False]
    now["open"] = True
    before = service.look(service.look(before))
    assert before is True and len(set(told)) == 1 and noted == [False, True]  # once a day under the bell, and one line in the log
    now["open"] = False
    assert service.look(before) is False and noted == [False, True, False]


# ---------- the installer

def test_service_accounts():
    assert windows.sid("TrustedInstaller") == "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"  # as Windows itself says
    assert len({windows.sid(n) for n in service.SERVICES}) == 3


def test_the_blocked_addresses():
    def blocked(ip, text):
        ip = ipaddress.ip_address(ip)
        ranges = [tuple(map(ipaddress.ip_address, r.split("-"))) for r in text.split(",")]
        return any(a.version == ip.version and a <= ip <= b for a, b in ranges)
    for out in ("1.1.1.1", "8.8.8.8", "93.184.216.34", "172.15.0.1", "172.32.0.1", "192.169.0.1", "223.255.255.255", "2606:4700::1111", "255.255.255.255"):
        assert blocked(out, windows.NOT_HERE) and blocked(out, windows.NOT_HOME)
    for here in ("127.0.0.1", "::1"):
        assert not blocked(here, windows.NOT_HERE) and not blocked(here, windows.NOT_HOME)
    for home in ("10.0.0.1", "10.255.255.255", "172.16.0.1", "172.31.255.255", "192.168.1.1", "224.0.0.251", "239.255.255.250"):
        assert not blocked(home, windows.NOT_HOME) and blocked(home, windows.NOT_HERE)


def test_the_same_versions_as_on_ubuntu():
    sh = (windows.SOURCE / "install.sh").read_text(encoding="utf-8")
    for parts in windows.scantools.TOOLS.values():
        for x in (p for row in parts for p in row if "==" in p or p.startswith("https:")):
            assert x in sh, x
    assert windows.scantools.SPIDERFOOT in sh and "uv==0.14.0" in sh and "download/0.14.0/" in (windows.SOURCE / "system/install.ps1").read_text(encoding="utf-8")


@only
def test_sealed_folders(tmp_path):
    me = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout.split('"')[3]
    d = tmp_path / "data"
    (d / "me").mkdir(parents=True)
    (d / "me/x").write_text("x")
    windows.folder(d, (me, windows.CHANGE), (windows.sid("IncognitoNotThere"), windows.READ))
    for p in (d, d / "me/x"):
        said = subprocess.run(["icacls", str(p)], capture_output=True, text=True).stdout
        assert len(re.findall(r":(?:\([A-Z]+\))+", said)) == 4 and windows.sid("IncognitoNotThere") in said  # the system, administrators and the two named, nobody else
    (d / "me/x").write_text("y")


def test_data_of_the_try_out_version(monkeypatch, tmp_path):
    monkeypatch.setattr(windows, "S", tmp_path / "new")
    old = tmp_path / "old"
    assert not windows.bring_from(old)
    (old / "data/me").mkdir(parents=True)
    (old / "data/auth.json").write_text("{}")
    (old / "data/me/.incognito.json").write_text("mine")
    assert windows.bring_from(old) and (tmp_path / "new/data/me/.incognito.json").read_text() == "mine" and (old / "data/auth.json").exists()


def test_a_forgotten_password_keeps_the_details(monkeypatch, tmp_path):
    monkeypatch.setattr(windows, "S", tmp_path / "new")
    monkeypatch.setattr(windows, "SOURCE", tmp_path / "old")
    for d in ("new/data/me", "old/data/me"):
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / ".incognito.json").write_text(d)
    (tmp_path / "old/data/auth.json").write_text("{}")
    asked = []
    monkeypatch.setattr(auth, "set_password", asked.append)
    windows.details({"copy": str(tmp_path / "old"), "password": "a new password"})
    assert asked == ["a new password"] and (tmp_path / "new/data/me/.incognito.json").read_text() == "new/data/me"


@only
def test_stopping_when_nothing_is_installed(monkeypatch):
    monkeypatch.setattr(windows, "SERVICES", {"IncognitoNotThere": ("", 1, "x", {})})
    windows.halt()  # the first step on every new computer
    monkeypatch.setattr(windows, "reaches", lambda ip, port: True)
    with pytest.raises(windows.Stop, match="Another program uses port 1"):
        windows.halt()


def test_state_of_a_service_in_any_language():
    said = "\nSERVICE_NAME: Incognito\n        TYPE               : 10  WIN32_OWN_PROCESS\n        STATE              : {}\n                                (STOPPABLE)\n        WIN32_EXIT_CODE    : 1066  (0x42a)\n        SERVICE_EXIT_CODE  : 1  (0x1)\n"
    assert windows.state_of(said.format("2  START_PENDING")) == 2  # not the 1 of its last end
    assert windows.state_of(said.format("4  RUNNING")) == 4 and windows.state_of("[SC] EnumQueryServicesStatus:OpenService 1060:\n") == 0


@only
def test_the_firewall_understands_the_addresses():
    ps = "$r = New-Object -ComObject HNetCfg.FWRule; $r.RemoteAddresses = $env:X; $r.RemoteAddresses"
    for text in (windows.NOT_HERE, windows.NOT_HOME):
        got = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "X": text}, capture_output=True, text=True)
        assert got.returncode == 0 and not got.stderr and len(got.stdout.strip().split(",")) == len(text.split(",")), got.stderr + got.stdout


@only
def test_no_rights_through_a_link(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "other").mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "data/x"), str(tmp_path / "other")], capture_output=True, check=True)
    with pytest.raises(windows.Stop, match="points to another"):
        windows.folder(tmp_path / "data")


def test_nothing_starts_when_a_wall_is_missing(monkeypatch):
    did = []
    for name in ("halt", "program", "listed", "services", "seal", "folder", "key", "details", "firewall", "rights", "tools", "at_sign_in", "nickname", "menu"):
        monkeypatch.setattr(windows, name, lambda *a, name=name, **k: did.append(name))
    monkeypatch.setattr(windows, "D", Path(os.devnull).parent / "x")
    monkeypatch.setattr(windows, "S", Path(os.devnull).parent / "x")
    monkeypatch.setattr(Path, "mkdir", lambda *a, **k: None)
    monkeypatch.setattr(windows, "there", lambda n: True)
    monkeypatch.setattr(windows, "service", lambda *a, **k: did.append(a))
    monkeypatch.setattr(windows, "run", lambda *a, **k: None)
    monkeypatch.setattr(windows, "walls", lambda: ["Incognito can reach the internet"])
    monkeypatch.setattr(windows, "other_firewall", lambda: "Some Antivirus")
    with pytest.raises(windows.Stop, match=r"(?s)walls do not work.*firewall: Some Antivirus\. Turn off its firewall"):
        windows.install("S-1-5-21-1-2-3-1001", {"copy": "x"})
    assert "listed" in did and not {"details", "tools", "menu"} & {x for x in did if isinstance(x, str)}  # nothing of yours was copied, nothing big was downloaded, and it can be removed
    monkeypatch.setattr(windows, "other_firewall", lambda: "")
    with pytest.raises(windows.Stop, match="Is the Windows firewall switched off"):
        windows.install("S-1-5-21-1-2-3-1001", {})
    assert not any(isinstance(x, tuple) and x[1] == "start" for x in did) and ("Incognito", "config", "start=", "disabled") in did and "at_sign_in" not in did
    with pytest.raises(windows.Stop, match="normal account"):
        windows.install("S-1-5-18", {})


def test_the_order_of_the_installation(monkeypatch, tmp_path, capsys):
    """The steps the window shows are those that are printed, and the walls are checked before your details and the downloads."""
    did = []
    for name in ("halt", "program", "listed", "services", "seal", "folder", "key", "details", "firewall", "rights", "tools", "at_sign_in", "nickname", "menu", "service", "run", "shell"):
        monkeypatch.setattr(windows, name, lambda *a, name=name, **k: did.append(name))
    monkeypatch.setattr(windows, "D", tmp_path / "D")
    monkeypatch.setattr(windows, "S", tmp_path / "S")
    monkeypatch.setattr(windows, "wait", lambda *a: True)
    monkeypatch.setattr(windows, "walls", lambda: did.append("walls") or [])
    windows.install("S-1-5-21-1-2-3-1001", {})
    order = ["program", "listed", "services", "firewall", "walls", "details", "tools", "at_sign_in", "nickname", "menu"]
    assert [x for x in did if x in order] == order
    steps = re.findall(r"^(\d)\. ", capsys.readouterr().out, re.M)
    shown = re.search(r"\$STEPS = @\{ install = (.+)", Path(windows.__file__).with_name("setup.ps1").read_text(encoding="utf-8"))[1].count("', '") + 1
    assert steps == ["2", "3", "4", "5", "6", "7"] and shown == 7


def test_the_name_in_the_hosts_file(monkeypatch, tmp_path, capsys):
    f = tmp_path / "hosts"
    monkeypatch.setattr(windows, "HOSTS", f)
    monkeypatch.setattr(windows, "handed_over", lambda: True)
    line = b"127.0.0.91 incognito.local # Incognito\r\n"
    for was in (b"", b"# caf\xe9 \xff\r\n1.2.3.4 a.b", b"1.2.3.4 a.b\r\n", b"# 127.0.0.1 incognito.local\r\n", b"1.2.3.4 my-incognito.local incognito.localhost\r\n"):
        f.write_bytes(was)
        windows.nickname()
        with_it = f.read_bytes()
        assert with_it.startswith(was) and with_it.endswith(b"\n" + line if was else line)
        windows.nickname()
        assert f.read_bytes() == with_it  # once
        windows.nickname(False)
        assert f.read_bytes().rstrip() == was.rstrip()  # all else stays, byte for byte
    f.write_bytes(b"127.0.0.1 x incognito.local\r\n")  # you wrote it there yourself
    windows.nickname()
    windows.nickname(False)
    assert f.read_bytes() == b"127.0.0.1 x incognito.local\r\n" and capsys.readouterr().out == ""
    monkeypatch.setattr(windows, "handed_over", lambda: False)
    windows.nickname()
    assert "another program uses port 80" in capsys.readouterr().out
    monkeypatch.setattr(windows, "HOSTS", tmp_path)  # it cannot be written
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    windows.nickname()
    assert "Note: The name incognito.local could not be set up" in capsys.readouterr().out  # and the installation goes on


@only
def test_other_firewalls_and_the_list_of_programs(monkeypatch):
    assert isinstance(windows.other_firewall(), str)
    here = r"HKCU:\Software\IncognitoTest-" + str(os.getpid())
    monkeypatch.setattr(windows, "LIST", here)

    def values():
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "$k = Get-Item $env:X; $k.GetValueNames() | ForEach-Object { $_ + '=' + $k.GetValue($_) }"], env={**os.environ, "X": here}, capture_output=True, text=True).stdout
        return dict(x.split("=", 1) for x in out.splitlines())
    try:
        windows.listed(half=True)
        got = values()
        assert got["Unfinished"] == "1" and "not finished" in got["DisplayName"] and got["UninstallString"].endswith('install-windows.cmd" uninstall')
        windows.listed()
        got = values()
        assert got["DisplayName"] == "Incognito" and got["DisplayVersion"] == windows.VERSION and "Unfinished" not in got
        windows.listed(half=True)  # an update that breaks off is still an installed program
        assert values() == got
    finally:
        subprocess.run(["powershell", "-NoProfile", "-Command", "Remove-Item -Recurse $env:X"], env={**os.environ, "X": here}, capture_output=True)


def test_what_you_answered_in_the_window(monkeypatch, tmp_path):
    monkeypatch.setattr(windows, "S", tmp_path / "new")
    monkeypatch.setattr(auth.config, "STATE", tmp_path / "new/data")
    monkeypatch.setenv("INCOGNITO_DATA", "x")
    (tmp_path / "new/data").mkdir(parents=True)
    with pytest.raises(windows.Stop, match="at least 10"):
        windows.details({"password": "short"})
    with pytest.raises(windows.Stop, match="no details"):
        windows.details({"copy": str(tmp_path)})
    windows.details({"password": "päris pikk 1"})
    assert auth.login("päris pikk 1", "t") and not auth.login("paris pikk 1", "t")


@only
def test_you_may_turn_it_off_and_on(monkeypatch):
    import ctypes
    did = {}
    monkeypatch.setattr(windows, "service", lambda name, what, text: did.update({name: text}))
    windows.rights("S-1-5-21-1-2-3-1001")
    assert set(did) == set(service.SERVICES)
    for text in did.values():
        p = ctypes.c_void_p()
        assert ctypes.windll.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, ctypes.byref(p), None), text  # Windows understands it
        assert "RPWP" in next(x for x in text.split("(") if "1001" in x) and "WD" not in next(x for x in text.split("(") if "1001" in x)  # start and stop, but not change


@only
def test_the_start_menu(monkeypatch, tmp_path):
    monkeypatch.setattr(windows, "LINKS", tmp_path)
    monkeypatch.setattr(windows, "D", tmp_path / "Program Files")
    (tmp_path / "Program Files").mkdir()
    (tmp_path / "Incognito.url").write_text("old")
    real = windows.shell
    monkeypatch.setattr(windows, "shell", lambda script, **words: real(script, **words) if "WScript" in script else None)
    windows.menu(sys.executable)
    assert {p.name for p in tmp_path.iterdir()} == {"Program Files", "Incognito.lnk", "Shut down Incognito.lnk"}
    got = subprocess.run(["powershell", "-NoProfile", "-Command", "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:X); $l.TargetPath; $l.Arguments"],
                         env={**os.environ, "X": str(tmp_path / "Shut down Incognito.lnk")}, capture_output=True, text=True).stdout.splitlines()
    assert got[0].endswith("pythonw.exe") and got[1] == f'-I "{tmp_path}\\Program Files\\app\\desk.py" stop'


@only
def test_the_setup_window(tmp_path):
    """Presses the buttons of the real window, off the screen, with a script in place of the installer."""
    fake = tmp_path / "fake.ps1"
    fake.write_text("""param($What, $Person)
      [IO.File]::AppendAllText($env:TRIAL_LOG, "$What $env:INCOGNITO_ANSWERS`n")
      if ($What -eq 'uninstall') { '1. a'; '2. b'; '3. c'; exit 0 }
      '1. a'; '2. b'; '   Tool 7 of 7'; '   Note: GHunt could not be installed.'; '   because'
      if ($env:TRIAL_FAILS) { 'It did not work: No walls'; '   at all'; exit 1 }
      '7. f'; exit 0""", encoding="ascii")
    setup = Path(windows.__file__).with_name("setup.ps1")
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(setup), "-Pretend", str(fake)], capture_output=True, timeout=120, env={**os.environ, "TRIAL_LOG": str(tmp_path / "log")})
    out = r.stdout.decode("utf-8", "replace")
    assert "ERROR" not in out and not r.stderr, out + r.stderr.decode("utf-8", "replace")
    at = {x["scene"]: x for x in map(json.loads, out.splitlines())}
    assert [at[k]["can"] for k in ("empty", "short", "different", "same")] == [False, False, False, True] and at["short"]["choose"].startswith("5 more")
    assert at["installed"]["done"] == "Incognito is ready" and at["installed"]["guide"] == "Visible" and "because" in at["installed"]["notes"]
    assert at["update"]["next"] == "Update" and at["failed"]["done"] == "Incognito was not installed" and at["failed"]["notes"].startswith("No walls\nat all") and at["again"]["page"] == "Welcome"
    assert at["remove"]["next"] == "Remove" and at["delete"]["next"] == "Remove and delete" and at["removed"]["done"] == "Incognito is removed"
    assert at["new"]["left"] == "Collapsed" and at["half"]["left"] == "Visible" and at["half"]["welcome"] == "Welcome"
    assert at["tried"]["passwords"] == "Collapsed" and at["new password"]["passwords"] == "Visible" and at["new password"]["copy"] == "Collapsed"
    assert "Some Antivirus" in at["replaced"]["bad"] and at["anyway"]["page"] == "Choose" and at["new"]["bad"] == at["back"]["bad"] == ""  # a warning, not a stop
    said = [(x.split(" ", 1)[0], json.loads(x.split(" ", 1)[1])) for x in (tmp_path / "log").read_text(encoding="utf-8").splitlines()]
    assert said[0] == ("install", {"password": 'p\u00e4ris-pikk "1" & %PATH%'}) and said[1] == ("install", {}) and said[2] == ("uninstall", {"delete": True}) and set(said[3][1]) == {"copy"}


# ---------- turning it off and on

@pytest.fixture()
def fake(monkeypatch):
    """Services that do what they are told."""
    is_on, no = dict.fromkeys(service.SERVICES, (4, 0)), {}
    monkeypatch.setattr(win, "state", is_on.get)
    monkeypatch.setattr(win, "stop", lambda n: no.get(n) or is_on.update({n: (1, 0)}) or 0)
    monkeypatch.setattr(win, "start", lambda n: no.get(n) or is_on.update({n: (4, 0)}) or 0)
    return is_on, no


@only
def test_the_start_menu_turns_it_off_and_on(fake, monkeypatch):
    is_on, no = fake
    said, opened, ran = [], [], []
    monkeypatch.setattr(desk, "say", lambda text, ask=False, bad=False: said.append((text.split("\n")[0], bad)) or True)
    monkeypatch.setattr(desk.os, "startfile", opened.append)
    monkeypatch.setattr(desk.subprocess, "run", lambda c, **k: ran.append(c[-1]))
    monkeypatch.setattr(desk, "reaches", lambda ip, port: is_on["Incognito"][0] == 4)
    desk.main("open")
    assert opened == [desk.PAGE] and not ran  # it was on: only the page opens
    desk.main("stop")
    assert {s for s, _ in is_on.values()} == {1} and said == [("Shut down Incognito?", False), ("Incognito is off.", False)]
    desk.main("stop")
    assert said[-1][0].startswith("Incognito is off already") and win.shut_down()
    desk.main("open")
    assert {s for s, _ in is_on.values()} == {4} and len(opened) == 2 and ran == ["\\Incognito\\Notifications", "\\Incognito\\Claude"] and not win.shut_down()
    no["Incognito"] = 5  # somebody else at this computer
    desk.main("stop")
    assert said[-1] == ("Only the person who installed Incognito, or an administrator, can turn it on or off.", True)


@only
def test_a_crash_is_not_a_shutdown(monkeypatch):
    for state, off in (((1, 0), True), ((1, 1066), False), ((1, 1077), False), ((4, 0), False), (None, False)):  # crashed, not started yet, running, not there
        monkeypatch.setattr(win, "state", lambda n, state=state: state)
        assert win.shut_down() is off


@only
def test_the_page_turns_it_off(fake, c, monkeypatch):  # noqa: F811
    is_on, no = fake
    assert c.get("/api/power").json()["can"] is False and c.post("/api/power/off", json={}).status_code == 404  # tried without installing, or on Linux
    monkeypatch.setenv("INCOGNITO_SERVICE", "1")
    assert c.get("/api/power").json() == {"can": True, "where": "the Start menu"} and c.post("/api/power/off", json={}, headers={"Authorization": ""}).status_code == 401
    no["IncognitoLan"] = 5
    assert c.post("/api/power/off", json={}).status_code == 400 and is_on["Incognito"][0] == 4
    no.clear()
    assert c.post("/api/power/off", json={}).status_code == 200
    time.sleep(1)
    assert {s for s, _ in is_on.values()} == {1}
