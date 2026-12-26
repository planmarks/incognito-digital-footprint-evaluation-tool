"""What Incognito needs from Windows, asked of Windows itself. Its commands answer in the language of the computer, so they are not used.

Network cards, neighbours and Wi-Fi for lan.py, and the surroundings, the end and the staying awake of programs for the others.
On Linux nothing here is used.
"""
import ctypes
import ipaddress
import os
import re
import socket
import struct
import subprocess
import threading
from ctypes import wintypes as w

QUIET = 0x08000000  # CREATE_NO_WINDOW
# networks that a program made up: virtual computers and VPNs. The home network is behind another card
MADE_UP = re.compile(r"hyper-v|virtual|vmware|vbox|tap-|wintun|wireguard|tailscale|zerotier|vpn|loopback|bluetooth", re.I)


# ---------- programs

def surroundings(home):
    """The clean environment for a program: what Windows programs cannot do without, and a home folder that is not yours."""
    root, home = os.environ.get("SystemRoot", r"C:\Windows"), str(home)
    keep = {k: os.environ[k] for k in ("SystemDrive", "ComSpec", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "TEMP", "TMP") if k in os.environ}
    return {**keep, "SystemRoot": root, "windir": root, "PATH": rf"{root}\System32;{root}", "PATHEXT": ".COM;.EXE", "HOME": home, "USERPROFILE": home,
            "APPDATA": home + r"\AppData\Roaming", "LOCALAPPDATA": home + r"\AppData\Local", "PYTHONUTF8": "1"}


def end(p):
    """Stops a program and everything it started."""
    subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"), "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=QUIET)
    if p.poll() is None:
        p.kill()


class Awake:
    """The computer does not fall asleep by itself while this is held. Windows ties that to a thread, so it gets one of its own."""

    def __init__(self):
        self._over = threading.Event()
        threading.Thread(target=self._hold, daemon=True).start()

    def _hold(self):
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # continuous, system
        self._over.wait()
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)

    def poll(self):
        return 0 if self._over.is_set() else None

    def terminate(self):
        self._over.set()


# ---------- services: Incognito's own three, turned off and on again by you

class _Service(ctypes.Structure):
    _fields_ = [(k, w.DWORD) for k in ("type", "state", "accepts", "code", "own", "point", "hint")]


def _service(name, rights, do):
    """Opens a service with only these rights. -> what do(api, service, status) says, or the number of the error, below zero"""
    api, status = ctypes.WinDLL("advapi32", use_last_error=True), _Service()
    api.OpenSCManagerW.restype = api.OpenServiceW.restype = ctypes.c_void_p
    api.OpenServiceW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, w.DWORD]
    api.CloseServiceHandle.argtypes = [ctypes.c_void_p]
    api.QueryServiceStatus.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    api.ControlService.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    api.StartServiceW.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    manager = api.OpenSCManagerW(None, None, 1)  # only to connect
    if not manager:
        return -ctypes.get_last_error()
    try:
        one = api.OpenServiceW(manager, name, rights)
        if not one:
            return -ctypes.get_last_error()
        try:
            return do(api, one, status) or -ctypes.get_last_error()
        finally:
            api.CloseServiceHandle(one)
    finally:
        api.CloseServiceHandle(manager)


def state(name):
    """(1 stopped, 2 starting, 3 stopping, 4 running; how it ended last), or None when there is no such service."""
    got = _service(name, 0x4, lambda api, one, s: (s.state, s.code) if api.QueryServiceStatus(one, ctypes.byref(s)) else 0)
    return got if isinstance(got, tuple) else None


def stop(name):
    """-> 0, or the number of the error"""
    got = _service(name, 0x20, lambda api, one, s: api.ControlService(one, 1, ctypes.byref(s)))
    return 0 if got > 0 or got == -1062 else -got  # 1062: it was off


def start(name):
    got = _service(name, 0x10, lambda api, one, s: api.StartServiceW(one, 0, None))
    return 0 if got > 0 or got == -1056 else -got  # 1056: it was on


def shut_down(name="Incognito"):
    """Did you turn it off? Not when it crashed (Windows starts it again) or was not started yet since the computer was."""
    return os.name == "nt" and state(name) == (1, 0)


