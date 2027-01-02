"""What Incognito asks of macOS: network cards, neighbours, the Wi-Fi, staying awake, and turning itself off. The same words as app/win.py.

It only runs small programs that are a part of every Mac, and reads what they print.
"""
import ipaddress
import json
import os
import re
import subprocess
from pathlib import Path

STATE = Path("/Library/Application Support/Incognito")
SWITCH = STATE / "switch"  # the page and the app Incognito write here what they want. system/macos.py does it, as they may not


def ask(*cmd, seconds=10):
    """What it prints; "" when it does not work."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, stdin=subprocess.DEVNULL,
                              env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C"}).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def surroundings(home):
    """The clean environment for a program, with a home folder that is not yours."""
    keep = {k: os.environ[k] for k in ("TMPDIR", "SSL_CERT_FILE") if k in os.environ}
    return {**keep, "HOME": str(home), "PATH": "/usr/bin:/bin"}


def awake():
    """The computer does not fall asleep by itself while this runs. It ends with this program."""
    return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def boot():
    """Another one each time the computer starts."""
    return ask("/usr/sbin/sysctl", "-n", "kern.bootsessionuuid").strip()


def want(what):
    """what: "off" or "on". OSError: it may not say so."""
    with open(SWITCH / "page", "r+", encoding="ascii") as f:  # the installer made it
        f.write(what + "\n")
        f.truncate()


# ---------- network cards

def networks():
    """[(card, own address, router, range)], the card in use first. A VPN is looked past: its cards have other names (utun)."""
    out = []
    for r in (x.split() for x in ask("/usr/sbin/netstat", "-rn", "-f", "inet").splitlines()):
        if len(r) < 4 or r[0] != "default" or not re.fullmatch(r"\d+(\.\d+){3}", r[1]) or not re.fullmatch(r"en\d+", r[3]):
            continue
        m = re.search(r"^\s+inet (\d+(?:\.\d+){3}) netmask (0x[0-9a-f]{8})", ask("/sbin/ifconfig", r[3]), re.M)
        if m:
            n = ipaddress.ip_network(f"{m[1]}/{ipaddress.ip_address(int(m[2], 16))}", strict=False)
            if ipaddress.ip_address(r[1]) in n:
                out.append((r[3], m[1], r[1], n))
    return out


def _full(mac):
    """macOS leaves out zeros: 0:1b:2:3:4:5"""
    return ":".join(x.zfill(2) for x in mac.lower().split(":"))


def mac(card):
    m = re.search(r"^\s+ether ([0-9a-f:]+)", ask("/sbin/ifconfig", card), re.M)
    return _full(m[1]) if m else ""


def neighbours(card):
    """{ip: hardware address} of the devices that answered lately."""
    found = re.findall(r"\((\d+(?:\.\d+){3})\) at ((?:[0-9a-f]{1,2}:){5}[0-9a-f]{1,2}) on (\S+)", ask("/usr/sbin/arp", "-an", "-i", card))
    return {ip: _full(m) for ip, m, on in found if on == card and not int(m.split(":")[0], 16) & 1}  # the last: not an address of a group


# ---------- Wi-Fi

def protection(mode):
    """"WPA2 WPA3" from spairport_security_mode_wpa3_transition; "" without a password, None when it is not known."""
    m = mode.lower().removeprefix("spairport_security_mode_")
    if m in ("none", "open"):
        return ""
    if "wep" in m:
        return "WEP"
    if "owe" in m or "enhanced_open" in m:
        return "OWE"
    kinds = [k for k, there in (("WPA1", re.search(r"wpa(?!\d)|mixed", m)), ("WPA2", re.search("wpa2|transition|mixed", m)), ("WPA3", "wpa3" in m)) if there]
    return " ".join(kinds + ["802.1X"] * ("enterprise" in m)) if kinds else None


def wifi():
    """{name, security, twins}; empty on a cable. macOS shows names and hardware addresses of Wi-Fi networks only to apps that may know where you
    are, which a service never may. Then it has no name here, and others with the same name cannot be found."""
    try:
        cards = [c for x in json.loads(ask("/usr/sbin/system_profiler", "-json", "SPAirPortDataType", seconds=25))["SPAirPortDataType"] for c in x.get("spairport_airport_interfaces") or []]
        now = next(c["spairport_current_network_information"] for c in cards if c.get("spairport_current_network_information"))
        safe = protection(str(now.get("spairport_security_mode") or ""))
        name = str(now.get("_name") or "")
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
        return {}
    if safe is None:
        return {}
    return {"name": "at home" if not name or "redacted" in name.lower() else name[:64], "security": safe, "bssid": "", "twins": []}
