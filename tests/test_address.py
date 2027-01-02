"""http://incognito.local: it leads to the page, and to nothing else."""
import http.client
import re
import socket
import sys
import threading
from pathlib import Path

import pytest

from app import address


@pytest.fixture()
def port(monkeypatch):
    if sys.platform == "darwin":  # it knows the other address only after an installation
        monkeypatch.setattr(address, "IP", "127.0.0.1")
    s = address.Server((address.IP, 0), address.Answer)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address[1]
    s.shutdown()
    s.server_close()


def ask(port, host, how="GET", path="/"):
    k = http.client.HTTPConnection(address.IP, port, timeout=5)
    k.request(how, path, headers={"Host": host})
    r = k.getresponse()
    return r.status, r.getheader("Location"), r.read()


def test_it_leads_to_the_page(port):
    for host in ("incognito.local", "Incognito.Local", "incognito.local:80", "incognito.local."):
        assert ask(port, host) == (307, "http://localhost:8091/", b"")
    assert ask(port, "incognito.local", path="//evil.example/x")[1] == "http://localhost:8091/"  # always the same place
    assert ask(port, "incognito.local", "HEAD")[0] == 307 and ask(port, "incognito.local", "POST")[0] == 501
    for host in ("localhost", "127.0.0.1", "evil.example", "incognito.local.evil.example", "x.incognito.local", ""):
        assert ask(port, host)[:2] == (404, None)


def test_another_web_server_keeps_localhost():
    with socket.socket() as other:
        other.bind(("0.0.0.0", 0))
        other.listen()
        there = other.getsockname()[1]
        try:
            ours = address.Server((address.IP, there), address.Answer)
        except OSError:  # on Linux
            return
        with ours, socket.create_connection(("127.0.0.1", there), 5) as k:
            other.settimeout(5)
            assert other.accept()[1] == k.getsockname()


def test_linux_has_the_same_words():
    here = Path(__file__).resolve().parents[1]
    unit, install = ((here / x).read_text(encoding="utf-8") for x in ("system/incognito-name.service", "install.sh"))
    assert "/opt/incognito/app/address.py" in unit and re.findall(r"^AmbientCapabilities=(.+)$", unit, re.M) == ["CAP_NET_BIND_SERVICE"]
    assert f"{address.IP} {address.NAME} # Incognito" in install and address.PAGE.rstrip("/") in install and "incognito-name.service" in install
