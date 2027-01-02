"""What the System log says about a long scan of many usernames: how far it came, how the websites answered, and why it ended."""
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from test_marks import c, clean, me  # noqa: F401

from app import check, maigretlog, watch
from private import awake
from private import incognito as inc
from private import log, scanlog


@pytest.fixture()
def said(c, clean, monkeypatch):  # noqa: F811
    monkeypatch.setattr(log, "_ask", {"on": False})
    monkeypatch.setattr(scanlog, "_pulse", {})
    log._new.clear()
    scanlog._file().unlink(missing_ok=True)
    yield lambda: [x["text"] for x in list(log._new)]
    scanlog._over.set()
    scanlog._file().unlink(missing_ok=True)


def helper(monkeypatch, maigret=lambda u: {"sites": []}, username=None):
    def call(path, body, seconds=180):
        if path == "/tools":
            return {"sherlock": False, "maigret": True}
        if path == "/username":
            return username(body["username"]) if username else {"sites": [{"site": "GitHub", "url": "https://github.com/" + body["username"], "found": True}], "by_hand": []}
        return maigret(body["username"]) if path == "/maigret" else {}
    monkeypatch.setattr(inc, "call", call)


def scan(depth="deep"):
    inc.start(["usernames"], depth=depth)
    for _ in range(300):
        if not inc._run["running"]:
            return
        time.sleep(0.02)
    raise AssertionError("it goes on")


