"""Accounts that a tool reports although there is none are left out, and nothing that may be real goes with them."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_incognito import KEY, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from app import check, maigretlog
from app.netguard import FetchError
from private import incognito as inc

PAGE = "<html><head><title>{}</title></head><body><h1>{}</h1></body></html>"


@pytest.fixture()
def web(monkeypatch):
    """web[address] = what it answers: a status, or the title of the page. Everything else shows an account."""
    pages, asked = {}, []

    def fetch(url, **k):
        asked.append(url)
        x = pages.get(url, "Kim's page")
        if isinstance(x, int):
            raise FetchError("no", x)
        return PAGE.format(x, "Welcome").encode(), url
    monkeypatch.setattr(check, "fetch", fetch)
    check._opened.clear()
    yield SimpleNamespace(pages=pages, asked=asked)
    check._opened.clear()


def left(*urls):
    return check._without_nobody([{"site": "x", "url": u, "found": True} for u in urls])[1]


def test_only_a_clear_no_counts(web):
    no = {"https://a.ee/1": 404, "https://a.ee/2": 410, "https://a.ee/3": "Page Not Found · Luma", "https://a.ee/4": "User Not Found! - Plurk", "https://a.ee/5": "404",
          "https://a.ee/6": "This account doesn&#x27;t exist", "https://a.ee/7": "Not found"}
    yes = {"https://b.ee/1": 403, "https://b.ee/2": 0, "https://b.ee/3": 503, "https://b.ee/4": "Just a moment...", "https://b.ee/5": "83749404 - Gitee", "https://b.ee/6": "Lost and found by Kim",
           "https://b.ee/7": "Kim (@notfound) on Forum", "https://dribbble.com/kim": 404}  # Dribbble says that too for an account that is not public
    web.pages.update(no | yes)
    assert left(*no, *yes, "https://c.ee/kim") == sorted(no)
    n = len(web.asked)
    assert left(*no) == sorted(no) and len(web.asked) == n  # Sherlock and Maigret find the same ones: each is opened once
    sites, out = check._without_nobody([{"site": "x", "url": "https://a.ee/1", "found": None}])
    assert sites and not out  # not found by the tool, so there is nothing to check


def test_the_heading_counts_too(monkeypatch):
    check._opened.clear()
    monkeypatch.setattr(check, "fetch", lambda url, **k: (b"<title>Luma</title><h1 class='x'>\n <b>No such user</b></h1>", url))
    assert left("https://a.ee/1") == ["https://a.ee/1"]
    check._opened.clear()


def test_what_was_not_opened_stays(web):
    web.pages["https://a.ee/1"] = 404
    assert check._without_nobody([{"site": "x", "url": "https://a.ee/1", "found": True}], 0)[1] == [] and not web.asked


def test_a_site_that_says_yes_to_all_is_looked_at_again(monkeypatch):
    """Its page for you is compared with the page for a name that nobody has."""
    say = {"named": (b"<title>Kim presentations</title>", b"<title>Presentations</title>"), "echo": (b"<title>Search: kim</title>", None), "same": (b"<title>Sign in</title>", b"<title>Sign in</title>"),
           "robot": (b"<title>Just a moment</title>" + b"x" * 900, b"<title>Hello</title>"), "bigger": (b"<title>Scores</title>" + b"x" * 900, b"<title>Scores</title>"), "gone": (b"<title>Hi</title>", 404),
           "shut": (403, b"<title>Hello</title>"), "news": (b"<title>Fire in town</title>", b"<title>Rain in town</title>"), "none": (b"<title>kim not found: page not found</title>", 404)}

    def fetch(url, **k):
        host, name = url.removeprefix("https://").split(".ee/")
        x = say[host][name != "Kim"]
        if isinstance(x, int):
            raise FetchError("no", x)
        return x or f"<title>Search: {name}</title>".encode(), url
    monkeypatch.setattr(check, "fetch", fetch)
    real, false = check._look_again([{"site": h, "url": f"https://{h}.ee/Kim", "found": True} for h in say] + [{"site": "x", "url": "https://named.ee/", "found": True}], "Kim")
    assert [s["site"] for s in real] == ["named", "bigger", "gone"] and len(false) == 7


def sherlock(monkeypatch, tmp_path, second):
    """Sherlock finds three sites. second(out folder, name): what happens when they are asked about the name that nobody has."""
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", KEY)
    monkeypatch.setattr(check, "OSINT", tmp_path)
    monkeypatch.setattr(check, "WIN", False)
    (tmp_path / "sherlock/bin").mkdir(parents=True)
    (tmp_path / "sherlock/bin/sherlock").write_text("")
    ran = []

    def write(out, name, said):
        (out / f"{name}.csv").write_text("username,name,url_main,url_user,exists\n" + "".join(f"{name},{s},x,https://{s.lower()}.ee/{name},{x}\n" for s, x in said.items()), encoding="utf-8")

    def run(cmd, d, seconds, done=None):
        ran.append([str(x) for x in cmd])
        out = Path(d) / "out"
        out.mkdir(exist_ok=True)
        if cmd[-1] == "kim":
            write(out, "kim", {"Real": "Claimed", "Liar": "Claimed", "Gone": "Claimed", "Nope": "Available"})
        else:
            second(lambda said: write(out, cmd[-1], said))
        return 0, ""
    monkeypatch.setattr(check, "_run", run)
    return ran, TestClient(check.app).post("/sherlock", json={"username": "kim"}, headers={"x-check-key": KEY})


def test_sherlock_is_asked_about_a_name_that_nobody_has(monkeypatch, tmp_path, web):
    web.pages["https://gone.ee/kim"] = 404
    ran, r = sherlock(monkeypatch, tmp_path, lambda say: say({"Real": "Available", "Liar": "Claimed", "Gone": "Unknown"}))
    assert r.json() == {"checked": 4, "sites": [{"site": "Real", "url": "https://real.ee/kim", "found": True}], "nobody": ["https://liar.ee/kim", "https://gone.ee/kim"], "any": ["https://liar.ee/kim"]}
    x = ran[1]
    assert [x[i + 1] for i, a in enumerate(x) if a == "--site"] == ["Real", "Liar", "Gone"] and "kim" not in x[-1] and x[-1].isalpha()


def test_without_that_answer_everything_counts(monkeypatch, tmp_path, web):
    def late(say):
        raise check.HTTPException(504, "It took too long and was stopped.")
    r = sherlock(monkeypatch, tmp_path, late)[1].json()
    assert [s["site"] for s in r["sites"]] == ["Real", "Liar", "Gone"] and r["nobody"] == []


def test_a_stopped_scan_ends_there(monkeypatch, tmp_path, web):
    def stopped(say):
        raise check.HTTPException(409, "The scan was stopped.")
    assert sherlock(monkeypatch, tmp_path, stopped)[1].status_code == 409 and not web.asked


def test_maigret_is_asked_too(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / "silent.json"))
    asked = []

    async def search(*, username, site_dict, output_container):
        asked.append((username, list(site_dict)))
        said = {"real": ["CLAIMED", "AVAILABLE"], "liar": ["CLAIMED", "CLAIMED"], "odd": ["CLAIMED", "UNKNOWN"], "nope": ["AVAILABLE"]}
        for s in site_dict:
            output_container[s] = {"status": SimpleNamespace(status=SimpleNamespace(name=said[s][len(asked) - 1]), error=None), "http_status": 200, "url_user": f"https://{s}.ee/{username}"}
        return output_container
    go = maigretlog.follow(search, str(tmp_path / "progress.json"))
    r = asyncio.run(go(username="kim", site_dict=dict.fromkeys(["real", "liar", "odd", "nope"]), output_container={}))
    assert list(r) == ["real", "odd", "nope"] and json.loads((tmp_path / "anybody.json").read_text()) == {"liar": "https://liar.ee/kim"}
    assert asked[1][1] == ["real", "liar", "odd"] and asked[1][0] != "kim" and len(json.loads((tmp_path / "done.json").read_text())) == 4


# ---------- in a scan

A, B, GIT = "https://forum.example/u/kimo", "https://liar.example/kimo", "https://github.com/kimo"


@pytest.fixture()
def scan(c, clean, monkeypatch):  # noqa: F811
    """scan(sherlock=(found, nobody), maigret=...) runs a deep scan and gives the item of the username."""
    me(c, usernames=["kimo"], social={})
    c.post("/api/incognito/settings", json={"tools": {"sherlock": True, "maigret": True}})
    now = {}

    def call(path, body, seconds=180):
        if path == "/tools":
            return {"sherlock": True, "maigret": True}
        if path == "/username":
            return {"sites": [{"site": "GitHub", "url": GIT, "found": True}], "by_hand": []}
        yes, no = now.get(path[1:], ([], []))
        return {"checked": 1, "sites": [{"site": "S", "url": u, "found": True} for u in yes], "nobody": no}
    monkeypatch.setattr(inc, "call", call)

    def run(**tools):
        now.clear()
        now.update(tools)
        inc._all(["usernames"], depth="deep")
        return c.get("/api/incognito").json()["results"]["usernames"]["items"][0]
    return run


def urls(x):
    return {s["url"] for s in x["sites"] if s["found"] is True}


def test_what_an_earlier_scan_found_goes_too(scan):
    assert urls(scan(sherlock=([A, B], []))) == {GIT, A, B}
    x = scan(sherlock=([A], [B]))
    assert urls(x) == {GIT, A} and list(x["nobody"].values()) == [B] and x["every"] == []
    assert "nobody" not in scan(sherlock=([A], []))


def test_what_you_marked_stays(scan, c):  # noqa: F811
    scan(sherlock=([B], []))
    assert c.post("/api/incognito/mark", json={"keys": ["account/" + B], "value": "me"}).status_code == 200
    x = scan(sherlock=([], [B]))
    assert B in urls(x) and "nobody" not in x


def test_another_tool_can_still_find_it(scan):
    for kinds in ({"sherlock": ([], [A]), "maigret": ([A], [])}, {"sherlock": ([A], []), "maigret": ([], [A])}):
        x = scan(**kinds)
        assert A in urls(x) and "nobody" not in x
    x = scan(sherlock=([], [GIT]))  # and the built-in check asks GitHub itself
    assert GIT in urls(x) and "nobody" not in x


def test_after_the_internet_came_back_it_is_checked_again(scan, monkeypatch):
    real, turns = inc.call, []
    monkeypatch.setattr(inc, "_wait", lambda began: None)

    def call(path, body, seconds=180):
        if path != "/maigret":
            return real(path, body, seconds)
        turns.append(1)
        return {"sites": [{"site": "S", "url": u, "found": True} for u in (A, B)], "gone": True, "done": []} if len(turns) == 1 else {"sites": [{"site": "S", "url": A, "found": True}], "nobody": [B]}
    monkeypatch.setattr(inc, "call", call)
    x = scan()
    assert urls(x) == {GIT, A} and list(x["nobody"].values()) == [B] and len(turns) == 2
