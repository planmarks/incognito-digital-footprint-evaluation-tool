"""The two logs in Settings: what is noted, and that nothing about you is."""
import json
import sys
import time
from contextlib import contextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from test_private import c, empty  # noqa: F401

from app import check, netguard, watch
from app.version import VERSION
from private import files, log
from private import incognito as inc

ROOT, KEY = files.ROOT, "k" * 40
ME = {"name": "Kim Õun", "email": "Kim.Private@Mail.ee", "phone": "+372 5123 4567", "address": "Pine Street 12, Tallinn", "usernames": ["kimo_77", "kimoun_x9", "kim"], "known": ["Acme Rockets"],
      "companies": [{"name": "Sunny Bakery", "website": "https://sunny-bakery.ee", "email": "", "registration": "1234567"}]}
ANNA = {"name": "Anna Maria Kask", "emails": ["Anna@K.ee"], "phones": ["+372 5000 0000"], "usernames": ["@annak"], "about": [], "social": {}, "address": "", "agreed": True}


@pytest.fixture()
def fresh(empty):  # noqa: F811
    log._new.clear()
    log._ask["on"] = False
    watch._rows.clear()
    yield
    log._new.clear()


@pytest.fixture()
def helper(monkeypatch):
    """The real helper, asked directly instead of over the network."""
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", KEY)
    t = TestClient(check.app)

    def post(url, json=None, headers=None, **_):
        return t.post(url.removeprefix(inc.CHECK), json=json, headers=headers)
    monkeypatch.setattr(log.httpx, "post", post)

    def nobody(*a, **k):
        raise httpx.ConnectError("no")
    monkeypatch.setattr(log.httpx, "get", nobody)
    return t


@pytest.fixture()
def web(monkeypatch):
    """The internet: {address: (status, headers, body)} or an error."""
    pages, asked = {}, []

    @contextmanager
    def stream(method, url, headers=None, content=None, extensions=None):
        asked.append((method, url, headers))
        got = pages.get(url, (404, {}, b""))
        if isinstance(got, Exception):
            raise got
        status, h, body = got
        yield SimpleNamespace(status=status, headers=[(k.encode(), v.encode()) for k, v in h.items()], iter_stream=lambda: iter([body]))
    monkeypatch.setattr(netguard, "_pool", SimpleNamespace(stream=stream))
    return pages


HTML = {"content-type": "text/html; charset=utf-8"}


def test_every_request_is_noted(web, fresh):
    web["https://a.example/x"] = (302, {"location": "/y"}, b"")
    web["https://a.example/y"] = (200, HTML, b"hello")
    web["https://busy.example/"] = (429, {"retry-after": "60", **HTML}, b"")
    web["https://down.example/"] = OSError("cable")
    assert netguard.fetch("https://a.example/x", headers={"X-Key": "secret-key-1"})[0] == b"hello"
    for u in ("https://busy.example/", "https://down.example/", "https://gone.example/"):
        with pytest.raises(netguard.FetchError):
            netguard.fetch(u)
    rows = watch.since("", 0)["rows"]
    assert [(x["url"], x["status"]) for x in rows] == [("https://a.example/x", 302), ("https://a.example/y", 200), ("https://busy.example/", 429), ("https://down.example/", 0), ("https://gone.example/", 404)]
    assert rows[0]["to"] == "https://a.example/y" and rows[1]["size"] == 5 and rows[1]["type"] == "text/html" and rows[2]["wait"] == "60" and "OSError" in rows[3]["error"]
    assert "secret-key-1" not in json.dumps(rows) and "hello" not in json.dumps(rows)  # neither keys nor what was answered
    assert watch.since(watch.BOOT, rows[-1]["n"])["rows"] == [] and len(watch.since("before a restart", 9999)["rows"]) == 5


def test_helper_notes_which_check(helper, web, fresh):
    assert helper.post("/log", json={}).status_code == 403  # only for Incognito
    r = helper.post("/username", json={"username": "kimo_77"}, headers={"x-check-key": KEY})
    assert r.status_code == 200
    rows = helper.post("/log", json={}, headers={"x-check-key": KEY}).json()["rows"]
    assert len(rows) > 10 and {x["check"] for x in rows} == {"username"}  # also from its eight threads


