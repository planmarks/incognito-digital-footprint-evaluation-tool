"""Incognito's newsletters: tags, the ways to unsubscribe, and the one request that is sent."""
import json
import time
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient
from test_incognito import KEY, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from app import check, netguard
from private import files, newsletters
from private import incognito as inc


@pytest.fixture()
def kim(c, clean):  # noqa: F811
    me(c, usernames=[], social={})
    newsletters._file().unlink(missing_ok=True)
    yield c
    newsletters._file().unlink(missing_ok=True)


def sub(sender="news@shop.example", **k):
    return {"sender": sender, "to": "kim@x.ee", "name": "Shop", "subject": "Sale", "n": 5, "first": "2024-01-01", "last": "2026-01-02", "at": "2026-01-02", "post": "", "link": "", "mail": "", **k}


ONE = {"post": "https://u.shop.example/x?t=SECRET", "link": "https://u.shop.example/x?t=SECRET"}


def post(c, path="", who="", **k):  # noqa: F811
    return c.post("/api/incognito/subs" + path + (f"?person={who}" if who else ""), json=k)


def items(c, who=""):  # noqa: F811
    return {x["sender"]: x for x in c.get("/api/incognito/subs" + (f"?person={who}" if who else "")).json()["items"]}


def test_ways_to_leave(kim):
    rows = [sub(**ONE), sub("a@page.example", link="https://page.example/out"), sub("b@mail.example", mail="mailto:stop@mail.example?subject=stop%20me&cc=x@evil.example&body=hi"),
            sub("c@none.example"), sub("d@bad.example", link="javascript:alert(1)"), sub("e@bad.example", link="https://me:pw@bad.example/"), sub("f@bad.example", mail="mailto:a@b.ee,c@d.ee"),
            sub("g@plain.example", post="http://plain.example/x", link="http://plain.example/x"), sub("h@forged.example", forged=True, **ONE), sub("not an address", **ONE)]
    assert post(kim, items=rows).json() == {"subs": 5}
    got = items(kim)
    assert {k: v["way"] for k, v in got.items()} == {"news@shop.example": "auto", "a@page.example": "page", "b@mail.example": "mail", "g@plain.example": "page", "h@forged.example": "page"}
    assert got["b@mail.example"]["mail"] == "mailto:stop@mail.example?subject=stop%20me&body=hi"
    assert got["news@shop.example"]["link"] == "" and got["news@shop.example"]["goes"] == "u.shop.example"
    assert "SECRET" not in kim.get("/api/incognito").text


def test_only_unwanted_ones_are_left(kim, monkeypatch):
    asked = []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: asked.append((path, body["url"])) or {"why": "no.example answered 404" if "no." in body["url"] else ""})
    post(kim, items=[sub(**ONE), sub("a@no.example", post="https://no.example/x", link="https://no.example/x"), sub("k@keep.example", **ONE), sub("p@page.example", link="https://page.example/")])
    ids = {k: v["id"] for k, v in items(kim).items()}
    assert post(kim, "/leave", ids=[ids["news@shop.example"]]).status_code == 400 and not asked  # not tagged
    post(kim, "/tag", ids=[ids["k@keep.example"]], tag="keep")
    post(kim, "/tag", ids=[ids["news@shop.example"], ids["a@no.example"], ids["p@page.example"]], tag="unwanted")
    assert post(kim, "/leave", ids=list(ids.values())).status_code == 400 and not asked  # one of them is to be kept
    said = post(kim, "/leave", ids=[ids["news@shop.example"], ids["a@no.example"], ids["p@page.example"]]).json()["said"]
    assert said == {ids["news@shop.example"]: "", ids["a@no.example"]: "no.example answered 404"} and len(asked) == 2 and asked[0][0] == "/unsubscribe"
    got = items(kim)
    assert newsletters.counts() == {"total": 4, "keep": 1, "unwanted": 1, "stuck": 1, "closed": 0, "done": 1, "open": 0}  # a@no failed its auto request -> Couldn't
    assert got["news@shop.example"]["done"] and got["news@shop.example"]["how"] == "auto" and got["a@no.example"]["way"] == "page" and got["a@no.example"]["link"]
    assert post(kim, "/leave", ids=[ids["news@shop.example"]]).json()["said"] == {} and len(asked) == 2  # not twice
    post(kim, "/done", ids=[ids["p@page.example"]], outcome="done")
    assert items(kim)["p@page.example"]["how"] == "page"
    post(kim, "/done", ids=[ids["p@page.example"]], outcome="")
    assert not items(kim)["p@page.example"]["done"] and items(kim)["p@page.example"]["tag"] == "unwanted"
    assert post(kim, "/tag", ids=["nope"], tag="keep").status_code == 400 and post(kim, "/tag", ids=[ids["p@page.example"]], tag="x").status_code == 422


