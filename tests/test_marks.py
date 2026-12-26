"""Only you mark a finding. A scan never changes what you said, and what is new is unmarked."""
import time

import pytest
from test_incognito import clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import incognito as inc

A, B = "https://www.forum.example/profile/kimo", "https://forum.example/u/kimo"  # one account, as two tools write it


@pytest.fixture()
def scan(c, clean, monkeypatch):  # noqa: F811
    """scan(sherlock=[...], maigret=[...]) runs a deep scan of the usernames and gives {address: (mark, state, found again)} as the page shows it."""
    me(c, usernames=["kimo"], social={})
    c.post("/api/incognito/settings", json={"tools": {"sherlock": True, "maigret": True}})
    now = {}

    def call(path, body, seconds=180):
        row = lambda us: [{"site": "Forum", "url": u, "found": True} for u in us]  # noqa: E731
        return {"/tools": {"sherlock": True, "maigret": True}, "/username": {"sites": row(now.get("built_in", [])), "by_hand": []}, "/sherlock": {"checked": 1, "sites": row(now.get("sherlock", []))},
                "/maigret": {"sites": row(now.get("maigret", []))}}[path]
    monkeypatch.setattr(inc, "call", call)

    def run(**tools):
        now.clear()
        now.update(tools)
        inc._all(["usernames"], depth="deep")
        return shown(c)
    return run


def shown(c):  # noqa: F811
    d = c.get("/api/incognito").json()
    urls = [s["url"] for x in d["results"]["usernames"]["items"] for s in x["sites"] if s["found"] is True]
    return {u: (d["marks"].get("account/" + u, ""), d["state"].get("account/" + u, ""), "account/" + u in d["back"]) for u in urls}


def say(c, url, value):  # noqa: F811
    assert c.post("/api/incognito/mark", json={"keys": ["account/" + url], "value": value}).status_code == 200
    time.sleep(0.03)  # the scan must begin after you said so, and the clock of Windows is coarse


def test_new_and_found_again_stay_unmarked(scan):
    for _ in range(3):
        assert scan(sherlock=[A]) == {A: ("", "", False)}


def test_removed_stays_removed(scan, c):  # noqa: F811
    scan(sherlock=[A])
    say(c, A, "gone")
    for _ in range(3):
        assert scan(sherlock=[A]) == {A: ("gone", "", True)}  # it says that it was found again, and leaves the rest to you
    r = c.get("/api/incognito").json()["report"]
    assert [x["title"] for x in r["removed"]] == ["Forum"] and any(t["key"].startswith("back/") for t in r["tasks"])


def test_the_reported_case(scan, c):  # noqa: F811
    scan(sherlock=[A])
    say(c, A, "gone")
    both = {"built_in": [B], "sherlock": [A]}
    assert scan(**both) == {A: ("gone", "", True)}  # was: unmarked, under the other address
    say(c, A, "not")
    assert scan(**both) == scan(**both) == {}  # was: marked correct, "Found again"
    assert set(inc.load()["marks"].values()) == {"not"} and not inc.load()["back"]


def test_only_a_fresh_find_is_found_again(scan, c):  # noqa: F811
    scan(sherlock=[A])
    say(c, A, "gone")
    assert scan() == scan(built_in=[A]) == {A: ("gone", "", False)}  # not found, or only by the quick check, which is often wrong
    assert inc.load()["results"]["usernames"]["items"][0]["sites"][0]["old"] is True
    scan(sherlock=[A])
    assert "old" not in inc.load()["results"]["usernames"]["items"][0]["sites"][0]


def test_correct_and_old_stay(scan, c):  # noqa: F811
    scan(sherlock=[A])
    say(c, A, "me")
    c.post("/api/incognito/state", json={"keys": ["account/" + A], "value": "old"})
    assert scan(sherlock=[A]) == scan() == {A: ("me", "old", False)}


@pytest.mark.parametrize("mark", ["", "me", "gone"])
def test_another_tool_writes_the_address_differently(scan, c, mark):  # noqa: F811
    scan(sherlock=[A])
    if mark:
        say(c, A, mark)
    for tools in ({"maigret": [B]}, {"built_in": [B]}, {"built_in": [B], "sherlock": [A]}, {"sherlock": [A], "maigret": [B]}, {"maigret": [B]}):
        assert scan(**tools) == {A: (mark, "", mark == "gone")}


