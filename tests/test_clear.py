"""The Clear button of New Scan: the page is empty again, and what you said about findings is not lost."""
import copy
import time

import pytest
from test_dossier import RESULTS, full, say  # noqa: F401
from test_incognito import ANNA, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import files
from private import incognito as inc

GIT, SHOP = "account/https://github.com/kimo", "account/https://www.shop.ee/u/kimo"


@pytest.fixture()
def marked(full):  # noqa: F811
    with files._lock:  # the shared example must stay as it is
        d = inc.load()
        d["results"] = copy.deepcopy(RESULTS)
        d["results"]["usernames"]["left"] = ["kimo"]
        d["results"]["mailbox"] = {"time": 5, "mails": 3, "boxes": [], "items": [{"host": "club.ee", "name": "Club", "sure": True, "first": "2020-01-01", "last": "2021-01-01", "n": 3, "why": ["welcome"], "emails": ["kim@x.ee"], "most": 3}]}
        inc._save(d)
    assert say(full, ["leak/Shop", GIT, "page/https://news.ee/1"]).status_code == 200 and say(full, [SHOP], "not").status_code == 200
    return full


def clear(c, **k):  # noqa: F811
    return c.post("/api/incognito/clear", json={}, **k)


def test_clear_keeps_what_you_marked(marked):
    was = marked.get("/api/incognito").json()
    assert was["cleared"] == 0 and clear(marked).status_code == 200
    r = marked.get("/api/incognito").json()
    assert r["cleared"] > max(x["time"] for x in r["results"].values())  # so the page shows none of it
    res = r["results"]
    assert [b["name"] for x in res["breaches"]["items"] for b in x["breaches"]] == ["Shop", "Shop"] and not res["google"]["items"] and not res["accounts"]["items"]
    assert [s["url"] for x in res["usernames"]["items"] for s in x["sites"]] == ["https://github.com/kimo"] and "left" not in res["usernames"]
    assert [y["url"] for x in res["mentions"]["items"] for y in x["results"]] == ["https://news.ee/1"]
    assert res["mailbox"] == was["results"]["mailbox"] and res["passwords"] == was["results"]["passwords"]  # not touched
    assert r["marks"] == was["marks"]
    assert {f["key"] for f in r["report"]["findings"]} == {f["key"] for f in was["report"]["findings"]} >= {"leak/Shop", GIT, "page/https://news.ee/1"}  # the dossier has all you kept
    assert r["report"]["unmarked"] < was["report"]["unmarked"]
    assert clear(marked).status_code == 200  # again is no problem


def test_marks_can_still_be_changed(marked):
    clear(marked)
    assert say(marked, [GIT], "gone").status_code == 200 and say(marked, ["leak/Shop"], "").status_code == 200


def test_the_live_view_starts_from_nothing(marked):
    inc._run.update(started=9.0, person="", events=[{"n": 1, "kind": "step", "text": "x", "time": 9}], last=1, parts=[{"id": "google", "state": "done", "done": 1, "total": 1}], errors=["x"])
    clear(marked)
    p = marked.get("/api/incognito/progress").json()
    assert not p["started"] and not p["events"] and not p["parts"] and not p["errors"]


def test_not_during_a_scan(marked, monkeypatch):
    monkeypatch.setitem(inc._run, "running", True)
    r = clear(marked)
    assert r.status_code == 400 and "scan is running" in r.json()["detail"]
    assert inc.load()["results"]["usernames"]["items"][0]["sites"][1:] and not inc.load()["cleared"]


def test_a_page_you_add_afterwards_shows(marked, monkeypatch):
    clear(marked)
    monkeypatch.setattr(inc, "_look", lambda urls, *a, **k: {u: {"on": "yes", "page_title": "Mine"} for u in urls})
    assert marked.post("/api/incognito/page/add", json={"url": "https://new.ee/kim", "value": "me"}).status_code == 200
    d = inc.load()
    assert d["results"]["mentions"]["time"] >= d["cleared"] and time.time() - d["results"]["mentions"]["time"] < 60


def test_only_the_chosen_person(marked):
    who = marked.post("/api/incognito/family", json={**ANNA, "agreed": True}).json()["id"]
    with inc.person(who):
        d = inc.load()
        d["results"] = copy.deepcopy(RESULTS)
        inc._save(d)
    assert marked.post(f"/api/incognito/clear?person={who}", json={}).status_code == 200
    with inc.person(who):
        assert inc.load()["cleared"] and not inc.load()["results"]["google"]["items"]
    assert not inc.load()["cleared"] and inc.load()["results"]["google"]["items"]
