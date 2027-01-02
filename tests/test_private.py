"""The page's own server: signing in, the walls, your details, notifications, the copy from Local AI, and the page scripts."""
import json
import re
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import auth, notifier
from private import bring, files, incognito, main, notify
from private import business as biz

ROOT = files.ROOT
WEB = main.WEB
KEY = {"x-notify-key": "n" * 40}


@pytest.fixture(scope="module")
def c():
    (ROOT / "me").mkdir(parents=True, exist_ok=True)
    auth.set_password("private test pw")
    t = TestClient(main.app, base_url="http://localhost:8091")
    t.headers["Authorization"] = "Bearer " + t.post("/api/login", json={"password": "private test pw"}).json()["token"]
    yield t


@pytest.fixture()
def empty():
    def clear():
        for f in [*(ROOT / "me").glob(".*"), ROOT / "notifications.json"]:
            f.unlink(missing_ok=True)
    clear()
    yield
    clear()


def test_needs_login_and_local_host(c):
    t = TestClient(main.app, base_url="http://localhost:8091")
    for p in ("/api/me", "/api/incognito", "/api/vault", "/api/notifications", "/api/incognito/subs"):
        assert t.get(p).status_code == 401
    tok = c.headers["Authorization"]
    assert t.get("/api/me", headers={"Cookie": "session=" + tok[7:]}).status_code == 401  # cookies do not count
    assert t.get("/api/me", headers={"Authorization": tok, "Host": "evil.example"}).status_code == 403
    assert "set-cookie" not in t.post("/api/login", json={"password": "private test pw"}).headers
    assert t.get("/").status_code == 200 and t.get("/../main.py").status_code == 404 and t.get("/index.html").status_code == 404
    csp = t.get("/").headers["content-security-policy"]
    assert "default-src 'none'" in csp and "script-src 'self';" in csp and "frame-ancestors 'none'" in csp
    assert c.post("/api/me", content=b"{}", headers={"Content-Type": "text/plain"}).status_code == 415
    assert c.post("/api/me", content=b"x" * 3_000_001, headers={"Content-Type": "application/json"}).status_code == 413
    assert c.delete("/api/me").status_code == 405


def test_own_details(c, empty):
    assert c.post("/api/me", json={"name": " Kim  Tamm ", "known": ["Tamm Studio", "", "Tartu School"], "companies": [
        {"name": "Tamm OÜ", "website": "https://www.tamm.example", "email": ""}, {"name": "", "website": "x"}]}).status_code == 200
    c.post("/api/me", json={"email": "kim@example.com"})  # what is left out stays
    m = c.get("/api/me").json()
    assert (m["name"], m["email"], m["known"]) == ("Kim Tamm", "kim@example.com", ["Tamm Studio", "Tartu School"])
    assert m["companies"] == [{"name": "Tamm OÜ", "website": "https://www.tamm.example", "email": ""}]
    assert incognito.targets()["about"] == ["Tamm Studio", "Tartu School"]
    assert [x["domain"] for x in c.get("/api/incognito/company").json()["domains"]] == ["tamm.example"]


def test_copy_from_local_ai(empty, tmp_path):
    me = tmp_path / "me"
    me.mkdir()
    (tmp_path / "business/Tamm").mkdir(parents=True)
    old = {"name": "Kim Tamm", "tone": "direct", "experience": [{"kind": "job", "title": "Baker", "org": "Good Bread"}, {"kind": "project", "title": "Big Oven", "org": "x"}],
           "education": [{"school": "Tartu School"}], "interests": [{"name": "maps", "keywords": []}], "social": {"github": "https://github.com/kim"}}
    (me / ".settings.json").write_text(json.dumps(old), encoding="utf-8")
    (me / ".incognito.json").write_text(json.dumps({"marks": {"https://a.ee/1": "me"}}), encoding="utf-8")
    (me / ".incognito-0123456789ab.json").write_text("{}", encoding="utf-8")
    (me / ".password-vault").write_text("locked", encoding="utf-8")
    (me / "Diary.md").write_text("private", encoding="utf-8")
    (me / ".notify.json").write_text("{}", encoding="utf-8")
    (tmp_path / "business/Tamm/.company.json").write_text(json.dumps({"id": "1", "name": "Tamm OÜ", "website": "tamm.example", "iban": "EE00"}), encoding="utf-8")
    assert bring.bring(tmp_path) == (4, 1)
    assert sorted(f.name for f in (ROOT / "me").iterdir()) == [".incognito-0123456789ab.json", ".incognito.json", ".password-vault", ".settings.json"]
    m = biz.me()
    assert m["known"] == ["Good Bread", "Big Oven", "Tartu School"] and m["social"]["github"] and m["companies"] == [{"name": "Tamm OÜ", "website": "tamm.example", "email": ""}]
    assert incognito.load()["marks"] == {"https://a.ee/1": "me"} and "EE00" not in (ROOT / "me/.settings.json").read_text(encoding="utf-8")
    assert json.loads((me / ".settings.json").read_text(encoding="utf-8")) == old  # nothing changes over there
    with pytest.raises(files.Bad, match="already"):
        bring.bring(tmp_path)