def test_false_stays_false_under_another_address(scan, c):  # noqa: F811
    scan(sherlock=[A])
    say(c, A, "not")
    for tools in ({"maigret": [B]}, {"maigret": [B]}, {"built_in": [B]}, {"sherlock": [A]}):
        assert scan(**tools) == {}


def test_false_is_remembered_when_the_address_does_not_name_you(scan, c):  # noqa: F811
    a, b = "https://site.example/id/4411", "https://www.site.example/member?no=4411"
    scan(sherlock=[a])
    say(c, a, "not")
    for tools in ({"maigret": [b]}, {}, {"maigret": [b]}, {"sherlock": [a]}):
        assert scan(**tools) == {}


def test_the_newest_mark_of_an_account_counts(scan, c):  # noqa: F811
    from private import files
    scan(sherlock=[A])
    with files._lock:  # left by older versions: one account, marked under both addresses
        d = inc.load()
        d["marks"].update({"account/" + B: "me", "account/" + A: "not", "account/https://forum.example/u/kimono": "me"})
        inc._save(d)
    assert scan(maigret=[B]) == {}
    assert inc.load()["marks"] == {"account/" + A: "not", "account/https://forum.example/u/kimono": "me"}  # somebody else's is left alone
    with files._lock:
        d = inc.load()
        d["marks"]["account/" + B] = "me"
        inc._save(d)
    assert c.post("/api/incognito/mark", json={"keys": ["account/" + B], "value": ""}).status_code == 200
    assert "account/" + A not in inc.load()["marks"]


def test_what_older_scans_changed_is_put_back(c, clean):  # noqa: F811
    from private import files
    me(c, usernames=["kimo"], social={})
    x = {"kind": "account", "title": "Forum", "by": [], "removed": 100.0, "time": 200.0}
    with files._lock:
        d = inc.load()
        for k, mark in ((A, "me"), (B, "me"), ("https://c.example/kimo", "not")):
            d["marks"]["account/" + k] = mark
            d["back"]["account/" + k] = {**x, "key": "account/" + k, "url": k}
        d["state"]["account/" + B] = "active"  # you used this one since, so Correct is your word now
        inc._save(d)
    d = inc.load()
    assert d["marks"] == {"account/" + A: "gone", "account/" + B: "me", "account/https://c.example/kimo": "not"}
    assert d["removed"] == {"account/" + A: {"key": "account/" + A, "kind": "account", "title": "Forum", "by": [], "time": 100.0, "url": A}}
    assert inc.load() == d


def test_an_email_account_keeps_its_mark(c, clean, monkeypatch):  # noqa: F811
    me(c, social={})
    url = {"now": "https://shop.example"}
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: {"/tools": {"userscanner": True, "holehe": True}, "/email-accounts": {"accounts": []}, "/user-scanner": {"checked": 1, "unsure": 0, "sites": [{"site": "Shop", "url": url["now"], "found": True}]}, "/holehe": {"checked": 1, "sites": []}}[path])
    inc._all(["accounts"], depth="deep")
    for mark in ("not", "gone", "me"):
        say(c, "https://shop.example", mark)
        for u in ("https://www.shop.example/", "http://shop.example", "https://shop.example"):
            url["now"] = u
            inc._all(["accounts"], depth="deep")
            d = inc.load()
            assert d["marks"] == {"account/https://shop.example": mark}
            assert {a["url"] for x in d["results"]["accounts"]["items"] for a in x["accounts"]} == {"https://shop.example"}


def test_whose_address():
    yes = ("https://x.com/kim", "https://x.com/@Kim/", "https://kim.tumblr.com", "https://x.com/user?id=kim", "https://x.com/u/kim/posts")
    no = ("https://x.com/kimberly", "https://x.com/kim.smith", "https://x.com/the-kim", "https://kim.com", "https://x.com/")
    assert all(inc._names(u, "kim") for u in yes) and not any(inc._names(u, "kim") for u in no)
