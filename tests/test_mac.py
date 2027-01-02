"""The macOS part: what its programs print, the walls, the installer, and its window. Most of it is tried on every system; GitHub does the rest on real Macs."""
import ast
import ipaddress
import json
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from app import lan, mac, notifier, service
from test_incognito import c, clean  # noqa: F401

if sys.platform == "win32":  # these two are not a part of Python there, and only a Mac is asked through them
    for gone in ("grp", "pwd"):
        sys.modules.setdefault(gone, NS(getpwnam=lambda n: (_ for _ in ()).throw(KeyError(n)), getpwuid=lambda n: NS(pw_name="kim", pw_dir="/Users/kim", pw_gid=20), getpwall=lambda: [], getgrall=lambda: []))
from system import macos, scantools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
only = pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")

ROUTES = """Routing tables

Internet:
Destination        Gateway            Flags               Netif Expire
default            link#21            UCSg                utun4
default            192.168.1.1        UGScIg                en0
127                127.0.0.1          UCS                   lo0
default            10.9.0.1           UGScIg                en5
192.168.1          link#11            UCS                   en0      !
"""
CARD = """en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
	options=6460<TSO4,TSO6,CHANNEL_IO,PARTIAL_CSUM,ZEROINVERT_CSUM>
	ether a4:83:e7:0:b:1
	inet6 fe80::1c:1%en0 prefixlen 64 secured scopeid 0xb
	inet 192.168.1.23 netmask 0xffffff00 broadcast 192.168.1.255
	media: autoselect
"""
ARP = """? (192.168.1.1) at 0:1b:2:3c:4:5 on en0 ifscope [ethernet]
? (192.168.1.7) at a8:b5:7c:b2:aa:73 on en0 ifscope [ethernet]
? (192.168.1.9) at (incomplete) on en0 ifscope [ethernet]
? (192.168.1.23) at a4:83:e7:0:b:1 on en0 ifscope permanent [ethernet]
? (224.0.0.251) at 1:0:5e:0:0:fb on en0 ifscope permanent [ethernet]
? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]
"""


def wifi(**now):
    return json.dumps({"SPAirPortDataType": [{"spairport_airport_interfaces": [{"_name": "awdl0"}, {"_name": "en0", "spairport_current_network_information": now}]}]})


@pytest.fixture
def says(monkeypatch):
    told = {"netstat": ROUTES, "arp": ARP, "ifconfig": CARD, "system_profiler": wifi(_name="<redacted>", spairport_security_mode="spairport_security_mode_wpa2_personal")}
    monkeypatch.setattr(mac, "ask", lambda cmd, *a, **k: told[cmd.rpartition("/")[2]] if a[-1:] != ("en5",) else "")
    monkeypatch.setattr(lan, "WIN", False)
    monkeypatch.setattr(lan, "MAC", True)
    return told


def test_the_home_network_of_a_mac(says):
    n = lan.network()
    assert (n["card"], n["ip"], n["gateway"], str(n["range"])) == ("en0", "192.168.1.23", "192.168.1.1", "192.168.1.0/24")  # past the VPN
    assert lan.neighbours("en0") == {"192.168.1.1": "00:1b:02:3c:04:05", "192.168.1.7": "a8:b5:7c:b2:aa:73", "192.168.1.23": "a4:83:e7:00:0b:01"}  # no groups
    assert lan.own_mac("en0") == "a4:83:e7:00:0b:01"
    says["netstat"] = ""
    with pytest.raises(lan.HTTPException):
        lan.network()


def test_the_wifi_of_a_mac(says):
    assert lan.wifi() == {"name": "at home", "security": "WPA2", "bssid": "", "twins": []}  # macOS does not tell its name
    for mode, want in (("none", ""), ("wep", "WEP"), ("wpa_personal", "WPA1"), ("wpa_personal_mixed", "WPA1 WPA2"), ("wpa2_personal_mixed", "WPA1 WPA2"), ("wpa2_personal", "WPA2"), ("wpa3_personal", "WPA3"),
                       ("wpa3_transition", "WPA2 WPA3"), ("wpa2_enterprise", "WPA2 802.1X"), ("owe", "OWE"), ("something_new", None)):
        assert mac.protection("spairport_security_mode_" + mode) == want, mode
    says["system_profiler"] = wifi(_name="Kodu", spairport_security_mode="spairport_security_mode_something_new")
    assert lan.wifi() == {}  # better nothing than a wrong word
    says["system_profiler"] = '{"SPAirPortDataType": []}'
    assert lan.wifi() == {}