# ---------- network cards

class _Address(ctypes.Structure):
    pass


_Address._fields_ = [("next", ctypes.POINTER(_Address)), ("ip", ctypes.c_char * 16), ("mask", ctypes.c_char * 16), ("context", w.DWORD)]


class _Card(ctypes.Structure):
    pass


_Card._fields_ = [("next", ctypes.POINTER(_Card)), ("combo", w.DWORD), ("name", ctypes.c_char * 260), ("about", ctypes.c_char * 132), ("size", w.UINT), ("mac", ctypes.c_ubyte * 8),
                  ("index", w.DWORD), ("type", w.UINT), ("dhcp", w.UINT), ("current", ctypes.POINTER(_Address)), ("ips", _Address), ("gates", _Address), ("server", _Address),
                  ("wins", w.BOOL), ("wins1", _Address), ("wins2", _Address), ("obtained", ctypes.c_int64), ("expires", ctypes.c_int64)]


def _chain(x):
    while x:
        yield x
        x = x.next.contents if x.next else None


def _table(fn, *more):
    """A list that Windows writes into memory of ours, once it has said how much that needs."""
    size = w.ULONG(0)
    for _ in range(4):  # it may grow in between
        buf = ctypes.create_string_buffer(size.value or 1)
        code = fn(buf, ctypes.byref(size), *more)
        if code == 0:
            return buf
        if code not in (111, 122):  # not "too small"
            break
    return None


def _cards():
    buf = _table(ctypes.windll.iphlpapi.GetAdaptersInfo)
    return [] if buf is None else [(x, buf) for x in _chain(ctypes.cast(buf, ctypes.POINTER(_Card)).contents)]  # buf: the memory must outlive its parts


def _metrics():
    """{number of the card: how far away the internet is through it}"""
    buf, out = _table(ctypes.windll.iphlpapi.GetIpForwardTable, False), {}
    if buf is None:
        return out
    for i in range(struct.unpack_from("<I", buf, 0)[0]):
        r = struct.unpack_from("<14I", buf, 4 + 56 * i)
        if r[0] == 0 and r[1] == 0:
            out[r[4]] = min(r[9], out.get(r[4], 1 << 31))
    return out


def networks():
    """[(card, its address, the router, the network)], the main connection first. Only real network cards and Wi-Fi."""
    far, out = _metrics(), []
    for x, _ in _cards():
        if x.type not in (6, 71) or MADE_UP.search(x.about.decode("mbcs", "replace")):
            continue
        gate = next((g.ip.decode() for g in _chain(x.gates) if g.ip not in (b"", b"0.0.0.0")), "")
        for a in _chain(x.ips) if gate else ():
            try:
                n = ipaddress.ip_network(f"{a.ip.decode()}/{a.mask.decode()}", strict=False)
                if ipaddress.ip_address(gate) in n:
                    out.append((far.get(x.index, 1 << 31), str(x.index), a.ip.decode(), gate, n))
            except ValueError:
                continue
    return [r[1:] for r in sorted(out, key=lambda r: r[0])]


def mac(card):
    return next((":".join(f"{b:02x}" for b in x.mac[:x.size]) for x, _ in _cards() if str(x.index) == card and x.size == 6), "")


def neighbours(card):
    """{ip: hardware address} of the devices that answered lately."""
    buf, out = _table(ctypes.windll.iphlpapi.GetIpNetTable, False), {}
    if buf is None:
        return out
    for i in range(struct.unpack_from("<I", buf, 0)[0]):
        index, size, m, ip, kind = struct.unpack_from("<II8s4sI", buf, 4 + 24 * i)
        address = m[:6].hex(":")
        if str(index) == card and size == 6 and kind in (3, 4) and address not in ("00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff") and not m[0] & 1:
            out[socket.inet_ntoa(ip)] = address
    return out


# ---------- Wi-Fi

class _Name(ctypes.Structure):
    _fields_ = [("size", w.ULONG), ("text", ctypes.c_ubyte * 32)]

    def __str__(self):
        return bytes(self.text[:min(self.size, 32)]).decode("utf-8", "replace")


