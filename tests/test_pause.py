"""A long scan of usernames when the internet goes away, the most popular sites first, and one preparation for all sites."""
import asyncio
import json
import socket
import ssl
import time
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from test_marks import c, clean, me  # noqa: F401
from test_scanlog import items, said, scan  # noqa: F401

from app import check, maigretlog, watch
from private import incognito as inc

KEY = {"x-check-key": "k" * 40}


@pytest.fixture()
def web(monkeypatch):
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", "k" * 40)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    return TestClient(check.app)


@pytest.fixture()
def fast(monkeypatch):
    monkeypatch.setattr(inc, "NAP", 0)


def everything(on=True):
    with inc.files._lock:
        d = inc.load()
        d["settings"]["tools"]["maigret_all"] = on
        inc._save(d)


def helper(monkeypatch, maigret, online=lambda: True, username=None):
    """The helper as the page meets it, below the waiting."""
    asked = []

    def _call(path, body, seconds):
        asked.append((path, body))
        if path == "/tools":
            return {"sherlock": True, "maigret": True}
        if path == "/online":
            return {"online": online()}
        if path == "/username":
            return username(body["username"]) if username else {"sites": [{"site": "GitHub", "url": "https://github.com/" + body["username"], "found": True}], "by_hand": []}
        if path == "/sherlock":
            return {"checked": 5, "sites": []}
        return maigret(body) if path == "/maigret" else {}
    monkeypatch.setattr(inc, "_call", _call)
    return asked


# ---------- the most popular sites first

def found(u, *names):
    return [{"site": n, "url": f"https://{n}.com/{u}", "found": True} for n in names]