def test_marking_a_page_unsubscribe_failed_moves_it_to_couldnt(kim, monkeypatch):
    monkeypatch.setattr(inc, "call", lambda *a, **k: {"why": ""})
    post(kim, items=[sub("p@page.example", link="https://page.example/")])
    k = items(kim)["p@page.example"]["id"]
    post(kim, "/tag", ids=[k], tag="unwanted")
    post(kim, "/done", ids=[k], outcome="failed")  # you opened their page and it was dead
    x = items(kim)["p@page.example"]
    assert x["fail"] == "You said their page did not work" and not x["done"] and x["tag"] == "unwanted" and x["way"] == "block"  # it was the only way
    assert newsletters.counts()["stuck"] == 1 and newsletters.counts()["unwanted"] == 0
    post(kim, "/done", ids=[k], outcome="")  # undo -> back under Unwanted
    assert not items(kim)["p@page.example"]["fail"] and newsletters.counts()["unwanted"] == 1
    post(kim, "/done", ids=[k], outcome="done")  # retried later, it worked
    assert items(kim)["p@page.example"]["done"] and newsletters.counts()["done"] == 1
    assert post(kim, "/done", ids=[k], outcome="nope").status_code == 422  # only "", done, failed, blocked


def stored(change):
    """Changes the saved list directly, for lists from earlier versions."""
    d = json.loads(newsletters._file().read_text(encoding="utf-8"))
    for x in d.values():
        change(x)
    newsletters._file().write_text(json.dumps(d), encoding="utf-8")


def test_the_next_way_is_offered_until_only_blocking_is_left(kim, monkeypatch):
    monkeypatch.setattr(inc, "call", lambda *a, **k: {"why": "answered 404"})
    post(kim, items=[sub(**ONE, mail="mailto:stop@shop.example", alt="https://shop.example/people")])

    def now():
        return items(kim)["news@shop.example"]
    k, seen = now()["id"], []
    post(kim, "/tag", ids=[k], tag="unwanted")
    post(kim, "/leave", ids=[k])
    while now()["way"] != "block":
        seen.append((now()["way"], now()["link"]))
        post(kim, "/done", ids=[k], outcome="failed")
    assert seen == [("page", ONE["link"]), ("page", "https://shop.example/people"), ("mail", "")]
    assert now()["fail"] == "You said the mail did not work" and newsletters.counts()["stuck"] == 1
    post(kim, "/done", ids=[k], outcome="blocked")
    assert now()["how"] == "block" and newsletters.counts()["closed"] == 1
    post(kim, items=[sub(n=9, last="2030-01-01", at="2026-01-02", **ONE)])  # it goes on writing, which you do not see
    assert not now()["again"] and newsletters.counts()["closed"] == 1
    post(kim, "/done", ids=[k], outcome="")
    assert newsletters.counts()["stuck"] == 1 and now()["way"] == "block"  # back where it was
    post(kim, "/done", ids=[k], outcome="")
    assert newsletters.counts()["unwanted"] == 1 and now()["way"] == "auto"  # from the start


def test_lists_from_before_each_way_was_remembered(kim):
    post(kim, items=[sub("a@x.example", link="https://x.example/u", mail="mailto:stop@x.example"), sub("b@x.example", link="https://x.example/u"), sub("c@x.example", mail="mailto:stop@x.example"), sub("d@x.example", **ONE)])

    def old(x):
        x.pop("alt")
        x.update(tag="unwanted", fail="d.example answered 403" if x["sender"][0] == "d" else "You said this did not work")
    stored(old)
    assert {k[0]: v["way"] for k, v in items(kim).items()} == {"a": "mail", "b": "block", "c": "block", "d": "page"}
    same = sub("b@x.example", link="https://x.example/u", alt="https://x.example/other")  # the same mailbox once more
    post(kim, items=[same])
    assert items(kim)["b@x.example"]["link"] == "https://x.example/other" and items(kim)["b@x.example"]["fail"]
    post(kim, items=[sub("b@x.example", link="https://x.example/new", at="2026-03-01", last="2026-03-01")])  # a newer link: worth a try
    assert not items(kim)["b@x.example"]["fail"] and items(kim)["b@x.example"]["link"] == "https://x.example/new"
    post(kim, items=[sub("c@x.example", mail="mailto:stop@x.example", at="2026-03-01", last="2026-03-01")])  # newer, but nothing new to try
    assert items(kim)["c@x.example"]["fail"] and items(kim)["c@x.example"]["way"] == "block"


