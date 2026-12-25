"""Quick and deep scans, scans for several people, stopping one, and what the new pages need."""
import subprocess
import sys
import threading
import time

from fastapi.testclient import TestClient
from test_incognito import KEY, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from app import check
from private import files, vault
from private import incognito as inc

EVERY = {"sherlock": True, "maigret": True, "ghunt": True, "ghunt_signed_in": True, "userscanner": True, "holehe": True}


def fake(monkeypatch, wait=None):
    """Stands in for the check helper. -> what was asked, as (path, body)."""
    asked = []

    def call(path, body, seconds=180):
        asked.append((path, body))
        if wait:
            wait(path)
        u = body.get("username")
        return {"/tools": EVERY, "/pwned-range": {}, "/email-breaches": {"source": "X", "breaches": []}, "/stealers": {"computers": []}, "/email-accounts": {"accounts": []},
                "/user-scanner": {"checked": 1, "unsure": 0, "left_out": 0, "sites": []}, "/holehe": {"checked": 120, "sites": []}, "/username": {"sites": [{"site": "GitHub", "url": f"https://github.com/{u}", "found": True}], "by_hand": []},
                "/sherlock": {"checked": 400, "sites": [{"site": "Steam", "url": f"https://steam.com/{u}", "found": True}]}, "/maigret": {"sites": []},
                "/google": {"found": False}, "/mentions": {"results": []}, "/news": {"results": []}, "/podcasts": {"results": []}}.get(path, {})
    monkeypatch.setattr(inc, "call", call)
    monkeypatch.setattr(inc, "GAP", 0)
    return asked


def scan(c, **k):  # noqa: F811
    r = c.post("/api/incognito/run", json=k)
    assert r.status_code == 200, r.text
    return done()


def done():
    for _ in range(300):
        if not inc._run["running"] and not inc._queue:
            time.sleep(0.05)
            if not inc._run["running"]:
                return
        time.sleep(0.05)
    raise AssertionError("the scan did not end")