def test_programs_are_noted(fresh, tmp_path, monkeypatch):
    import subprocess
    real = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **k: real(cmd, **{**k, "env": None}))
    assert check._run([sys.executable, "-c", "print('fine')"], tmp_path, 30)[0] == 0
    assert check._run([sys.executable, "-c", "print('it broke'); raise SystemExit(3)"], tmp_path, 30)[0] == 3
    with pytest.raises(check.HTTPException):
        check._run([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, 0.3)
    a, b, z = watch.since("", 0)["rows"]
    assert (a["code"], a["out"], a["late"]) == (0, "", False)
    assert b["code"] == 3 and "it broke" in b["out"] and z["late"]
    monkeypatch.setattr(check, "OSINT", tmp_path)
    assert check._name([tmp_path / "sherlock" / "bin" / "sherlock"]) == "sherlock"


def test_nothing_about_you(c, fresh, helper, web):  # noqa: F811
    assert c.post("/api/me", json=ME).status_code == 200 and c.post("/api/incognito/family", json=ANNA).status_code == 200
    log.add("step", "Looking for kim.private@mail.ee and other@elsewhere.org, then KIMO_77")
    log.add("step", "KIM ÕUN, Kim Oun, Õun, +372 5123 4567, 37251234567, annak, Anna Maria Kask, pine street 12 tallinn, 85.10.20.30 and 127.0.0.1, 12:34:56:78:9a:bc")
    for q in ('"Kim Õun" "Acme Rockets"', '"Kim Õuna" site:delfi.ee', "sunny-bakery.ee with theHarvester", "Sunny Bakery 1234567", "5123 4567"):
        log.add("step", f"Searching DuckDuckGo for {q}")
    t = watch.check.set("pwned-range")
    watch.web(time.time(), method="GET", url="https://api.pwnedpasswords.com/range/ABCDE", status=200, type="text/plain", size=1, error="")
    watch.check.reset(t)
    try:
        raise ValueError("no answer for kimo_77")
    except ValueError as e:
        log.problem("test", e)
    for url in ("https://api.xposedornot.com/v1/check-email/kim.private@mail.ee", "https://api.xposedornot.com/v1/breach-analytics?email=kim.private%40mail.ee", "https://github.com/kimo_77", "https://kimoun_x9.tumblr.com", "https://bsky.app/profile/kimo_77.bsky.social",
                "https://gravatar.com/" + "ab" * 32, "https://html.duckduckgo.com/html/?q=%22Kim+%C3%95un%22", "https://internetdb.shodan.io/85.10.20.30"):
        watch.web(time.time(), method="GET", url=url, status=200, type="text/html", size=1, error="")
    t = watch.check.set("page")
    watch.web(time.time(), method="GET", url="https://news.example/2020/kim-oun-lives-here", status=500, type="", size=0, error="news.example answered 500")
    watch.check.reset(t)
    log.asked()
    log.flush()
    out = "".join(log._file(w).read_text(encoding="utf-8") for w in log.LOGS) + "".join(c.get(f"/api/log/{w}/export").json()["text"] for w in log.LOGS)
    low = log.fold(out).lower()
    for x in ("kim.private", "mail.ee", "elsewhere", "kimo_77", "kimo", "oun", "5123", "51234567", "annak", "kask", "pine", "85.10", "12:34:56", "abab", "lives-here", "2020/", "acme", "sunny", "1234567", "ouna", "abcde", "_x9"):
        assert x not in low, x
    for x in ("[email 1]", "[username 1]", "[username 2].tumblr.com", "[username 4]", "[name]", "[phone 1]", "[address]", "[ip]", "[mac]", "127.0.0.1", 'for "[username 3] [name]" "[detail]"', '"[detail]" site:delfi.ee', "[website 1] with theHarvester", "https://api.pwnedpasswords.com/…", "https://github.com/[username 1]", "https://news.example/…", "html.duckduckgo.com/html/?…", "test_log.py:"):
        assert x in out, x


def test_log_pages(c, fresh, helper, web):  # noqa: F811
    log.add("scan", "Quick Scan started")
    log.add("problem", "Something broke", True)
    watch.web(time.time(), method="GET", url="https://a.example/one", status=200, type="text/html", size=1234, error="")
    watch.web(time.time(), method="GET", url="https://a.example/two", status=404, type="", size=0, error="a.example answered 404")
    watch.web(time.time(), method="GET", url="https://b.example/", status=0, type="", size=0, error="TimeoutError: ")
    s = c.get("/api/log/system").json()
    assert [x["text"] for x in s["rows"]] == ["Something broke", "Quick Scan started"] and (s["total"], s["problems"]) == (2, 1)
    assert s["version"] == VERSION and f"Version: {VERSION}\n" in c.get("/api/log/system/export").json()["text"]
    assert [x["on"] for x in s["services"]] == [True, True, False] and s["programs"]["Sherlock"] is False
    r = c.get("/api/log/requests").json()
    assert (r["total"], r["problems"]) == (3, 1)  # that there is no such page is an answer
    assert c.get("/api/log/requests").json()["total"] == 3  # nothing is collected twice
    assert [x["url"] for x in c.get("/api/log/requests", params={"problems": True}).json()["rows"]] == ["https://b.example/"]
    assert c.get("/api/log/requests", params={"find": "A.EXAMPLE", "most": 1}).json() | {"rows": 0} == {"rows": 0, "found": 2, "total": 3, "problems": 1, "days": 14}
    e = c.get("/api/log/requests/export").json()
    assert e["name"].startswith("incognito-requests-") and "GET https://a.example/one -> 200 text/html 1234 bytes" in e["text"] and "Installed: Sherlock no" in e["text"]
    assert c.post("/api/log/clear", json={"what": "requests"}).status_code == 200
    assert c.get("/api/log/requests").json()["total"] == 0 and c.get("/api/log/system").json()["total"] == 2
    assert c.get("/api/log/other").status_code == 422 and c.post("/api/log/clear", json={"what": "../me"}).status_code == 422
    assert c.get("/api/log/system", headers={"Authorization": ""}).status_code == 401


def test_helper_starts_again(c, fresh, helper, monkeypatch):  # noqa: F811
    watch.web(time.time(), method="GET", url="https://a.example/1", status=200, type="", size=0, error="")
    log.flush(collect=True)
    watch._rows.clear()
    monkeypatch.setattr(watch, "BOOT", "another")
    monkeypatch.setattr(watch, "_n", 0)
    watch.web(time.time(), method="GET", url="https://a.example/2", status=200, type="", size=0, error="")
    log.flush(collect=True)
    log.flush(collect=True)
    assert [x["url"][-1] for x in log.rows("requests")["rows"]] == ["2", "1"]


def test_old_lines_go(fresh, monkeypatch):
    p, now = log._file("system"), time.time()
    line = lambda t, x: json.dumps({"t": t, "kind": "step", "text": x}) + "\n"  # noqa: E731
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(line(now - 20 * 86400, "old") + line(now - 5, "new") + '{"t": 17, "ki', encoding="utf-8")  # cut off in the middle
    log._tidy(p)
    assert [x["text"] for x in log._read(p)] == ["new"]
    monkeypatch.setattr(log, "BIG", 3000)
    for i in range(80):
        log.add("step", f"line {i}")
        log.flush()
    assert p.stat().st_size <= 3200 and log._read(p)[-1]["text"] == "line 79"


def test_a_scan_is_in_the_log(c, fresh, monkeypatch):  # noqa: F811
    c.post("/api/me", json=ME)

    def no(url, **k):
        return httpx.Response(502, json={"detail": "XposedOrNot did not answer. Try again later."})
    monkeypatch.setattr(inc.httpx, "post", no)
    monkeypatch.setattr(inc, "GAP", 0)
    inc.start(["breaches"], depth="quick")
    for _ in range(200):
        if not inc._run["running"]:
            break
        time.sleep(0.02)
    said = [x["text"] for x in log._new]
    assert said[0] == "Quick Scan started: Emails in leaks" and "Emails in leaks: started" in said and said[-1].startswith("Quick Scan finished after")
    assert any(x.startswith("Online helper: /email-breaches answered 502: ") and "XposedOrNot did not answer" in x for x in said)


def test_unexpected_errors_are_logged(c, fresh, monkeypatch):  # noqa: F811
    def broken():
        raise KeyError("oops")
    monkeypatch.setattr("private.main.biz.me", broken)
    with pytest.raises(KeyError):
        c.get("/api/me")
    assert any("GET /api/me: KeyError" in x["text"] and x["bad"] for x in log._new)