def test_notifications_of_a_mac(monkeypatch, tmp_path):
    ran, code = [], [0]
    monkeypatch.setattr(notifier.subprocess, "run", lambda cmd, **k: ran.append(cmd) or NS(returncode=code[0] if "notify" in cmd else 0))
    monkeypatch.setattr(notifier, "APP", tmp_path / "Incognito")
    assert notifier.banner('a "b"', "c") == 4 and ran[-1][0] == "/usr/bin/osascript" and ran[-1][-2:] == ['a "b"', "c"]  # without the app; the words are never a part of the script
    (tmp_path / "Incognito").touch()
    ran.clear()
    for code[0], more in ((0, 0), (3, 0), (4, 1)):  # shown, not wanted, not possible
        ran.clear()
        notifier.banner("a", "b")
        assert len(ran) == 1 + more and ran[0][1:] == ["notify", "a", "b"]


def test_the_walls_in_words():
    boxes = macos.sandboxes()
    for part, t in boxes.items():
        assert t.count("(") == t.count(")") and t.startswith("(version 1)\n(allow default)\n") and '(subpath "/Users")' in t and "(deny file-write*)" in t, part
        assert "(deny network-outbound)" in t or part == "check"
    assert boxes["page"].index("(deny network-outbound)") < boxes["page"].index('(allow network-outbound (remote ip "localhost:*"))')  # the last one counts
    for part, others in (("page", ("check", "lan")), ("check", ("data", "lan")), ("lan", ("data", "check"))):
        closed = re.search(r"\(deny file-read\* file-write\* (.+)\)\n", boxes[part])[1]
        assert all(f'"{macos.S / x}"'.replace("\\", "\\\\") in closed for x in others) and closed.count("Incognito") == 2
    r = macos.rules(430, 432)
    assert r.count("block return out quick") == 4 and len(re.findall(r"user 430$", r, re.M)) == 2 == len(re.findall(r"user 432$", r, re.M))
    assert set(re.search(r"const \{ (.+?) \}", r)[1].split()) >= {str(h) for h in lan.HOME}
    assert macos.ANCHOR.startswith("com.apple/")


def test_what_launchd_is_told():
    jobs = macos.jobs()
    assert {j["Label"] for j in jobs.values()} == {macos.LABEL + p for p in ("page", "check", "lan", "name", "wall", "switch")} and set(macos.RUNS) < set(jobs)
    for name, part in macos.PARTS.items():
        j = jobs[part]
        assert j["UserName"] == macos.USERS[name] and j["ProgramArguments"][:2] == ["/usr/bin/sandbox-exec", "-f"] and j["ProgramArguments"][-1] == name and j["KeepAlive"]
    for j in [*jobs.values(), *macos.helpers().values(), macos.job("Incognito", "test")]:
        assert plistlib.loads(plistlib.dumps(j)) == j
    assert len(set(macos.USERS.values())) == 3 == len(service.SERVICES)
    gone = Path(macos.__file__).read_text(encoding="utf-8").partition("def uninstall(")[2]
    assert all(x in gone for x in ("halt()", "helpers()", "nickname(False)", "ANCHOR", "-delete", "OPENER, SETUP, D"))


@pytest.fixture
def run_(monkeypatch, tmp_path):
    """The installer with everything that touches the system taken out. -> what it did, in order"""
    did = []
    for n in ("halt", "program", "users", "folders", "walls", "details", "start", "apps", "at_sign_in", "nickname", "readable"):
        monkeypatch.setattr(macos, n, lambda *a, n=n, **k: did.append(n))
    monkeypatch.setattr(macos, "tested", lambda: did.append("tested") or [])
    monkeypatch.setattr(scantools, "install", lambda *a: did.append("tools"))
    monkeypatch.setattr(macos, "READY", tmp_path / "ready")
    monkeypatch.setattr(macos, "pwd", NS(getpwnam=lambda n: NS(pw_uid=430), getpwuid=lambda n: NS(pw_name="kim")))  # whoever uses this computer
    return did


