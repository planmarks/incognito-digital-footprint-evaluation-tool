"""What the logs of 26 December, 13:51, showed."""
import json

import pytest
from test_marks import c, clean, me  # noqa: F401

from app import check, search
from app.netguard import FetchError
from private import incognito as inc

FREE = "Query pattern not allowed for free accounts."


@pytest.fixture()
def sent(monkeypatch):
    """-> (what was sent, a dict: answer(body) for the search engine)"""
    out, how = [], {"answer": lambda b: {}}

    def fetch(url, headers=None, body=None, **k):
        out.append(json.loads(body))
        return json.dumps(how["answer"](out[-1])).encode(), url
    monkeypatch.setattr(search, "fetch", fetch)
    search._free.clear()
    yield out, how
    search._free.clear()


def no(status, why=""):
    raise FetchError(f"answered {status}", status, why)


def test_a_robot_check_is_not_an_account(monkeypatch):
    names = {s[0] for s in check.SITES}
    assert not {"PyPI", "Last.fm"} & names and {"PyPI", "Last.fm"} <= {s[0] for s in check.BY_HAND}
    page = {"now": b'<!doctype html><head><link href="/_fs-ch-1T1wmsGaOgGaSxcX/assets/inter-var.woff2">'}
    monkeypatch.setattr(check, "_get", lambda url, *a, **k: (200, page["now"]))
    assert check._status("https://x.example/kim") is None
    page["now"] = b"<html><title>Just a moment...</title>"
    assert check._status("https://x.example/kim") is None
    page["now"] = b"<html><title>Kim</title><p>Just a moment of your time"
    assert check._status("https://x.example/kim") is True


def test_false_accounts_go_and_your_marks_stay(c, clean):  # noqa: F811
    me(c, usernames=["kimo", "kim2"], social={})
    row = lambda url, *by: {"site": "S", "url": url, "found": True, "by": list(by)}  # noqa: E731
    B = "Built-in check"
    d = inc.load()
    d["results"]["usernames"] = {"time": 1, "items": [
        {"username": "kimo", "sites": [row("https://pypi.org/user/kimo/", B), row("https://www.last.fm/user/kimo", B), row("https://github.com/kimo", B)]},
        {"username": "kim2", "sites": [row("https://pypi.org/user/kim2/", B, "Maigret"), row("https://www.last.fm/user/kim2", B)]}]}
    d["marks"]["account/https://www.last.fm/user/kim2"] = "me"
    inc._save(d)
    a, b = inc.load()["results"]["usernames"]["items"]
    assert [s["url"] for s in a["sites"]] == ["https://github.com/kimo"]
    assert len(b["sites"]) == 2  # another tool found the one, and you marked the other


def test_serper_free_plan_gets_ten(sent):
    out, how = sent
    how["answer"] = lambda b: {"organic": [{"link": "https://a.example", "title": "A", "snippet": ""}]} if b["num"] <= 10 else no(400, FREE)
    assert search._serper('"Kim"', 20, False, "k") == [("https://a.example", "A", "")] == search._serper('"Kim"', 20, False, "k")[0:1]
    assert [b["num"] for b in out] == [20, 10, 10]  # it is remembered
    search._serper("kim", 10, False, "paid")
    how["answer"] = lambda b: no(400, "Not enough credits")
    with pytest.raises(FetchError):
        search._serper("kim", 20, False, "other")
    assert len(out) == 5 and "other" not in search._free  # another refusal is not asked twice


def test_serper_refuses_altogether(sent, monkeypatch):
    out, how = sent
    how["answer"] = lambda b: no(400, FREE)
    with pytest.raises(check.HTTPException) as e:
        check.mentions(check.Query(query='"Kim"', service="serper", key="k"))
    assert e.value.detail == "Serper does not allow this search on its free plan." and len(out) == 2


def test_tavily_gets_sites_and_exact_words_its_own_way(sent):
    out, how = sent
    how["answer"] = lambda b: {"results": [{"url": "https://a.example", "title": "A", "content": "x"}]}
    ask = lambda q: (search._tavily(q, 20, False, "k"), out[-1])[1]  # noqa: E731
    b = ask('"Kim Tamm" site:delfi.ee')
    assert b["query"] == '"Kim Tamm"' and b["include_domains"] == ["delfi.ee"] and b["exact_match"] is True and "exclude_domains" not in b
    b = ask('"kim.ee" -site:kim.ee')
    assert b["query"] == '"kim.ee"' and b["exclude_domains"] == ["kim.ee"] and "include_domains" not in b
    b = ask("website:x kim")
    assert b["query"] == "website:x kim" and "exact_match" not in b
    how["answer"] = lambda b: no(400) if "exact_match" in b else {"results": []}
    n = len(out)
    assert search._tavily('"Kim"', 20, False, "k") == [] and len(out) == n + 2
    how["answer"] = lambda b: no(432)
    with pytest.raises(FetchError):
        search._tavily('"Kim"', 20, False, "k")
    assert len(out) == n + 3


def test_known_pages_leave_room_for_the_others(c, clean, monkeypatch):  # noqa: F811
    me(c, social={})
    opened = []
    monkeypatch.setattr(inc, "MOST", 3)
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: opened.append(body["url"]) or {"on": "no", "title": "", "also": []})
    t, s, urls = inc.targets(), inc.load()["settings"]["pages"], [f"https://x.example/{i}" for i in range(8)]
    known = {}
    for want in (3, 6, 8, 8):
        got = inc._look(urls, ["Kim Tamm"], t, s, known, most=inc.MOST)
        known.update({u: r for u, r in got.items()})
        assert len(known) == want
    assert sorted(opened) == urls  # each one once