def test_the_most_popular_sites_come_first(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    everything()

    def maigret(b):
        return {"sites": found(b["username"], "small"), "skipped": 7, "gone": False, "done": []} if b["all"] else {"sites": found(b["username"], "big"), "skipped": 0, "gone": False, "done": ["big", "other"]}
    asked = helper(monkeypatch, maigret)
    scan()
    assert [(p, b["username"], b.get("all")) for p, b in asked if p not in ("/tools", "/stop")] == [
        ("/username", "one", None), ("/sherlock", "one", None), ("/maigret", "one", False), ("/username", "two", None), ("/sherlock", "two", None), ("/maigret", "two", False),
        ("/maigret", "one", True), ("/maigret", "two", True)]
    assert [b["leave"] for p, b in asked if p == "/maigret"] == [[], [], ["big", "other"], ["big", "other"]]
    rows, left = items()
    assert not left and all({s["site"] for s in x["sites"]} == {"GitHub", "big", "small"} and x["checked"]["Maigret"] == "over 10,000 sites without 7 that did not answer the last times" and not {"rest", "leave", "failed"} & set(x) for x in rows.values())
    p = inc.progress()
    assert p["done"] == p["total"] == 4 and not p["errors"] and p["live"]["accounts"] == 6
    t = said()
    assert "Usernames: 2 of 2 done" in t and any(x.startswith("Username 2 of 2 (two, the most popular sites) is done") for x in t) and any(x.startswith("Username 2 of 2 (two) is done") and "3 accounts found, 3 of them new" in x for x in t)


def test_one_round_with_500_sites(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one"], social={})
    everything(False)
    asked = helper(monkeypatch, lambda b: {"sites": [], "skipped": 0, "gone": False, "done": ["big"]})
    scan()
    assert [b["all"] for p, b in asked if p == "/maigret"] == [False] and items()[1] == []


def test_stopped_after_the_first_round(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three"], social={})
    everything()

    def maigret(b):
        if b["all"] and b["username"] == "two":
            inc.stop()
            raise inc.files.Bad("The scan was stopped.")
        return {"sites": found(b["username"], "small" if b["all"] else "big"), "skipped": 0, "gone": False, "done": ["big"]}
    helper(monkeypatch, maigret)
    scan()
    rows, left = items()
    assert left == ["two", "three"] and {u: {s["site"] for s in x["sites"]} for u, x in rows.items()} == {"one": {"GitHub", "big", "small"}, "two": {"GitHub", "big"}, "three": {"GitHub", "big"}}
    assert rows["three"]["checked"]["Maigret"] == "500 sites" and "Usernames: 1 of 3 done, 2 left for the next scan" in said()


def test_what_failed_in_the_first_round_is_done_in_the_second(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one"], social={})
    everything()

    def maigret(b):
        if not b["all"]:
            raise inc.files.Bad("Maigret did not finish.")
        return {"sites": found("one", "small"), "skipped": 0, "gone": False, "done": []}
    asked = helper(monkeypatch, maigret)
    scan()
    rows, left = items()
    assert not left and rows["one"]["errors"] == [] and [(b["all"], b["leave"]) for p, b in asked if p == "/maigret"] == [(False, []), (True, [])]


# ---------- the internet goes away

def test_the_scan_waits_and_goes_on_where_it_was(c, said, fast, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    everything(False)
    back, n = iter([False, False, True, False, True, True]), []

    def maigret(b):
        n.append((b["username"], tuple(b["leave"])))
        if len(n) == 1:
            return {"sites": found("one", "first"), "skipped": 0, "gone": True, "done": ["first", "nothing"]}
        return {"sites": found(b["username"], "later"), "skipped": 0, "gone": False, "done": []}
    asked = helper(monkeypatch, maigret, lambda: next(back))
    scan()
    assert n == [("one", ()), ("one", ("first", "nothing")), ("two", ())] and sum(p == "/online" for p, _ in asked) == 6
    rows, left = items()
    assert not left and {s["site"] for s in rows["one"]["sites"]} == {"GitHub", "first", "later"} and not rows["one"]["errors"]
    t = said()
    assert "The internet is gone, while at username 1 of 2. The scan waits until it is back" in t and any(x.startswith("The internet is back after") for x in t)
    assert t.count("No internet. The scan waits and goes on by itself when it is back") == 1 and "Usernames: 2 of 2 done" in t and not any("second try" in x for x in t)


def test_every_question_waits(c, said, fast, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    everything(False)
    tries = []

    def username(u):
        tries.append(u)
        if len(tries) < 3:
            raise inc.NoInternet("There is no internet.")
        return {"sites": found(u, "GitHub"), "by_hand": []}
    helper(monkeypatch, lambda b: {"sites": []}, username=username)
    scan()
    assert tries == ["one", "one", "one", "two"] and items()[1] == []


def test_away_again_and_again(c, said, fast, monkeypatch):  # noqa: F811
    me(c, usernames=["one"], social={})
    everything(False)
    helper(monkeypatch, lambda b: {"sites": [], "skipped": 0, "gone": True, "done": ["x"]})
    scan()
    rows, left = items()
    assert left == ["one"] and rows["one"]["errors"] == ["Maigret: The internet went away again and again."]


def test_stop_while_it_waits(c, said, fast, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    everything()
    helper(monkeypatch, lambda b: {"sites": found("one", "first"), "skipped": 0, "gone": True, "done": ["first"]}, lambda: inc.stop())
    scan()
    rows, left = items()
    assert left == ["one", "two"] and {s["site"] for s in rows["one"]["sites"]} == {"GitHub", "first"}


def test_no_internet_for_too_long(c, said, fast, monkeypatch):  # noqa: F811
    me(c, usernames=["one"], social={})
    monkeypatch.setattr(inc, "LONGEST", -1)
    helper(monkeypatch, lambda b: {"sites": [], "gone": True, "done": []})
    scan()
    assert "There was no internet for" in inc.progress()["errors"][0]


def test_only_a_long_scan_asks_the_helper_to_look(monkeypatch):
    sent = []

    def post(url, json, headers, timeout, trust_env):
        sent.append(headers)
        return NS(status_code=200, headers={}, json=lambda: {}, text="")
    monkeypatch.setattr(inc.httpx, "post", post)
    inc._waits.set(False)
    inc._call("/tools", {}, 5)
    was = inc._waits.set(True)
    try:
        inc._call("/tools", {}, 5)
        monkeypatch.setattr(inc.httpx, "post", lambda *a, **k: NS(status_code=503, headers={"x-no-internet": "1"}, text="{}"))
        with pytest.raises(inc.NoInternet):
            inc._call("/username", {}, 5)
    finally:
        inc._waits.reset(was)
    assert "x-scan" not in sent[0] and sent[1]["x-scan"] == "1"


# ---------- the helper

def test_the_helper_says_when_the_internet_is_gone(web, monkeypatch):
    up, looked = [True], []
    monkeypatch.setattr(maigretlog, "online", lambda: looked.append(1) or up[0])
    answers = {"ok": True}

    def site(u):
        watch.web(time.time(), url="https://x", **({"status": 404} if answers["ok"] else {"error": "Cannot find x"}))
        return False if answers["ok"] else None
    monkeypatch.setattr(check, "SITES", [(f"S{i}", "https://x/{u}", site) for i in range(9)])
    go = lambda **h: web.post("/username", json={"username": "kim"}, headers={**KEY, **h})  # noqa: E731
    assert go(**{"x-scan": "1"}).status_code == 200 and not looked  # everything answered: no need to look
    answers["ok"], up[0] = False, False
    assert go().status_code == 200 and not looked  # not a long scan
    r = go(**{"x-scan": "1"})
    assert r.status_code == 503 and r.headers["x-no-internet"] == "1" and looked
    up[0] = True
    assert go(**{"x-scan": "1"}).status_code == 200  # the sites are down, not the internet
    assert web.post("/online", json={}, headers=KEY).json() == {"online": True} and web.post("/online", json={}).status_code == 403


def test_maigret_through_the_helper(web, monkeypatch, tmp_path):
    seen, gone = [], [True]

    def run(cmd, d, seconds, done=None):
        p = check.Path(d)
        seen.append((json.loads((p / "leave.json").read_text()) if (p / "leave.json").is_file() else None, "-a" in cmd))
        (p / "out").mkdir()
        (p / "out" / "report_kim_simple.json").write_text(json.dumps({"Big": {"status": {"status": "Claimed", "url": "https://big.com/kim"}}}))
        (p / "progress.json").write_text(json.dumps({"skipped": 3, "gone": gone[0]}))
        (p / "done.json").write_text(json.dumps(["Big", "Other"]))
        watch.reached(lost=1)
        return 0, ""
    monkeypatch.setattr(check, "_run", run)
    monkeypatch.setattr(check, "_need", lambda t: tmp_path / t)
    monkeypatch.setattr(maigretlog, "online", lambda: False)
    go = lambda **b: web.post("/maigret", json={"username": "kim", **b}, headers={**KEY, "x-scan": "1"}).json()  # noqa: E731
    r = go(all=True, leave=["A"])
    assert r["gone"] and r["done"] == ["Big", "Other"] and r["skipped"] == 3 and r["sites"][0]["url"] == "https://big.com/kim"  # what it found is not thrown away
    gone[0] = False
    assert go(all=True)["done"] == [] and go()["done"] == ["Big", "Other"]
    assert seen == [(["A"], True), (None, True), (None, False)]


def test_is_the_internet_there(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("fresh", maigretlog.__file__)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)  # conftest took the real one away
    names, say, reach = [], [socket.EAI_NONAME], [True]

    def look(host, *a):
        names.append(host)
        raise socket.gaierror(say[0], "")

    def connect(at, wait):
        if not reach[0]:
            raise OSError
        return NS(close=lambda: None)
    monkeypatch.setattr(m, "socket", NS(getaddrinfo=look, create_connection=connect, gaierror=socket.gaierror, AF_INET=2, SOCK_STREAM=1, EAI_NONAME=socket.EAI_NONAME))
    assert m.online() and m.online() and len(set(names)) == len(names)  # never the same name twice
    say[0] = socket.EAI_AGAIN
    assert not m.online()
    say[0], reach[0] = socket.EAI_NONAME, False
    assert not m.online()
    monkeypatch.setattr(m.socket, "getaddrinfo", lambda *a: time.sleep(1))
    assert not m.online(0.05)


# ---------- Maigret itself

def site(name, http=0):
    return {"status": NS(status=NS(name=name), error=None), "http_status": http}


def test_it_stops_as_soon_as_the_internet_is_gone(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / "home" / "silent.json"))
    up, cut = [True], []
    monkeypatch.setattr(maigretlog, "online", lambda: up[0])

    async def search(*, site_dict, output_container):
        try:
            for i, k in enumerate(site_dict):
                output_container[k] = site("CLAIMED", 200) if i < 50 else site("UNKNOWN")
                if i == 400:
                    await asyncio.sleep(0.1)
                    up[0] = False
                await asyncio.sleep(0 if i % 20 else 0.001)
        except asyncio.CancelledError:
            cut.append(len(output_container))
            raise
        return output_container
    (tmp_path / "leave.json").write_text(json.dumps(["s1", "s2", "unknown"]))
    got = {}
    r = asyncio.run(maigretlog.follow(search, str(tmp_path / "progress.json"), 9, 0.01)(site_dict={f"s{i}": 1 for i in range(100_000)}, output_container=got))
    assert r is got and 401 <= cut[0] < 100_000 and "s1" not in got  # many silent sites alone did not end it
    x = json.loads((tmp_path / "progress.json").read_text())
    assert x["gone"] and x["before"] == 2 and x["all"] == 99_998 and "2 done before" in check._answers(tmp_path) and check._answers(tmp_path).endswith("; it stopped because the internet was gone")
    assert json.loads((tmp_path / "done.json").read_text()) == [] and not maigretlog.silent()  # silent ones are asked again, and not held against them. So are those that found an account: nobody could check if they say that to everybody


def test_all_sites_are_done_when_it_ends_well(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / "home" / "silent.json"))

    async def search(*, site_dict, output_container):
        output_container.update({k: site("UNKNOWN" if k == "a" else "AVAILABLE") for k in site_dict})
        return output_container
    asyncio.run(maigretlog.follow(search, str(tmp_path / "progress.json"))(site_dict=dict.fromkeys("abcdef"), output_container={}))
    assert json.loads((tmp_path / "done.json").read_text()) == list("abcdef")


def test_somebody_else_who_ends_it_still_can(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / "silent.json"))
    ended = []

    async def search(*, site_dict, output_container):
        try:
            await asyncio.sleep(9)
        except asyncio.CancelledError:
            ended.append(1)
            raise

    async def go():
        t = asyncio.ensure_future(maigretlog.follow(search, str(tmp_path / "progress.json"))(site_dict={"a": 1, "b": 1}, output_container={}))
        await asyncio.sleep(0.05)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
        await asyncio.sleep(0)
    asyncio.run(go())
    assert ended == [1]


def test_one_preparation_for_all_sites(tmp_path):
    once = maigretlog.Once(ssl)
    a, b = once.create_default_context(), once.create_default_context()
    a.check_hostname = False
    a.verify_mode = once.CERT_NONE
    assert a is b and once.given == 2 and once.SSLError is ssl.SSLError
    assert once.create_default_context(ssl.Purpose.CLIENT_AUTH) is not a and ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED  # nobody else gets it
    (tmp_path / "progress.json").write_text(json.dumps({"all": 200, "done": 200, "skipped": 0, "found": 0, "absent": 200, "unsure": 0, "why": {}, "http": {}, "each": True}))
    assert "certificates are loaded for every site again" in check._answers(tmp_path)


def test_a_quarter_more_memory():
    assert "MemoryMax=1875M" in (check.Path(check.__file__).parent.parent / "system" / "incognito-check.service").read_text(encoding="utf-8")