def test_the_steps(run_, capsys, monkeypatch):
    macos.install(501, {"password": "x"})
    assert run_ == ["halt", "program", "users", "folders", "walls", "tested", "details", "tools", "readable", "start", "apps", "at_sign_in", "nickname"] and macos.READY.exists()
    said = capsys.readouterr().out
    page = (ROOT / "system/setup.html").read_text(encoding="utf-8")
    steps = re.search(r"const STEPS = \{ install: \[(.+?)\]", page)[1].count('", "') + 1
    assert re.findall(r"^(\d)\. ", said, re.M) == [str(i) for i in range(2, steps + 1)] and said.endswith("Done.\n")  # install-mac.sh says the first
    assert 'echo "1. ' in (ROOT / "system/install-mac.sh").read_text(encoding="utf-8")
    monkeypatch.setattr(macos, "tested", lambda: ["Incognito can reach the internet"])
    run_.clear()
    with pytest.raises(scantools.Stop, match="(?s)walls do not work.*can reach the internet"):
        macos.install(501, {})
    assert "details" not in run_ and "start" not in run_ and run_[-1] == "halt" and not macos.READY.exists()  # nothing of yours was there
    with pytest.raises(scantools.Stop, match="normal account"):
        macos.install(0, {})


def test_a_forgotten_password_on_a_mac(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(macos, "S", tmp_path)
    (tmp_path / "data/me").mkdir(parents=True)
    monkeypatch.setenv("INCOGNITO_ANSWERS", "{}")
    assert macos.main("install", "501") == macos.NEEDS_PASSWORD and "INCOGNITO_ANSWERS" not in macos.os.environ
    assert f"c === {macos.NEEDS_PASSWORD})" in (ROOT / "system/setup.html").read_text(encoding="utf-8")


def test_details_of_a_mac(monkeypatch, tmp_path):
    monkeypatch.setattr(macos, "S", tmp_path / "new")
    monkeypatch.setattr(macos, "owned", lambda *a: None)
    monkeypatch.delenv("INCOGNITO_DATA", raising=False)
    (tmp_path / "new/data").mkdir(parents=True)
    (tmp_path / "old/me").mkdir(parents=True)
    with pytest.raises(scantools.Stop, match="no details"):
        macos.details({"copy": str(tmp_path / "old")})
    with pytest.raises(scantools.Stop, match="at least 10"):
        macos.details({"password": "short"})
    (tmp_path / "old/auth.json").write_text("mine")
    macos.details({"copy": str(tmp_path / "old")})
    assert (tmp_path / "new/data/auth.json").read_text() == "mine" and (tmp_path / "old/auth.json").exists()
    macos.details({"password": "another long one"})  # never over those that are there
    assert (tmp_path / "new/data/auth.json").read_text() == "mine"
    monkeypatch.undo()


def test_the_name_on_a_mac(monkeypatch, tmp_path, capsys):
    hosts = tmp_path / "hosts"
    was = b"##\n127.0.0.1\tlocalhost\n# caf\xe9\n::1 localhost"
    hosts.write_bytes(was)
    monkeypatch.setattr(macos, "HOSTS", hosts)
    monkeypatch.setattr(macos, "handed_over", lambda: True)
    macos.nickname()
    macos.nickname()
    assert hosts.read_bytes() == was + b"\n127.0.0.91 incognito.local # Incognito\nfd69:6e63:6f67::91 incognito.local # Incognito\n"
    macos.nickname(False)
    assert hosts.read_bytes() == was + b"\n"
    hosts.write_bytes(b"192.168.1.5 incognito.local\n")  # somebody else's
    macos.nickname()
    assert hosts.read_bytes() == b"192.168.1.5 incognito.local\n"


def test_the_switch(monkeypatch, tmp_path):
    on, page, person = set(macos.RUNS), tmp_path / "switch/page", tmp_path / "switch/person"
    page.parent.mkdir()
    page.write_text("")
    person.write_text("")
    for n in ("O_NOFOLLOW", "O_NONBLOCK"):
        monkeypatch.setattr(macos.os, n, getattr(macos.os, n, 0), raising=False)
    monkeypatch.setattr(macos, "S", tmp_path)
    monkeypatch.setattr(mac, "SWITCH", tmp_path / "switch")
    short = lambda label: label.removeprefix(macos.LABEL)  # noqa: E731
    monkeypatch.setattr(macos, "there", lambda label: short(label) in on)
    monkeypatch.setattr(macos, "end", lambda label: on.discard(short(label)))
    monkeypatch.setattr(macos, "begin", lambda label, f: on.add(short(label)))
    macos.switch()
    assert on == set(macos.RUNS)  # nobody asked
    mac.want("off")
    macos.switch()
    assert not on
    time.sleep(0.05)
    person.write_text("on\n")  # the app Incognito; the last word counts
    macos.switch()
    assert on == set(macos.RUNS)
    time.sleep(0.05)
    mac.want("off")
    old = time.time() - 500
    for f in (page, person):
        macos.os.utime(f, (old, old))
    macos.switch()
    assert on == set(macos.RUNS)  # from another day


def test_the_page_turns_it_off_on_a_mac(c, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("INCOGNITO_SERVICE", "1")
    from private import main
    monkeypatch.setattr(main, "sys", NS(platform="darwin"))
    monkeypatch.setattr(mac, "SWITCH", tmp_path)
    assert c.get("/api/power").json() == {"can": True, "where": "Applications"}
    assert c.post("/api/power/off", json={}).status_code == 400
    (tmp_path / "page").write_text("something longer")
    assert c.post("/api/power/off", json={}).status_code == 200
    time.sleep(1.2)
    assert (tmp_path / "page").read_text() == "off\n"


def test_the_window_and_the_app_agree():
    page, app = ((ROOT / f).read_text(encoding="utf-8") for f in ("system/setup.html", "tools/mac.swift"))
    asks = set(re.findall(r'ask\("(\w+)"', page)) | {"install", "uninstall"}
    assert asks == set(re.findall(r'"(\w+)"', " ".join(re.findall(r"^        case (.+?):", app, re.M))))
    assert set(re.findall(r'kind === "(\w+)"', page)) == set(re.findall(r'tell\("(\w+)"', app))
    about = set(re.findall(r'"(\w+)":', app.partition("return [\"version\"")[2].partition("]\n")[0])) | {"version"}
    assert set(re.findall(r"\bmac\.(\w+)", page)) <= about | {"swift"}
    sh = (ROOT / "system/install-mac.sh").read_text(encoding="utf-8")
    assert "/Library/Logs/Incognito-Setup.log" in app and "/Library/Logs/Incognito-Setup.log" in sh and 'echo "Begun $TOKEN"' in sh and 'echo "Ended $CODE $TOKEN"' in sh
    assert re.search(r'^main\(\) \{\n(?s:.+)^\}\nmain "\$@"', sh, re.M)  # it may delete itself
    assert "http://" not in page.replace("http://www.w3.org", "")


def test_the_same_tools_everywhere():
    pins = (ROOT / "requirements.txt").read_text().splitlines()
    both = [x for x in pins if x.startswith("cryptography")]
    assert len(both) == 2 and all("x86_64" in x and "darwin" in x for x in both)  # exactly one of them fits each computer
    assert "0.14.0" in (ROOT / "system/install-mac.sh").read_text(encoding="utf-8")
    for f in ("system/macos.py", "system/scantools.py", "app/mac.py", "app/address.py"):
        ast.parse((ROOT / f).read_text(encoding="utf-8"), feature_version=(3, 12))


@only
def test_macos_understands_the_walls(tmp_path):
    for name, t in macos.sandboxes().items():
        f = tmp_path / f"{name}.sb"
        f.write_text(t)
        p = subprocess.run(["/usr/bin/sandbox-exec", "-f", f, "/usr/bin/true"], capture_output=True, text=True)
        assert p.returncode == 0, (name, p.stderr)
    for site in ("http://1.1.1.1/", "https://example.com/"):  # the second also needs a name
        assert subprocess.run(["/usr/bin/sandbox-exec", "-f", tmp_path / "page.sb", "/usr/bin/curl", "-s", "-m", "8", site], capture_output=True).returncode


@only
def test_a_real_mac_answers(monkeypatch):
    assert mac.boot() and mac.boot() == mac.boot()
    a = mac.awake()
    assert a.poll() is None
    a.terminate()
    assert a.wait(5) is not None
    nets = mac.networks()
    assert all(card.startswith("en") and ipaddress.ip_address(gate) in n for card, _, gate, n in nets)
    if nets:
        assert re.fullmatch("([0-9a-f]{2}:){5}[0-9a-f]{2}", mac.mac(nets[0][0]))
