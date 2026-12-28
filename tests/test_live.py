"""What your assistant does shows on the open page and, when it is done, under the bell."""
import time

import pytest
from test_assistant import P, ids, no_helper, on  # noqa: F401
from test_private import c, empty  # noqa: F401

from private import assistant, newsletters, notify


@pytest.fixture()
def later(monkeypatch):
    """The bell some seconds from now."""
    from datetime import datetime
    return lambda s: notify.refresh(datetime.fromtimestamp(time.time() + s))


@pytest.fixture(autouse=True)
def nothing_yet(empty):  # noqa: F811
    assistant._changed.update(dict.fromkeys(assistant.KINDS, 0.0))
    notify._save({"items": [], "seen": {}})
    yield
    notify._save({"items": [], "seen": {}})


def live(c):  # noqa: F811
    return c.get("/api/incognito/progress").json()["assistant"]


def test_page_learns_of_suggestions(c, on, later):  # noqa: F811
    assert live(c) == {"active": False, "pages": 0, "letters": 0, "newsletters": 0, "mails": 0, "brokers": 0, "requests": 0, "mail": 0, "write": 0, "claude": None} == c.get("/api/incognito").json()["assistant"]
    i = ids(on)
    assert live(c)["active"] and not live(c)["pages"]  # reading changes nothing
    say = lambda k, v: on("suggest", pages=[{"id": i[P[k]], "verdict": v, "why": "Because"}])  # noqa: E731
    say("a", "me")
    first = live(c)["pages"]
    assert first and not live(c)["letters"]
    got = c.get("/api/incognito/assistant").json()
    assert got["advice"][P["a"]]["value"] == "me" and got["drafts"] == []
    assert c.get("/api/notifications").json()["items"] == [] == later(60)  # it may go on
    time.sleep(0.03)
    say("b", "not")
    say("b", "unsure")  # another opinion about the same page is still one page
    assert live(c)["pages"] > first
    [x] = later(100)
    assert x["title"] == "🤖 Your assistant made suggestions for 2 pages" and x["text"] == "1 probably about you, 1 not sure. You decide." and x["kind"] == "pages" and "did" not in x
    c.post("/api/incognito/mark", json={"keys": ["page/" + P["a"]], "value": "me"})
    was = live(c)["pages"]
    assert say("a", "not")["saved"] == 0 and live(c)["pages"] == was  # nothing was saved, so nothing is said


def test_bell_starts_anew_after_ok(c, on, later):  # noqa: F811
    i = ids(on)
    on("suggest", pages=[{"id": i[P["a"]], "verdict": "me", "why": "Because"}])
    c.post("/api/notifications/done", json={})  # Clear all: this one was not shown yet, so it stays
    [x] = later(100)
    c.post("/api/notification/done", json={"id": x["id"]})
    assert later(100) == []
    on("suggest", pages=[{"id": i[P["b"]], "verdict": "not", "why": "Because"}])
    [y] = later(100)
    assert y["id"] != x["id"] and "1 page" in y["title"] and "pages" not in y["title"]


def test_letters_and_newsletters(c, on, later):  # noqa: F811
    i = ids(on)
    c.post("/api/incognito/mark", json={"keys": ["page/" + P["a"]], "value": "me"})
    c.post("/api/incognito/wish", json={"keys": ["page/" + P["a"]], "value": "unwanted"})
    for kind in ("erase", "access"):  # written again: one letter
        on("prepare_letter", target="page:" + i[P["a"]], kind=kind, language="en", why="It shows your email")
    assert live(c)["letters"] and len(c.get("/api/incognito/assistant").json()["drafts"]) == 1
    row = {"to": "kim.private@mail.ee", "n": 3, "first": "2026-01-01", "last": "2026-12-01", "at": "2026-12-01"}
    c.post("/api/incognito/subs", json={"items": [{**row, "sender": f"{x}@{x}.example", "link": f"https://{x}.example/u"} for x in "abc"]})
    k = {x["sender"][0]: x["id"] for x in c.get("/api/incognito/subs").json()["items"]}
    c.post("/api/incognito/subs/tag", json={"ids": list(k.values()), "tag": "unwanted"})
    on("newsletter_result", id=k["a"], result="could_not", why="A human check")
    assert live(c)["newsletters"] and "could not unsubscribe you from 1 newsletter" in later(200)[0]["title"]
    on("newsletter_result", id=k["b"], result="unsubscribed", why="It said so")
    on("newsletter_result", id=k["c"], result="unsubscribed", why="It said so")
    assert [x["kind"] for x in later(120)] == ["letters"]  # a page of a sender takes longer
    by = {x["kind"]: x for x in later(200)}
    assert by["letters"]["title"] == "🤖 Your assistant prepared 1 letter" and "Nothing was sent" in by["letters"]["text"]
    assert by["newsletters"]["title"] == "🤖 Your assistant unsubscribed you from 2 newsletters" and by["newsletters"]["text"].startswith("1 did not work")
    assert newsletters.counts()["done"] == 2
    was = live(c)["newsletters"]
    on("newsletter_result", 400, id=k["b"], result="unsubscribed", why="It said so")  # refused: nothing changed
    assert live(c)["newsletters"] == was


def test_the_work_is_kept_when_the_bell_fails(c, on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(notify, "job", lambda *_: 1 / 0)
    assert on("suggest", pages=[{"id": ids(on)[P["a"]], "verdict": "me", "why": "Because"}])["saved"] == 1