def test_notifications(c, empty, monkeypatch):
    monkeypatch.setenv("INCOGNITO_NOTIFY_KEY", "n" * 40)
    monkeypatch.setattr(notify, "_asked", 0.0)
    notify.record("scan::1", "🔍 Deep Scan finished", "Found 2 new things. Look in Incognito.", "scan")
    notify.record("scan::1", "again", "again", "scan")  # the same key is not added twice
    [x] = c.get("/api/notifications").json()["items"]
    assert len(c.get("/api/notifications").json()["items"]) == 1 and x["title"] == "🔍 Deep Scan finished" and not notify.running()
    assert c.post("/api/notification/snooze", json={"id": x["id"], "minutes": 10}).json()["items"] == []
    notify.snooze(x["id"], -1)
    bare = TestClient(main.app, base_url="http://localhost:8091")
    assert bare.get("/api/desktop").status_code == 403 and bare.get("/api/me", headers=KEY).status_code == 401  # the key opens nothing else
    d = bare.get("/api/desktop", headers=KEY)
    assert [y["title"] for y in d.json()["items"]] == ["🔍 Deep Scan finished"] and "new things" not in d.text and notify.running()  # only the title, never the text
    c.post("/api/notify/settings", json={"desktop": "plain"})
    assert "Deep Scan" not in bare.get("/api/desktop", headers=KEY).text  # plain shows only the kind of thing
    c.post("/api/notify/settings", json={"desktop": "off"})
    assert bare.get("/api/desktop", headers=KEY).json()["items"] == []
    assert c.post("/api/notify/settings", json={"desktop": "loud"}).status_code == 422
    assert c.post("/api/notification/done", json={"id": x["id"]}).json()["items"] == []
    assert c.post("/api/notification/done", json={"id": "nope"}).status_code == 400


def test_the_notifier(monkeypatch, tmp_path):
    seen, answer = [], [None]
    monkeypatch.setattr(notifier, "show", lambda *a: seen.append(a))
    monkeypatch.setattr(notifier, "ask", lambda base, path, key: answer[0])
    monkeypatch.setattr(notifier, "STATE", tmp_path)
    assert notifier.look("k", ["a"]) == ["a"]  # Incognito is off
    answer[0] = {"items": [{"key": "1:0", "title": "a letter"}]}
    shown = notifier.look("k", [])
    assert seen == [("a letter", "Incognito", "http://localhost:8091/")] and notifier.look("k", shown) == shown and len(seen) == 1  # once each
    answer[0] = {"items": [{"key": f"n{i}", "title": "x"} for i in range(9)]}
    shown = notifier.look("k", shown)
    assert len(seen) == 2 and seen[1][0].startswith("9 things")
    notifier.save(shown)
    assert notifier.load() == shown


def test_the_command_and_the_click(monkeypatch):
    ran = []

    def run(cmd, **k):
        ran.append(cmd)
        return SimpleNamespace(stdout="default\n")
    monkeypatch.setattr(notifier.subprocess, "run", run)
    monkeypatch.setattr(notifier, "WIN", False)
    monkeypatch.setattr(notifier, "MAC", False)
    notifier.show("--help me", "<b>a & b</b>", "http://localhost:8091/")
    end = time.time() + 5
    while len(ran) < 2 and time.time() < end:
        time.sleep(0.02)
    assert ran[0][-3:] == ["--", "--help me", "&lt;b&gt;a &amp; b&lt;/b&gt;"]
    assert ran[1][0] == "systemd-run" and ran[1][-2:] == ["xdg-open", "http://localhost:8091/"]


def page_names(path):
    """The names a page script makes at its top level."""
    import re
    out = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"(?:async\s+)?function\s+(\w+)", line)
        if m:
            out.add(m[1])
        m = re.match(r"(?:let|const|var)\s+(.*)", line)
        if not m:
            continue
        depth, start = 0, True
        text = re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`", "''", m[1])  # strings out
        for i, ch in enumerate(text):  # a name starts the line or follows a comma outside brackets
            if start and depth == 0:
                n = re.match(r"\s*([A-Za-z_$][\w$]*)", text[i:])
                if n:
                    out.add(n[1])
                start = False
            depth += ch in "([{" or -(ch in ")]}")
            start = start or (ch == "," and depth == 0)
    return out


def test_page_scripts():
    """The scripts run on one page: a name made twice stops the later file from loading. Every id they use must exist."""
    page = (WEB / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script src="/([\w.]+)">', page)
    assert sorted(scripts) == sorted(f.name for f in WEB.glob("*.js")) and scripts[0] == "space.js"
    seen, used, made = set(), set(), set(re.findall(r'\bid="([^"]+)"', page))
    for f in scripts:
        names, code = page_names(WEB / f), (WEB / f).read_text(encoding="utf-8")
        assert not names & seen, f
        assert "innerHTML" not in code, f
        seen |= names
        used |= set(re.findall(r'\$\("([\w-]+)"\)', code))
        made |= set(re.findall(r'\bid(?: = |: )"([\w-]+)"', code))
    assert not used - made