def test_a_whole_scan(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three", "with space"], social={})
    with inc.files._lock:
        d = inc.load()
        d["settings"]["skip"] = {"usernames": ["three"]}
        d["settings"]["tools"]["maigret_all"] = True
        inc._save(d)
    helper(monkeypatch)
    scan()
    t = said()
    assert "Usernames: 2 of 3 will be checked, 1 unticked, 1 more cannot be searched because of a space or another character that websites do not take. Sherlock: yes. Maigret: over 10,000 sites" in t
    assert any(x.startswith("Username 1 of 2 (one) is done after") and "1 accounts found, 1 of them new" in x for x in t) and "Usernames: 2 of 2 done" in t
    assert not scanlog._file().exists() and t[-1].startswith("Deep Scan finished after")


def test_usernames_left_out_are_mentioned(c, said):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    for change, why in (({"scope": ["emails"]}, "Usernames is switched off under Look for"), ({"skip": {"usernames": ["one", "two"]}}, "all 2 are unticked")):
        with inc.files._lock:
            d = inc.load()
            d["settings"].update({"scope": list(inc.SCOPE), "skip": {}, **change})
            inc._save(d)
        scanlog.plan(["breaches"], "deep")
        assert said()[-1] == "Usernames are not part of this scan: " + why


def test_who_stopped_it(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three"], social={})

    def maigret(u):
        if u == "two":
            assert c.post("/api/incognito/stop", json={"how": "keyboard"}, headers={"user-agent": "Mozilla/5.0 (X11) Gecko Firefox/140.0"}).status_code == 200
            raise inc.files.Bad("The scan was stopped.")
        return {"sites": []}
    helper(monkeypatch, maigret)
    scan()
    t = said()
    assert "Usernames: 1 of 3 done, 2 left for the next scan" in t and any(x.startswith("Username 2 of 3 (two) was cut short") for x in t) and not any("Username 3" in x for x in t)
    assert t[-1].startswith("Deep Scan was stopped after") and t[-1].endswith("the Stop button on the page was pressed with the keyboard, in Firefox")
    assert c.post("/api/incognito/stop", json={}).status_code == 200  # a page from before


def items():
    r = inc.load()["results"]["usernames"]
    return {x["username"]: x for x in r["items"]}, r.get("left", [])


def test_what_failed_is_tried_again_at_the_end(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three"], social={})
    asked = []

    def username(u):
        asked.append(("built-in", u))
        if u == "three" and asked.count(("built-in", u)) == 1:
            raise inc.files.Bad("The check failed.")
        return {"sites": [{"site": "GitHub", "url": f"https://github.com/{u}", "found": True}], "by_hand": []}

    def maigret(u):
        asked.append(("maigret", u))
        if u == "one" and asked.count(("maigret", u)) == 1:
            raise inc.files.Bad("Maigret did not finish. it was ended because the memory of the online helper ran out")
        return {"sites": [{"site": "Vimeo", "url": f"https://vimeo.com/{u}", "found": True}], "skipped": 2900}
    helper(monkeypatch, maigret, username)
    scan()
    assert asked == [("built-in", "one"), ("maigret", "one"), ("built-in", "two"), ("maigret", "two"), ("built-in", "three"), ("maigret", "one"), ("built-in", "three"), ("maigret", "three")]
    rows, left = items()
    assert not left and set(rows) == {"one", "two", "three"} and all({s["site"] for s in x["sites"]} == {"GitHub", "Vimeo"} and not x["errors"] and not any(s.get("old") for s in x["sites"]) and "failed" not in x for x in rows.values())
    assert rows["one"]["checked"]["Maigret"] == "500 sites without 2,900 that did not answer the last times"
    t = said()
    assert "Usernames: 2 of 3 did not work completely and are tried once more" in t and "Usernames: 3 of 3 done" in t
    assert any(x.startswith("Username 1 of 3 (one) is not complete") for x in t) and any(x.startswith("Username 1 of 3 (one, second try) is done") for x in t)
    p = inc.progress()
    assert p["done"] == p["total"] and not p["errors"]


def test_what_fails_twice_comes_first_next_time(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three"], social={})

    def maigret(u):
        if u == "two":
            raise inc.files.Bad("Maigret did not finish.")
        return {"sites": []}
    helper(monkeypatch, maigret)
    scan()
    rows, left = items()
    assert left == ["two"] and rows["two"]["errors"] == ["Maigret: Maigret did not finish."] and rows["two"]["sites"] and len(rows) == 3
    assert "Usernames: 2 of 3 done, 1 left for the next scan" in said() and inc._due("usernames", ["one", "two", "three"])[0] == "two"


def test_stop_during_the_second_try(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    n = []

    def maigret(u):
        n.append(u)
        if len(n) == 3:
            inc.stop()
        if u == "one":
            raise inc.files.Bad("It did not finish.")
        return {"sites": []}
    helper(monkeypatch, maigret)
    scan()
    rows, left = items()
    assert n == ["one", "two", "one"] and left == ["one"] and rows["one"]["sites"] and set(rows) == {"one", "two"}


def test_two_in_a_row_end_the_check(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two", "three", "four"], social={})

    def username(u):
        if u != "one":
            raise inc.files.Bad("The check failed.")
        return {"sites": [], "by_hand": []}
    helper(monkeypatch, username=username)
    scan()
    assert any("Username 3 of 4 (three) ended the check of all usernames" in x and "1 were not reached: Bad: The check failed." in x for x in said())
    assert items()[1] == ["two", "three", "four"]


def test_big_sites_you_are_not_on(c, clean):  # noqa: F811
    me(c, usernames=["one"], social={})
    with inc.files._lock:
        d = inc.load()
        d["results"]["usernames"] = {"time": 5, "items": [{"username": "one", "sites": [], "by_hand": [{"site": "X", "url": "https://x.com/one"}, {"site": "TikTok", "url": "https://www.tiktok.com/@one"}]}]}
        inc._save(d)
    say = lambda urls, yes=True: c.post("/api/incognito/absent", json={"urls": urls, "absent": yes})  # noqa: E731
    assert say(["https://x.com/one"]).json() == {"absent": ["https://x.com/one"]}
    assert say(["https://www.tiktok.com/@one"]).status_code == 200
    got = c.get("/api/incognito").json()
    assert got["absent"] == ["https://x.com/one", "https://www.tiktok.com/@one"] and not got["marks"]  # not a judgement about an account
    assert say(["https://evil.example/one"]).status_code == 400
    assert say(["https://x.com/one"], False).json() == {"absent": ["https://www.tiktok.com/@one"]}
    with inc.files._lock:
        d = inc.load()
        d["results"]["usernames"]["items"][0]["by_hand"].pop()
        inc._save(d)
    assert say(["https://x.com/one"]).json() == {"absent": ["https://x.com/one"]}  # nothing stays about what is gone


def test_dead_sites_are_left_out_for_a_while(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / ".maigret" / "silent.json"))
    seen, dead, day = [], {"dead"}, [1_800_000_000.0]
    monkeypatch.setattr(maigretlog, "time", NS(time=lambda: day[0]))

    async def search(*, site_dict, output_container):
        seen.append(set(site_dict))
        for k in site_dict:
            name, http = ("UNKNOWN", 0) if k in dead else ("UNKNOWN", 403) if k == "refuses" else ("ILLEGAL", "") if k == "picky" else ("AVAILABLE", 404)
            output_container[k] = {"status": NS(status=NS(name=name), error=None), "http_status": http}
        return output_container
    every = [*"abcdefgh", "dead", "refuses", "picky"]

    def go():
        asyncio.run(maigretlog.follow(search, str(tmp_path / "progress.json"), 9)(site_dict=dict.fromkeys(every), output_container={}))
    for _ in range(3):
        go()
    assert all(s == set(every) for s in seen)
    go()
    assert seen[-1] == set(every) - {"dead"} and json.loads((tmp_path / "progress.json").read_text())["skipped"] == 1
    assert "10 of 10 sites checked (1 more left out, they gave no answer the last times)" in check._answers(tmp_path)
    day[0] += 15 * 86400
    go()
    go()
    assert "dead" in seen[-2] and "dead" not in seen[-1]  # tried again, still silent
    day[0] += 15 * 86400
    dead.clear()
    go()
    assert maigretlog.silent() == {}  # it is back
    dead.update("abcdef")
    go()
    assert maigretlog.silent() == {}  # so many at once: the internet here was gone
    (tmp_path / ".maigret" / "silent.json").write_text("[broken")
    go()
    assert seen[-1] == set(every)


@pytest.mark.parametrize("told, boot, why", [(True, "a", "an update or a restart"), (True, "b", "restarted or turned off"), (False, "b", "without warning, for example a power cut"), (False, "a", "crashed, ran out of memory")])
def test_a_scan_that_was_cut_off(said, monkeypatch, told, boot, why):
    monkeypatch.setattr(scanlog, "_boot", lambda: "a")
    monkeypatch.setitem(inc._run, "running", True)
    monkeypatch.setitem(inc._run, "started", time.time())
    monkeypatch.setitem(inc._run, "depth", "deep")
    monkeypatch.setattr(watch, "memory", lambda: {"now": 200 << 20, "peak": 300 << 20, "most": 800 << 20, "killed": 0})
    scanlog._at.update(told=False)
    scanlog.at("username 5 of 30")
    if told:
        scanlog.told_to_stop()
        assert "at username 5 of 30" in said()[-1]
    monkeypatch.setattr(scanlog, "_boot", lambda: boot)
    scanlog.cut_off()
    assert "The last scan was cut off (Deep Scan" in said()[-1] and "at username 5 of 30" in said()[-1] and why in said()[-1] and "the page 200 of 800 MB, at most 300" in said()[-1]
    n = len(said())
    scanlog.cut_off()
    assert len(said()) == n  # said once


def test_ubuntu_is_kept_awake_through_a_file(clean, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(awake, "FRESH", 0.02)
    a = awake.Awake()
    f = awake._file()
    assert f.is_file() and a.poll() is None
    f.write_text("old")
    time.sleep(0.3)
    assert f.read_text() != "old"  # kept fresh
    monkeypatch.setattr(awake, "HELD", tmp_path / "on")
    monkeypatch.setattr(scanlog, "os", NS(name="posix"))
    monkeypatch.setattr(scanlog, "sys", NS(platform="linux"))
    assert "run the installer again" in scanlog.awake(a)
    (tmp_path / "on").touch()
    assert scanlog.awake(a) == ""
    a.terminate()
    assert not f.exists() and a.poll() == 0 and scanlog.awake(a) == "it was not asked"
    root = Path(__file__).parent.parent
    service, path = (root / "system/incognito-awake.service").read_text(), (root / "system/incognito-awake.path").read_text()
    assert "PathChanged=/var/lib/incognito/awake\n" in path and "/var/lib/incognito/awake -mmin" in service and "/run/incognito-awake/on" in service


def test_looks_at_a_running_scan(said, monkeypatch):
    monkeypatch.setitem(inc._run, "running", True)
    monkeypatch.setitem(inc._run, "started", time.time())
    monkeypatch.setitem(inc._awake, "proc", None)
    now = {"memory": {"now": 1400 << 20, "peak": 0, "most": 1500 << 20, "killed": 2}, "running": [{"name": "maigret", "seconds": 300, "note": "7,000 of 10,000 sites checked"}]}
    monkeypatch.setattr(scanlog, "ask", lambda: now)
    scanlog.at("username 3 of 30")
    scanlog.look(1, 60)
    assert "could not be asked to stay awake during the scan (it was not asked)" in said()[-1]
    n = len(said())
    scanlog.look(2, 61)
    assert len(said()) == n
    scanlog.look(3, 7260)
    assert "stood still for 2 h 0 min, while at username 3 of 30" in said()[-1]
    monkeypatch.setattr(scanlog, "ask", lambda: None)
    scanlog.look(4, 60)
    assert "does not answer, while at username 3 of 30" in said()[-1] and "1,400 of 1,500 MB, 2 programs ended because it ran out" in said()[-1]
    n = len(said())
    scanlog.look(6, 60)
    assert len(said()) == n  # said once, not every minute
    monkeypatch.setattr(scanlog, "ask", lambda: now)
    scanlog.look(10, 60)
    assert said()[-2] == "The online helper answers again" and "Still at username 3 of 30" in said()[-1] and "maigret for 5 min, 7,000 of 10,000 sites checked" in said()[-1]


def test_a_note_never_stops_a_scan(c, said, monkeypatch):  # noqa: F811
    me(c, usernames=["one"], social={})
    helper(monkeypatch)

    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(scanlog.biz, "_write", lambda p, text, real=scanlog.biz._write: broken() if p == scanlog._file() else real(p, text))
    scan()
    assert "Usernames: 1 of 1 done" in said()


def test_maigret_is_counted_and_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(maigretlog, "SILENT", str(tmp_path / "home" / "silent.json"))
    def site(name, error="", http=200):
        return {"status": NS(status=NS(name=name), error=NS(type=error) if error else None), "http_status": http}
    all_ = {"a": site("CLAIMED"), "b": site("AVAILABLE", http=404), "c": site("UNKNOWN", "Request timeout", 0), "d": site("UNKNOWN", "Rate limited", 429), "e": site("ILLEGAL")}

    async def search(*, site_dict, output_container):
        output_container.update(all_)
        await asyncio.sleep(0.05)
        if "stop" in site_dict:
            raise KeyboardInterrupt
        return output_container
    p = tmp_path / "progress.json"
    got = asyncio.run(maigretlog.follow(search, str(p), 0.01)(site_dict=dict.fromkeys("abcdefg"), output_container={}))
    assert got == all_
    assert {k: v for k, v in json.loads(p.read_text()).items() if k not in ("seconds", "mb")} == {
        "all": 7, "skipped": 0, "done": 5, "found": 1, "absent": 1, "unsure": 3, "why": {"Request timeout": 1, "Rate limited": 1, "illegal": 1}, "http": {"429": 1}}
    assert check._answers(tmp_path).startswith("5 of 7 sites checked: 1 found, 1 not there, 3 without a clear answer (Request timeout 1, Rate limited 1, username not allowed there 1), refusals by number: 429 x 1")
    p.write_text("[1]")
    assert check._answers(tmp_path) == "" == check._answers(tmp_path / "none")


def test_memory_as_linux_counts_it(tmp_path, monkeypatch):
    at = tmp_path / "sys/fs/cgroup/system.slice/x.service"
    at.mkdir(parents=True)
    (tmp_path / "proc/self").mkdir(parents=True)
    (tmp_path / "proc/self/cgroup").write_text("0::/system.slice/x.service\n")
    for k, v in {"memory.current": "100\n", "memory.max": "max\n", "memory.events": "low 0\noom 3\noom_kill 2\noom_group_kill 0\n"}.items():
        (at / k).write_text(v)
    monkeypatch.setattr(watch, "Path", lambda p: tmp_path / p.lstrip("/"))
    assert watch.memory() == {"now": 100, "peak": 0, "most": 0, "killed": 2}
    before = {"killed": 1}
    monkeypatch.setattr(check.watch, "memory", lambda n=iter([{"killed": 1}] + [{"killed": 2}] * 9): next(n))
    code, text = check._run([sys.executable, "-c", "import sys; sys.exit('KeyError: an old one')"], tmp_path, 30)
    assert code == 1 and text.splitlines()[-1] == "it was ended because the memory of the online helper ran out"  # not the last thing it happened to print
    monkeypatch.undo()
    monkeypatch.setattr(watch, "Path", lambda p: tmp_path / p.lstrip("/"))
    assert "memory of the online helper ran out" in check._note(tmp_path, before, -9) and "signal 9" in check._note(tmp_path, {"killed": 2}, -9) and check._note(tmp_path, {"killed": 2}, 0) == ""
    (tmp_path / "proc/self/cgroup").unlink()
    assert watch.memory() == {}


def test_the_helper_that_started_again_is_noted_once(said, monkeypatch):
    log._place().parent.mkdir(parents=True, exist_ok=True)
    log._place().write_text(json.dumps({"boot": "old", "last": 5}))
    monkeypatch.setattr(log.httpx, "post", lambda *a, **k: NS(status_code=200, json=lambda: {"boot": "new", "started": time.time(), "rows": [], "last": 0, "more": False}))
    for _ in range(3):
        log._collect()
    assert sum("started again" in x for x in said()) == 1
    log._place().unlink()


def test_the_helper_that_started_again(said, monkeypatch):
    monkeypatch.setattr(log.httpx, "post", lambda *a, **k: NS(status_code=200, json=lambda: {"boot": "new", "started": time.time(), "rows": [], "last": 0, "more": False}))
    monkeypatch.setattr("private.business._load", lambda p, empty, real=log.files: {"boot": "old", "last": 5})
    monkeypatch.setitem(inc._run, "running", True)
    monkeypatch.setitem(inc._run, "started", time.time() - 60)
    log._collect()
    assert "The online helper started again at" in said()[-1] and "in the middle of a scan" in said()[-1]
    monkeypatch.setitem(inc._run, "started", time.time() + 60)  # it was before this scan, for example by an update
    log._collect()
    assert "The online helper started again at" in said()[-1] and "scan" not in said()[-1] and not log._new[-1].get("bad")