class _Seen(ctypes.Structure):  # WLAN_BSS_ENTRY
    _fields_ = [("name", _Name), ("phy", w.ULONG), ("bssid", ctypes.c_ubyte * 6), ("kind", ctypes.c_int), ("phytype", ctypes.c_int), ("rssi", w.LONG), ("quality", w.ULONG),
                ("indomain", ctypes.c_ubyte), ("beacon", w.USHORT), ("stamp", ctypes.c_ulonglong), ("host", ctypes.c_ulonglong), ("can", w.USHORT), ("freq", w.ULONG),
                ("nrates", w.ULONG), ("rates", w.USHORT * 126), ("at", w.ULONG), ("length", w.ULONG)]


class _Now(ctypes.Structure):  # the beginning of WLAN_CONNECTION_ATTRIBUTES
    _fields_ = [("state", ctypes.c_int), ("mode", ctypes.c_int), ("profile", ctypes.c_wchar * 256), ("name", _Name), ("kind", ctypes.c_int), ("bssid", ctypes.c_ubyte * 6)]


def protection(info, closed):
    """What a Wi-Fi says about its protection, in the words of Ubuntu's NetworkManager: "WPA2", "WPA1 WPA2", "WEP", or "" when it is open."""
    has, i = set(), 0
    while i + 2 <= len(info):
        kind, size = info[i], info[i + 1]
        x, i = info[i + 2:i + 2 + size], i + 2 + size
        if kind == 221 and x[:4] == b"\x00\x50\xf2\x01":
            has.add("WPA1")
        if kind != 48 or len(x) < 8:
            continue
        at = 6
        at += 2 + 4 * int.from_bytes(x[at:at + 2], "little")
        for k in range(int.from_bytes(x[at:at + 2], "little")):
            how = x[at + 2 + 4 * k:at + 6 + 4 * k]
            if how[:3] == b"\x00\x0f\xac":
                has |= {"WPA3"} if how[3] in (8, 9, 24, 25) else {"OWE"} if how[3] == 18 else {"WPA2", "802.1X"} if how[3] in (1, 3, 5, 11, 12, 13) else {"WPA2"}
    return " ".join(k for k in ("WPA1", "WPA2", "WPA3", "OWE", "802.1X") if k in has) or ("WEP" if closed else "")


def wifi():
    """{name, security, bssid, twins}; empty on a cable, or when Windows does not let programs see it (its location setting)."""
    try:
        api = ctypes.windll.wlanapi
    except OSError:
        return {}
    handle, version, cards = w.HANDLE(), w.DWORD(), ctypes.c_void_p()
    if api.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
        return {}
    api.WlanFreeMemory.argtypes = [ctypes.c_void_p]
    try:
        if api.WlanEnumInterfaces(handle, None, ctypes.byref(cards)):
            return {}
        ids = [ctypes.string_at(cards.value + 8 + 532 * i, 16) for i in range(ctypes.cast(cards, ctypes.POINTER(w.DWORD))[0])]
        api.WlanFreeMemory(cards)
        for one in ids:
            size, data, seen = w.DWORD(), ctypes.c_void_p(), ctypes.c_void_p()
            if api.WlanQueryInterface(handle, one, 7, None, ctypes.byref(size), ctypes.byref(data), None):  # not connected, or not allowed
                continue
            now = ctypes.cast(data, ctypes.POINTER(_Now)).contents
            name, mine = str(now.name), bytes(now.bssid).hex(":")
            api.WlanFreeMemory(data)
            if not name or api.WlanGetNetworkBssList(handle, one, None, 3, False, None, ctypes.byref(seen)):
                continue
            rows = {}
            for i in range(ctypes.cast(seen, ctypes.POINTER(w.DWORD))[1]):
                at = seen.value + 8 + ctypes.sizeof(_Seen) * i
                x = _Seen.from_address(at)
                rows[bytes(x.bssid).hex(":")] = (str(x.name), protection(ctypes.string_at(at + x.at, x.length), bool(x.can & 16)))
            api.WlanFreeMemory(seen)
            if mine in rows:
                return {"name": name[:64], "security": rows[mine][1], "bssid": mine, "twins": sorted(b for b, (n, s) in rows.items() if n == name and not s and b != mine)}
        return {}
    finally:
        api.WlanCloseHandle(handle, None)