def test_a_silent_one_that_did_not_work_is_put_away(kim):
    post(kim, items=[sub("old@x.example", link="https://x.example/u", last="2024-12-31", at="2024-12-31"), sub("new@x.example", link="https://x.example/u", last="2025-01-02", at="2025-01-02"), sub()|{"link": "https://y.example/"},
                     sub("other@x.example", to="two@y.com", link="https://x.example/u", last="2020-01-01", at="2020-01-01")])  # another mailbox, an old one
    ids = {k: v["id"] for k, v in items(kim).items()}
    post(kim, "/tag", ids=list(ids.values()), tag="unwanted")
    assert newsletters.counts()["unwanted"] == 4  # silence alone does not put anything away
    post(kim, "/done", ids=list(ids.values()), outcome="failed")
    assert [k for k, v in items(kim).items() if v["quiet"]] == ["old@x.example"] and newsletters.counts()["closed"] == 1 and newsletters.counts()["stuck"] == 3
    post(kim, items=[sub("old@x.example", link="https://x.example/u", last="2026-01-01", at="2026-01-01")])  # it writes again
    assert newsletters.counts()["closed"] == 0


def test_files_to_take_along(kim):
    many = [sub(f"news{i}@some-long-company-name{i}.example", link="https://x.example/u") for i in range(200)]
    post(kim, items=[*many, sub("o.neil@shop.example", to="kimsmith@x.ee", subject="Dear Kim", link="https://click.shop.example/unsubscribe/aB3xK9/kimsmith?id=SECRET1&em=kimsmith%40x.ee&SECRET2#SECRET3", mail="mailto:u-SECRET4@shop.example?subject=SECRET5")])
    ids = [x["id"] for x in items(kim).values()]
    got = post(kim, "/file", ids=ids, kind="gmail").json()
    ns = {"a": "http://www.w3.org/2005/Atom", "p": "http://schemas.google.com/apps/2006"}
    rows = [{p.get("name"): p.get("value") for p in e.findall("p:property", ns)} for e in ElementTree.fromstring(got["text"].encode()).findall("a:entry", ns)]
    assert got["name"].endswith(".xml") and all(len(r["from"]) <= 1200 and r["shouldArchive"] == "true" and "shouldTrash" not in r for r in rows)
    assert sorted(s for r in rows for s in r["from"].split(" OR ")) == sorted(items(kim))
    assert post(kim, "/file", ids=ids, kind="list").json()["text"].split() == sorted(items(kim))
    text = post(kim, "/file", ids=[items(kim)["o.neil@shop.example"]["id"]], kind="help").json()["text"]
    assert not any(w in text for w in ("SECRET", "kimsmith", "Dear", "aB3xK9"))
    assert json.loads(text)["items"][0]["ways"] == [{"kind": "page", "to": "https://click.shop.example/unsubscribe/…/…?id=…&em=…#…", "tried": False}, {"kind": "mail", "to": "mailto:…@shop.example", "tried": False}]
    assert post(kim, "/file", ids=["nope"], kind="help").status_code == 400


def test_reading_again(kim, monkeypatch):
    monkeypatch.setattr(inc, "call", lambda *a, **k: {"why": ""})
    post(kim, items=[sub(**ONE), sub(to="two@y.com", **ONE)])
    assert [x["to"] for x in kim.get("/api/incognito/subs").json()["items"]] == ["kim@x.ee", "two@y.com"]  # each address has its own
    k = next(x["id"] for x in kim.get("/api/incognito/subs").json()["items"] if x["to"] == "kim@x.ee")
    post(kim, "/tag", ids=[k], tag="unwanted")
    post(kim, "/leave", ids=[k])

    def now():
        return next(x for x in kim.get("/api/incognito/subs").json()["items"] if x["id"] == k)
    post(kim, items=[sub(n=2, last="2025-01-01", at="2025-01-01", post="https://old.example/", link="https://old.example/")])  # an older mailbox
    assert now()["done"] and now()["n"] == 5 and now()["last"] == "2026-01-02" and now()["goes"] == "u.shop.example"
    soon = time.strftime("%Y-%m-%d", time.localtime(time.time() + 5 * 86400))
    post(kim, items=[sub(last=soon, at=soon, **ONE)])
    assert now()["done"] and not now()["again"]
    with files._lock:
        d = json.loads(newsletters._file().read_text(encoding="utf-8"))
        d[k]["done"] -= 20 * 86400
        newsletters._file().write_text(json.dumps(d), encoding="utf-8")
    assert kim.get("/api/incognito").json()["subs"] == {"total": 2, "keep": 0, "unwanted": 1, "stuck": 0, "closed": 0, "done": 0, "open": 1}  # to leave once more
    assert now()["again"] and not now()["done"] and now()["tag"] == "unwanted"
    assert post(kim, "/leave", ids=[k]).json()["said"] == {k: ""} and now()["done"]