def test_quick_scan_leaves_out_the_slow_programs_and_keeps_their_finds(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    asked = fake(monkeypatch)
    scan(c, depth="deep")
    assert {"/sherlock", "/maigret", "/username", "/user-scanner", "/stealers"} <= {p for p, _ in asked}
    assert not any(b["all"] for p, b in asked if p == "/maigret")  # the deep scan honours the Maigret 500/10,000 setting (500 by default)
    asked.clear()
    scan(c, depth="quick")
    assert {p for p, _ in asked} <= {"/tools", "/pwned-range", "/email-breaches", "/stealers", "/email-accounts", "/username"}
    assert [p["id"] for p in inc._run["parts"]] == [p for p in inc.QUICK if p in inc.parts()]
    sites = {s["site"]: s for s in inc.load()["results"]["usernames"]["items"][0]["sites"]}
    assert sites["Steam"]["old"] is True and not sites["GitHub"].get("old")  # Sherlock's find of the deep scan is still there


def test_a_new_scan_never_loses_what_earlier_scans_found(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    fake(monkeypatch)
    scan(c, depth="deep")  # the built-in check finds GitHub, Sherlock finds Steam
    real, drop = inc.call, {"on": False}

    def maybe(path, body, seconds=180):  # a later scan where nothing turns up (a site down, a tool that failed)
        if drop["on"] and path in ("/username", "/sherlock"):
            return {"sites": [], "by_hand": [], "checked": 0}
        return real(path, body, seconds)
    monkeypatch.setattr(inc, "call", maybe)
    drop["on"] = True
    scan(c, depth="deep")
    sites = {s["site"]: s for s in inc.load()["results"]["usernames"]["items"][0]["sites"]}
    assert sites["Steam"]["old"] is True and sites["Steam"]["found"] is True  # kept, whichever tool first found it
    assert sites["GitHub"]["old"] is True and sites["GitHub"]["found"] is True


def test_a_switched_off_service_never_gets_an_email(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    asked = fake(monkeypatch)
    with files._lock:
        d = inc.load()
        d["settings"]["tools"].update(userscanner=False, hudson=False)
        inc._save(d)
    scan(c, depth="deep")
    scan(c, depth="quick")
    assert not {"/user-scanner", "/stealers"} & {p for p, _ in asked}


def test_built_in_check_does_not_re_raise_an_account_you_marked_false(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})

    def call(path, body, seconds=180):  # built-in finds a real Last.fm account that is not yours (a common username)
        u = body.get("username")
        return {"/tools": EVERY, "/pwned-range": {}, "/email-breaches": {"source": "X", "breaches": []}, "/stealers": {"computers": []}, "/email-accounts": {"accounts": []},
                "/user-scanner": {"checked": 0, "unsure": 0, "left_out": 0, "sites": []}, "/holehe": {"checked": 0, "sites": []},
                "/username": {"sites": [{"site": "GitHub", "url": f"https://github.com/{u}", "found": True}, {"site": "Last.fm", "url": f"https://www.last.fm/user/{u}", "found": True}], "by_hand": []},
                "/google": {"found": False}, "/mentions": {"results": []}}.get(path, {})
    monkeypatch.setattr(inc, "call", call)
    monkeypatch.setattr(inc, "GAP", 0)
    scan(c, depth="quick")  # quick = the built-in check only
    assert {"GitHub", "Last.fm"} <= {s["site"] for s in inc.load()["results"]["usernames"]["items"][0]["sites"]}
    assert c.post("/api/incognito/mark", json={"keys": ["account/https://www.last.fm/user/kimo"], "value": "not"}).status_code == 200
    scan(c, depth="quick")
    sites = {s["site"] for s in inc.load()["results"]["usernames"]["items"][0]["sites"]}
    assert "GitHub" in sites and "Last.fm" not in sites  # the account you marked False stays gone, scan after scan


def test_sherlock_only_excludes_what_maigret_covers():
    from app import toolmap
    sherlock = {"GitHub": {"urlMain": "https://github.com"}, "Niche": {"urlMain": "https://niche.example"},
                "Foo": {"urlMain": "https://www.foo.com"}, "NoUrl": {"errorType": "status_code"}}
    maigret = {"$schema": "x", "GitHub clone": {"urlMain": "https://github.com"}, "Foo (de)": {"urlMain": "https://foo.com"}}
    assert toolmap.sherlock_only(sherlock, maigret) == ["Niche"]  # GitHub and foo.com are Maigret's (www ignored); the entry with no URL is skipped
    assert toolmap.sherlock_only({"sites": sherlock}, {"sites": maigret}) == ["Niche"]  # a "sites" wrapper is handled too


def test_sherlock_is_trimmed_only_when_maigret_sweeps_everything(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    asked = fake(monkeypatch)
    scan(c, depth="deep")  # Maigret at its top 500 by default
    assert not any(b.get("trim") for p, b in asked if p == "/sherlock")  # top-500: the overlap map would skip sites Maigret never checks, so Sherlock runs in full
    asked.clear()
    assert c.post("/api/incognito/settings", json={"tools": {"maigret": True, "maigret_all": True}}).status_code == 200
    scan(c, depth="deep")
    sher = [b for p, b in asked if p == "/sherlock"]
    assert sher and all(b.get("trim") for b in sher)  # all 10,000+ sites: Maigret covers its whole catalogue, so Sherlock skips it
    asked.clear()
    monkeypatch.setattr(inc, "installed", lambda: dict(EVERY, maigret=False))
    scan(c, depth="deep")
    assert not any(b.get("trim") for p, b in asked if p == "/sherlock")  # Maigret not available -> Sherlock runs in full


def test_call_rides_out_a_blip_on_a_deep_scan_but_a_quick_one_fails_fast(monkeypatch):
    import httpx
    inc._run["stop"] = False
    monkeypatch.setattr(inc, "_key", lambda: "k")
    monkeypatch.setattr(inc.time, "sleep", lambda *_: None)  # no real backoff wait

    class R:
        status_code = 200

        def json(self):
            return {"ok": True}
    n = {"deep": 0, "down": 0}

    def flaky(url, **k):  # two connection blips, then it answers
        n["deep"] += 1
        if n["deep"] < 3:
            raise httpx.ConnectError("blip")
        return R()
    monkeypatch.setattr(inc.httpx, "post", flaky)
    inc._depth.set("deep")
    inc._until.set(0.0)  # a deep scan: no time cap
    try:
        assert inc.call("/x", {}) == {"ok": True} and n["deep"] == 3  # rode out the blips

        def down(url, **k):
            n["down"] += 1
            raise httpx.ConnectError("down")
        monkeypatch.setattr(inc.httpx, "post", down)
        try:
            inc.call("/x", {})
            raise AssertionError("expected Off")
        except inc.Off:
            pass
        assert n["down"] == 3  # gave up only after its retries

        inc._depth.set("")  # a one-off call outside any scan (e.g. the dashboard asking which tools are installed) must not wait
        n["down"] = 0
        try:
            inc.call("/x", {})
            raise AssertionError("expected Off")
        except inc.Off:
            pass
        assert n["down"] == 1  # one try, no backoff wait

        inc._depth.set("quick")
        inc._until.set(time.time() + 100)  # quick: time-boxed, no waiting on blips
        monkeypatch.setattr(inc.httpx, "post", lambda url, **k: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))
        try:
            inc.call("/x", {})
            raise AssertionError("expected Late")
        except inc.Late:
            pass
    finally:
        inc._depth.set("")
        inc._until.set(0.0)


def test_deep_scan_keeps_finished_usernames_if_it_dies_partway(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["u1", "u2", "u3", "u4"], social={})

    def call(path, body, seconds=180):
        if path == "/username":
            u = body["username"]
            if u == "u3":
                raise inc.Off("the helper went away")  # a sustained outage mid-scan
            return {"sites": [{"site": "GitHub", "url": f"https://github.com/{u}", "found": True}], "by_hand": []}
        return {"/tools": EVERY, "/pwned-range": {}, "/email-breaches": {"source": "X", "breaches": []}, "/stealers": {"computers": []}, "/email-accounts": {"accounts": []},
                "/user-scanner": {"checked": 0, "unsure": 0, "left_out": 0, "sites": []}, "/holehe": {"checked": 0, "sites": []},
                "/sherlock": {"checked": 0, "sites": []}, "/maigret": {"sites": []}, "/google": {"found": False}, "/mentions": {"results": []}}.get(path, {})
    monkeypatch.setattr(inc, "call", call)
    monkeypatch.setattr(inc, "GAP", 0)
    scan(c, depth="deep")
    uns = inc.load()["results"]["usernames"]
    items = {x["username"] for x in uns["items"]}
    assert {"u1", "u2"} <= items  # the two finished before the outage were checkpointed to disk
    assert "u3" in uns.get("left", []) and "u4" in uns.get("left", [])  # the rest are left for the next scan to do first


def test_holehe_adds_email_traces_without_duplicating(c, clean, monkeypatch):  # noqa: F811
    me(c, other_emails=[], usernames=[], social={})  # one email, no username checks to keep it simple

    def call(path, body, seconds=180):  # email-accounts already knows GitHub; Holehe repeats it (same host) and adds Spotify
        return {"/tools": EVERY, "/pwned-range": {}, "/email-breaches": {"source": "X", "breaches": []}, "/stealers": {"computers": []},
                "/email-accounts": {"accounts": [{"site": "GitHub", "url": "https://github.com/kim", "found": True}]},
                "/user-scanner": {"checked": 1, "unsure": 0, "left_out": 0, "sites": []},
                "/holehe": {"checked": 120, "sites": [{"site": "GitHub", "url": "https://github.com", "found": True}, {"site": "Spotify", "url": "https://spotify.com", "found": True}]},
                "/google": {"found": False}, "/mentions": {"results": []}}.get(path, {})
    monkeypatch.setattr(inc, "call", call)
    monkeypatch.setattr(inc, "GAP", 0)
    scan(c, depth="deep")
    accts = inc.load()["results"]["accounts"]["items"][0]["accounts"]
    hosts = [inc._host_key(a["url"]) for a in accts]
    assert hosts.count("github.com") == 1  # Holehe did not duplicate the GitHub that email-accounts already found
    spotify = next(a for a in accts if inc._host_key(a["url"]) == "spotify.com")
    assert spotify["by"] == "Holehe" and spotify["url"] == "https://spotify.com"  # the new trace, attributed to Holehe
    note = inc.load()["results"]["accounts"]["items"][0]["checked"]
    scan(c, depth="deep")  # a second scan must not pile the note up ("Holehe: ... · Holehe: ...")
    assert inc.load()["results"]["accounts"]["items"][0]["checked"] == note
    assert note.count("Holehe:") == 1 and note.count("user-scanner:") == 1


def test_quick_scan_ends_in_time_and_the_rest_comes_first_next_time(c, clean, monkeypatch):  # noqa: F811
    assert max(inc.QUICK_END, *inc.QUICK_ENDS.values()) < 120
    me(c, usernames=[f"kimo{i}" for i in range(8)], social={})
    fake(monkeypatch)
    real, limit = inc.call, {"on": True}

    def slow(path, body, seconds=180):
        if path == "/username" and limit["on"]:
            if time.time() + 0.4 > inc._until.get():
                raise inc.Late("There was no time left.")
            time.sleep(0.4)
        return real(path, body, seconds)
    monkeypatch.setattr(inc, "call", slow)
    monkeypatch.setattr(inc, "QUICK_ENDS", {"usernames": 1.0})
    began = time.time()
    scan(c, depth="quick")
    r = inc.load()["results"]["usernames"]
    assert time.time() - began < 10 and r["left"] and len(r["left"]) + len(r["items"]) == 8
    assert inc._due("usernames", inc.targets()["usernames"])[:len(r["left"])] and set(inc._due("usernames", inc.targets()["usernames"])[:len(r["left"])]) == set(r["left"])
    limit["on"] = False
    scan(c, depth="quick")
    r = inc.load()["results"]["usernames"]
    assert not r.get("left") and len(r["items"]) == 8


def test_a_call_waits_no_longer_than_the_scan(monkeypatch):
    seen = {}
    monkeypatch.setattr(inc.httpx, "post", lambda *a, timeout, **k: seen.update(t=timeout) or (_ for _ in ()).throw(inc.httpx.ReadTimeout("x")))
    held = inc._until.set(time.time() + 5)
    try:
        for left in (5, -1):
            inc._until.set(time.time() + left)
            try:
                inc.call("/username", {"username": "kimo"})
                raise AssertionError("no error")
            except inc.Late:
                pass
        assert 3 < seen["t"] <= 5
    finally:
        inc._until.reset(held)


def test_scan_for_everyone(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    pid = c.post("/api/incognito/family", json={"name": "Mari Maasikas", "emails": ["mari@y.com"], "usernames": ["mari"], "agreed": True}).json()["id"]
    asked = fake(monkeypatch)
    scan(c, depth="quick", people=["", pid])
    assert {b["username"] for p, b in asked if p == "/username"} == {"kimo", "mari"} and "/sherlock" not in {p for p, _ in asked}
    d = c.get("/api/incognito").json()
    m = c.get("/api/incognito", params={"person": pid}).json()
    assert d["given"]["usernames"] == 1 and m["given"]["usernames"] == 1 and d["given_all"]["usernames"] == 2
    assert d["given_all"]["emails"] == d["given"]["emails"] + 1 and "companies" in d["given"] and "companies" not in m["given"]


def test_stop(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["kimo"], social={})
    at, free = threading.Event(), threading.Event()

    def wait(path):
        if path == "/sherlock":
            at.set()
            free.wait(10)
        if path == "/stop":
            free.set()
    asked = fake(monkeypatch, wait)
    assert c.post("/api/incognito/stop", json={}).status_code == 200 and not asked  # nothing to stop
    assert c.post("/api/incognito/run", json={"depth": "deep"}).status_code == 200
    assert at.wait(10)
    assert c.post("/api/incognito/stop", json={}).status_code == 200
    done()
    now = {p for p, _ in asked}
    assert "/stop" in now and not {"/maigret", "/mentions"} & now
    assert inc.load()["results"]["usernames"]["items"][0]["sites"]  # what was found stays
    assert c.get("/api/incognito").json()["progress"]["stop"] is True


def test_helper_ends_its_programs(monkeypatch):
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", KEY)
    t = TestClient(check.app, headers={"x-check-key": KEY})
    assert TestClient(check.app).post("/stop", json={}).status_code == 403
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    check._scans.add(p)
    try:
        assert t.post("/stop", json={}).json() == {"stopped": 1}
        assert p.wait(10) != 0
    finally:
        check._scans.discard(p)
        p.poll() is None and p.kill()


def test_passwords_are_counted_only_while_known(c, clean):  # noqa: F811
    vault.create("vault pass 1")
    c.post("/api/vault/save", json={"entries": [{"where": "a", "password": "x1"}, {"where": "b", "password": "x2"}]})
    assert c.get("/api/vault").json()["count"] == 2


def test_fonts_come_from_this_computer(c):  # noqa: F811
    r = c.get("/fonts/Inter-Light.woff2")
    assert r.status_code == 200 and r.content[:4] == b"wOF2" and c.get("/fonts/Inter-Bold.woff2").status_code == 404
    page = c.get("/")
    assert "font-src 'self'" in page.headers["content-security-policy"] and "/style.css" in page.text and "space.css" not in page.text
    css = c.get("/style.css").text
    assert "http" not in css.replace("http://www.w3.org/2000/svg", "")  # nothing is loaded from elsewhere
    assert "prefers-color-scheme:dark" in css