def test_helper_off_says_nothing_about_the_sender(kim, monkeypatch):
    def off(*a, **k):
        raise inc.Off("The online check helper is not running.")
    monkeypatch.setattr(inc, "call", off)
    post(kim, items=[sub(**ONE)])
    k = items(kim)["news@shop.example"]["id"]
    post(kim, "/tag", ids=[k], tag="unwanted")
    r = post(kim, "/leave", ids=[k])
    assert r.status_code == 400 and "helper" in r.json()["detail"]
    x = items(kim)["news@shop.example"]
    assert not x["fail"] and not x["done"] and x["way"] == "auto"


def test_a_failed_one_may_work_with_a_newer_link(kim, monkeypatch):
    monkeypatch.setattr(inc, "call", lambda *a, **k: {"why": "gone"})
    post(kim, items=[sub(**ONE)])
    k = items(kim)["news@shop.example"]["id"]
    post(kim, "/tag", ids=[k], tag="unwanted")
    post(kim, "/leave", ids=[k])
    post(kim, items=[sub(**ONE)])
    assert items(kim)["news@shop.example"]["fail"] == "gone"
    post(kim, items=[sub(last="2026-02-01", at="2026-02-01", **ONE)])
    assert items(kim)["news@shop.example"]["way"] == "auto"


def test_family_has_its_own(kim):
    pid = inc.save_member({"id": "", "name": "Mari Maasikas", "emails": ["mari@x.ee"], "phones": [], "usernames": [], "about": [], "social": {}, "address": "", "agreed": True})
    pid = pid if isinstance(pid, str) else pid["id"]
    post(kim, who=pid, items=[sub(**ONE)])
    assert not items(kim) and items(kim, pid)
    with inc.person(pid):
        f = newsletters._file()
    inc.remove_member(pid)
    assert not f.exists()
    post(kim, items=[sub(**ONE)])
    post(kim, "/clear")
    assert not items(kim) and not newsletters._file().exists()


def test_the_request(monkeypatch):
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", KEY)
    sent, t, h = [], TestClient(check.app), {"x-check-key": KEY}

    def fetch(url, **k):
        sent.append((url, k))
        if "202" in url:
            raise netguard.FetchError("answered 202", 202)
        if "bad" in url:
            raise netguard.FetchError("bad.example answered 500", 500)
        return b"", url
    monkeypatch.setattr(check, "fetch", fetch)
    ask = lambda url: t.post("/unsubscribe", json={"url": url}, headers=h)  # noqa: E731
    assert ask("https://a.example/x").json() == {"why": ""} and ask("https://a.example/202").json() == {"why": ""}
    assert ask("https://bad.example/").json() == {"why": "bad.example answered 500"}
    assert sent[0][1]["body"] == b"List-Unsubscribe=One-Click" and sent[0][1]["headers"] == {"Content-Type": "application/x-www-form-urlencoded"}
    assert ask("http://a.example/x").status_code == 422 and t.post("/unsubscribe", json={"url": "https://a.example/x"}).status_code == 403
    monkeypatch.setattr(check, "fetch", netguard.fetch)
    assert "private address" in ask("https://127.0.0.1/x").json()["why"]  # never into the home network


def test_mails_are_parsed_without_their_styles():
    """The page's rules make the browser report every style in a parsed mail; 50 newsletters were enough to crash it."""
    from pathlib import Path
    web = Path(__file__).resolve().parent.parent / "private" / "web"
    used = {f.name: f.read_text(encoding="utf-8").count("new DOMParser()") for f in web.glob("*.js")}
    assert {k: n for k, n in used.items() if n} == {"mailbox.js": 1}  # only in mbxDoc, which takes the styles out


def test_several_mailboxes(kim):
    def read(mails, **k):
        return kim.post("/api/incognito/mailbox", json={"items": [], "mails": mails, **k})

    def boxes():
        r = kim.get("/api/incognito").json()["results"]["mailbox"]
        return r["mails"], [(x["name"], x["owner"], x["mails"]) for x in r["boxes"]]
    with files._lock:  # a list from before mailboxes were counted one by one
        d = inc.load()
        d["results"]["mailbox"] = {"time": 5, "mails": 100, "items": []}
        inc._save(d)
    read(200, name="Mail.mbox", size=7, owner="two@y.com")
    assert boxes() == (300, [("", "", 100), ("Mail.mbox", "two@y.com", 200)])
    read(100, name="Mail.mbox", size=9, owner="kim@x.ee")  # the old one once more, now with its name
    read(200, name="Mail.mbox", size=7, owner="not an address")
    assert boxes() == (300, [("Mail.mbox", "kim@x.ee", 100), ("Mail.mbox", "", 200)])
    post(kim, items=[sub(**ONE)])
    k = items(kim)["news@shop.example"]["id"]
    post(kim, "/tag", ids=[k], tag="keep")
    assert post(kim, items=[sub("b@other.example", to="two@y.com", **ONE)]).json() == {"subs": 2}
    assert items(kim)["news@shop.example"]["tag"] == "keep" and items(kim)["b@other.example"]["to"] == "two@y.com"
