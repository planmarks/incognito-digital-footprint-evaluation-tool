"""Your AI assistant: what it may see and do, and that it can do nothing else."""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from test_private import c, empty  # noqa: F401

from app import check, mcp, pages
from private import assistant, files, letters, log, newsletters
from private import incognito as inc

ROOT = files.ROOT
ME = {"name": "Kim Õun", "email": "kim.private@mail.ee", "phone": "+372 5123 4567", "address": "Pine Street 12, Tallinn", "usernames": ["kimo_77", "kim"], "known": ["Acme Rockets"]}
P = {"a": "https://news.example/kim", "b": "https://run.example/results", "c": "https://no.example/x", "d": "https://closed.example/y"}


@pytest.fixture(autouse=True)
def no_helper(monkeypatch):
    monkeypatch.setattr(inc, "installed", lambda: None)  # asking for a program that is not running takes seconds on Windows


@pytest.fixture()
def on(c, empty):  # noqa: F811
    """Everything allowed, with a few found pages. -> a function that asks a tool as the assistant does."""
    assert c.post("/api/me", json=ME).status_code == 200
    d = inc.load()
    d["results"]["mentions"] = {"time": time.time(), "who": ["Kim Õun"], "items": [{"query": "q", "results": [
        {"url": P["a"], "title": "News", "text": "", "on": "yes", "quote": "Kim Õun, kim.private@mail.ee, tel 5123 4567, of Acme Rockets", "also": ["kim.private@mail.ee", "Acme Rockets"], "shows": ["email"]},
        {"url": P["b"], "title": "Results", "text": "Kim Oun 3:59", "on": "yes"}, {"url": P["c"], "title": "Other", "text": "", "on": "no"}, {"url": P["d"], "title": "Closed", "text": "Kim", "on": "unknown"}]}]}
    inc._save(d)
    c.post("/api/assistant/settings", json={"pages": True, "letters": True, "newsletters": True, "mails": True, "brokers": True, "requests": True})
    key = json.loads(c.post("/api/assistant/connect", json={}).json()["config"])["mcpServers"]["incognito"]["env"]["INCOGNITO_KEY"]

    def ask(tool, status=200, **args):
        r = c.post("/api/assistant", json={"tool": tool, "args": args}, headers={"x-assistant-key": key, "Authorization": ""})
        assert r.status_code == status, r.text
        return r.json()["result"] if status == 200 else r.json()["detail"]
    ask.key = key
    yield ask
    assistant._used["time"] = 0.0
    log._new.clear()


def ids(ask):
    return {x["address"]: x["id"] for x in ask("pages_to_judge", again=True)["pages"]}


def test_key_and_switches(c, empty):  # noqa: F811
    ask = lambda key, path="/api/assistant/tools": c.get(path, headers={"x-assistant-key": key, "Authorization": ""}).status_code  # noqa: E731
    assert ask("") == 403 and ask("x" * 43) == 403  # off from the start
    r = c.post("/api/assistant/connect", json={}).json()
    key = json.loads(r["config"])["mcpServers"]["incognito"]["env"]["INCOGNITO_KEY"]
    assert ask(key) == 200 and key not in (ROOT / "me/.incognito-assistant.json").read_text()  # only its fingerprint is kept
    for path in ("/api/me", "/api/incognito", "/api/vault", "/api/log/system", "/api/assistant/settings"):
        assert ask(key, path) == 401, path  # it opens nothing else
    assert c.post("/api/assistant/connect", json={}, headers={"x-assistant-key": key, "Authorization": ""}).status_code == 401
    assert c.get("/api/assistant/tools").status_code == 403  # and your own sign-in is not a key for it
    see = lambda: {t["name"] for t in c.get("/api/assistant/tools", headers={"x-assistant-key": key}).json()["tools"]}  # noqa: E731
    assert see() == set()  # nothing is allowed until you tick it
    c.post("/api/assistant/settings", json={"letters": True})
    assert see() == {"letter_targets", "prepare_letter"}
    assert c.post("/api/assistant", json={"tool": "pages_to_judge"}, headers={"x-assistant-key": key}).status_code == 404
    assert c.post("/api/assistant", json={"tool": "nothing"}, headers={"x-assistant-key": key}).status_code == 404
    second = json.loads(c.post("/api/assistant/connect", json={}).json()["config"])["mcpServers"]["incognito"]["env"]["INCOGNITO_KEY"]
    assert ask(key) == 403 and ask(second) == 200
    assert c.post("/api/assistant/disconnect", json={}).json()["on"] is False and ask(second) == 403
    assert c.get("/api/assistant/settings").json()["can"]["letters"] is True


def test_what_it_sees(on, monkeypatch):
    who = on("who_to_look_for")
    assert who["names"] == ["Kim Õun"] and "Acme Rockets" in who["words_about_them"]
    monkeypatch.setattr(inc, "call", lambda path, body, seconds: {"title": "T", "text": "Kim Õun kim.private@mail.ee kimo_77 Pine Street 12, Tallinn other@else.ee " * 300, "why": ""})
    got = on("pages_to_judge")
    assert [x["address"] for x in got["pages"]] == [P["a"], P["b"], P["d"]]  # not the one that does not name you
    page = on("read_page", id=got["pages"][0]["id"])
    assert len(page["text_from_the_web"]) == 8000
    said = json.dumps([who, got, page, on("letter_targets")], ensure_ascii=False)
    for x in ("kim.private", "5123", "kimo_77", "Pine", "else.ee"):
        assert x not in said, x
    assert "[email 1]" in said and "[phone 1]" in said and "Acme Rockets" in said and "un, [email 1]" in said  # the name stays, though "kim" is a username too
    on("read_page", 400, id="nope")


def test_suggestions(on, c):  # noqa: F811
    i = ids(on)
    assert on("suggest", pages=[{"id": i[P["a"]], "verdict": "me", "why": "Works at Acme Rockets"}, {"id": i[P["b"]], "verdict": "not", "why": "A runner"}, {"id": "zz", "verdict": "me", "why": "xxx"}]) | {"next": ""} == {"saved": 2, "unknown_ids": ["zz"], "next": ""}
    d = c.get("/api/incognito").json()
    assert d["marks"] == {} and d["advice"][P["a"]]["value"] == "me"  # it suggests, you decide
    assert [x["address"] for x in on("pages_to_judge")["pages"]] == [P["d"]]
    c.post("/api/incognito/mark", json={"keys": ["page/" + P["a"]], "value": "not"})
    assert on("suggest", pages=[{"id": i[P["a"]], "verdict": "me", "why": "Really"}])["saved"] == 0  # what you said counts
    for bad in ({"pages": []}, {"pages": [{"id": "a", "verdict": "gone", "why": "xxx"}]}, {"pages": [], "extra": 1}, {}):
        assert on("suggest", 400, **bad)


def test_search(on, monkeypatch):
    asked, brought = [], []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: asked.append((path, body)) or {"results": [{"url": "https://new.example/1", "title": "t", "text": ""}]})
    monkeypatch.setattr(inc, "bring", lambda label, rows: brought.append((label, len(rows))) or len(rows))
    on("search", words=['Tallinn "marathon"', "site:example.org"])
    for _ in range(100):
        if not assistant._search["running"]:
            break
        time.sleep(0.01)
    assert [b["query"] for _, b in asked] == ['"Kim Õun" Tallinn marathon', '"Kim Õun" site:example.org'] and brought == [("Your assistant", 2)]
    assert on("add_pages", pages=[{"address": "https://x.example/1"}])["taken"] == 1
    on("add_pages", 400, pages=[{"address": "file:///etc/passwd"}])
    monkeypatch.setitem(inc._run, "running", True)
    assert "running" in on("search", 400, words=["again"])


def test_letters(on, c):  # noqa: F811
    i = ids(on)
    assert on("letter_targets")["targets"] == []  # nothing is confirmed yet
    on("prepare_letter", 400, target="page:" + i[P["a"]], kind="erase", language="en", why="It shows your email")
    c.post("/api/incognito/mark", json={"keys": ["page/" + P["a"]], "value": "me"})
    on("prepare_letter", 400, target="page:" + i[P["a"]], kind="erase", language="en", why="It shows your email")  # yours, but you did not say that it has to go
    c.post("/api/incognito/wish", json={"keys": ["page/" + P["a"]], "value": "unwanted"})
    c.post("/api/incognito/broker", json={"id": "spokeo", "status": "found"})
    t = on("letter_targets")
    assert {x["target"] for x in t["targets"]} == {"page:" + i[P["a"]], "company:spokeo"} and t["details_that_can_go_in"] == ["name", "email 1", "phone 1", "username 1", "username 2", "address"]
    args = {"target": "page:" + i[P["a"]], "language": "en", "why": "It shows your email", "what_was_found": "My email address and phone number"}
    assert "only be" in on("prepare_letter", 400, **args, kind="complain")
    assert "Unknown details" in on("prepare_letter", 400, **args, kind="erase", include=["vault"])
    got = on("prepare_letter", **args, kind="erase", to="privacy@evil.example")
    assert "[email 1]" in got["letter"] and "kim.private" not in json.dumps(got) and P["a"] in got["letter"]
    x, = c.get("/api/incognito").json()["drafts"]
    assert x["odd"] and x["to"] == "privacy@evil.example" and x["show"] == ["Kim Õun", "kim.private@mail.ee"]  # an address of another website is pointed out
    on("prepare_letter", **args, kind="access", to="dpo@news.example")
    x, = c.get("/api/incognito").json()["drafts"]  # a new one takes the place of the old
    assert not x["odd"] and x["kind"] == "access"
    on("prepare_letter", target="company:spokeo", kind="erase", language="en", why="They have you", to="me@evil.example")
    s = next(x for x in c.get("/api/incognito").json()["drafts"] if x["bid"])
    assert s["to"] == "" and c.get("/api/incognito").json()["asks"] == []  # the known address counts, and nothing is sent
    r = c.post("/api/incognito/letter", json={"kind": x["kind"], "lang": x["lang"], "show": x["show"], "found": x["found"], "name": x["name"]}).json()
    assert "kim.private@mail.ee" in r["body"] and "phone number" in r["body"]
    c.post("/api/incognito/letter/sent", json={"kind": x["kind"], "to": x["to"], "name": x["name"], "found": x["found"], "about": x["about"], "draft": x["id"]})
    d = c.get("/api/incognito").json()
    assert [y["bid"] for y in d["drafts"]] == ["spokeo"] and d["asks"][0]["name"] == "news.example"
    c.post("/api/incognito/draft/remove", json={"id": s["id"]})
    assert c.get("/api/incognito").json()["drafts"] == []
    dd = inc.load()
    dd["asks"][d["asks"][0]["id"]]["letters"][0]["time"] -= 40 * 86400
    inc._save(dd)
    late = next(y for y in on("letter_targets")["targets"] if y["target"].startswith("request:"))
    assert late["kinds"] == ["remind"]
    assert "has no answer" in on("prepare_letter", target=late["target"], kind="remind", language="en", why="No answer in a month")["subject"]


def test_newsletters(on, c):  # noqa: F811
    row = {"to": "kim.private@mail.ee", "n": 3, "first": "2026-01-01", "last": "2026-12-01", "at": "2026-12-01"}
    c.post("/api/incognito/subs", json={"items": [{**row, "sender": "a@shop.example", "post": "https://shop.example/one", "link": "https://shop.example/page"}, {**row, "sender": "b@page.example", "link": "https://page.example/u?c=1"},
                                                  {**row, "sender": "c@forged.example", "link": "https://forged.example/u", "forged": True}, {**row, "sender": "d@keep.example", "link": "https://keep.example/u"}, {**row, "sender": "e@open.example", "link": "https://open.example/u"}]})
    k = {x["sender"][0]: x["id"] for x in c.get("/api/incognito/subs").json()["items"]}
    c.post("/api/incognito/subs/tag", json={"ids": [k["a"], k["b"], k["c"]], "tag": "unwanted"})
    c.post("/api/incognito/subs/tag", json={"ids": [k["d"]], "tag": "keep"})
    got = on("newsletters_to_leave")
    assert [x["id"] for x in got["senders"]] == [k["b"]] and got["to_do_by_the_person_first"].startswith("1 senders")  # not forged, kept or undecided ones, and the automatic request comes first
    for no in "acde":
        on("newsletter_result", 400, id=k[no], result="unsubscribed", why="Done")
    all_ = json.loads(newsletters._file().read_text(encoding="utf-8"))  # the automatic request did not work
    all_[k["a"]].update(tried=[newsletters._key("auto", "https://shop.example/one")], fail="shop.example answered 500")
    newsletters._file().write_text(json.dumps(all_), encoding="utf-8")
    assert {x["page"] for x in on("newsletters_to_leave")["senders"]} == {"https://shop.example/page", "https://page.example/u?c=1"}
    on("newsletter_result", id=k["b"], result="unsubscribed", why="The page said: you are unsubscribed")
    on("newsletter_result", id=k["a"], result="could_not", why="A human check")
    now = {x["sender"][0]: x for x in c.get("/api/incognito/subs").json()["items"]}
    assert now["b"]["done"] and now["b"]["how"] == "assistant"
    assert now["a"]["helper"] == "A human check" and now["a"]["way"] == "page" and now["a"]["link"] == "https://shop.example/page"  # now it is your turn, with the same page
    assert on("newsletters_to_leave")["senders"] == []
    c.post("/api/incognito/subs", json={"items": [{**row, "sender": "a@shop.example", "link": "https://shop.example/newer", "at": "2026-12-20", "last": "2026-12-20"}]})
    assert [x["page"] for x in on("newsletters_to_leave")["senders"]] == ["https://shop.example/newer"]  # a newer link is worth another try


def test_mails_to_senders(on, c, monkeypatch):  # noqa: F811
    me, row = "kim.tamm@gmail.com", {"n": 3, "first": "2026-01-01", "last": "2026-12-01", "at": "2026-12-01"}
    def give(s, **k):
        return {**row, "to": me, "sender": s, "subject": "Hi [x] Kim", **k}
    c.post("/api/incognito/subs", json={"items": [
        give("page@a.example", link="https://a.example/u"), give("news@b.example", mail="mailto:out+7@b.example?subject=stop%207"), give("auto@c.example", post="https://c.example/u"),
        give("noreply@d.example", link="https://d.example/u"), give("fake@e.example", link="https://e.example/u", forged=True), give("keep@f.example", link="https://f.example/u"),
        give("stuck@g.example", link="https://g.example/u"), give("other@h.example", link="https://h.example/u", to="kim@work.example"), give("open@i.example", link="https://i.example/u")]})
    now = lambda: {x["sender"].split("@")[1][0]: x for x in c.get("/api/incognito/subs").json()["items"]}  # noqa: E731
    k = {a: x["id"] for a, x in now().items()}
    c.post("/api/incognito/subs/tag", json={"ids": [k[a] for a in "abcdegh"], "tag": "unwanted"})
    c.post("/api/incognito/subs/tag", json={"ids": [k["f"]], "tag": "keep"})
    c.post("/api/incognito/subs/done", json={"ids": [k["g"]], "outcome": "failed"})
    ask = lambda **a: on("senders_to_mail", **{"mailbox": "Kimtamm@googlemail.com", **a})  # the same mailbox, written in another way  # noqa: E731
    got = ask()
    assert [x["id"] for x in got["senders"]] == [k["g"], k["a"], k["b"]] and got["to_do_by_the_person_first"].startswith("1 more")  # not the automatic, unread, forged, kept, undecided ones or those of another mailbox
    by = {x["id"]: x for x in got["senders"]}
    assert (by[k["b"]]["to"], by[k["b"]]["subject"], by[k["b"]]["text"]) == ("out+7@b.example", "stop 7", "unsubscribe")  # a program reads it, so exactly this
    assert by[k["a"]]["to"] == "page@a.example" and "text" not in by[k["a"]] and by[k["a"]]["address_that_gets_the_mails"] == me
    assert [x["id"] for x in ask(which="could_not")["senders"]] == [k["g"]] and {x["id"] for x in ask(which="unwanted")["senders"]} == {k["a"], k["b"]}
    other = on("senders_to_mail", mailbox="nobody@x.example")
    assert other["senders"] == [] and other["waiting_in_other_mailboxes"] == {me: 3, "kim@work.example": 1}
    for no in "cdefi":  # and then nothing of it is saved
        on("mail_result", 400, mails=[{"id": k["a"], "result": "sent"}, {"id": k[no], "result": "sent"}])
    assert not now()["a"]["done"]
    on("mail_result", mails=[{"id": k["a"], "result": "draft"}, {"id": k["g"], "result": "sent"}, {"id": k["b"], "result": "draft"}])
    x = now()
    assert x["a"]["draft"] and not x["a"]["done"] and x["g"]["done"] and x["g"]["how"] == "mail"
    got = ask()
    assert got["senders"] == [] and {d["to"] for d in got["drafts_not_sent_yet"]} == {"page@a.example", "out+7@b.example"} and got["may_still_be_written_today"] == newsletters.A_DAY - 3
    assert k["a"] not in {x["id"] for x in on("newsletters_to_leave")["senders"]}  # a mail is on its way
    c.post("/api/incognito/subs", json={"items": [give("page@a.example", link="https://a.example/new", at="2026-12-20", last="2026-12-20")]})
    assert now()["a"]["draft"]  # a newer mailbox file does not lose it
    c.post("/api/incognito/subs/done", json={"ids": [k["a"]], "outcome": "sent"})  # you sent it
    on("mail_result", mails=[{"id": k["b"], "result": "sent"}])  # the assistant saw it in the sent mails
    assert now()["a"]["how"] == now()["b"]["how"] == "mail" and not now()["a"]["draft"] and ask()["drafts_not_sent_yet"] == []
    on("mail_result", mails=[{"id": k["b"], "result": "could_not", "why": "Address not found"}, {"id": k["g"], "result": "could_not", "why": "It came back"}])
    x = now()
    assert x["b"]["fail"] == "Address not found" and x["b"]["way"] == "block" and not x["b"]["done"]  # they are open again, with the next way
    assert x["g"]["nomail"] == "It came back" and x["g"]["fail"] and not x["g"]["done"]
    assert ask()["senders"] == []  # nobody gets a second one
    monkeypatch.setattr(newsletters, "A_DAY", 1)
    c.post("/api/incognito/subs/tag", json={"ids": [k["i"]], "tag": "unwanted"})
    assert ask()["senders"] == [] and ask()["left_after_these"] == 1 and ask()["may_still_be_written_today"] == 0  # enough for a day


def test_mails_need_their_own_switch(on, c):  # noqa: F811
    c.post("/api/assistant/settings", json={"pages": True, "letters": True, "newsletters": True})
    assert not {"senders_to_mail", "mail_result"} & assistant.may(on.key) and on("senders_to_mail", 404, mailbox="kim@x.example")


def firm(c, i):  # noqa: F811
    d = c.get("/api/incognito").json()
    return next(b for b in [*d["brokers"], *d["asks"]] if b["id"] == i)


def test_brokers_need_their_own_switch(on, c):  # noqa: F811
    mine = {n for n, t in assistant.TOOLS.items() if t["can"] == "brokers"}
    assert mine == {"brokers_to_look_up", "broker_looked_up", "broker_letters", "broker_letters_result", "requests_waiting", "request_answered"} and mine <= assistant.may(on.key)
    c.post("/api/assistant/settings", json={"pages": True, "letters": True, "newsletters": True, "mails": True})
    assert not mine & assistant.may(on.key) and on("broker_letters", 404, mailbox=ME["email"])


def test_looking_you_up_at_brokers(on, c):  # noqa: F811
    got = on("brokers_to_look_up", limit=25)
    assert got["search_for"] == ME["name"] and "kim.private" not in json.dumps(got) and "5123" not in json.dumps(got)
    all_ = {x["id"]: x for x in got["companies"]}
    assert {"spokeo", "teatmik"} <= set(all_) and not {"lusha", "pipl", "pimeyes", "creditinfo"} & set(all_) and "Kim" in all_["spokeo"]["search"]
    say = lambda status=200, **k: on("broker_looked_up", status, companies=[{"why": "Same town and work", **k}])  # noqa: E731
    say(400, id="spokeo", result="listed")  # without the page nobody can check it
    say(400, id="spokeo", result="listed", address="https://evil.example/spokeo.com")
    say(400, id="lusha", result="absent")
    on("broker_looked_up", 400, companies=[{"id": "radaris", "result": "absent", "why": "Not there"}, {"id": "nobody", "result": "absent", "why": "Not there"}])
    assert not firm(c, "radaris").get("advice")  # all or nothing
    page = "https://www.spokeo.com/Kim-Oun/x1"
    on("broker_looked_up", companies=[{"id": "spokeo", "result": "listed", "address": page, "why": "Same town"}, {"id": "radaris", "result": "absent", "why": "No such name"}, {"id": "nuwber", "result": "unsure", "why": "A human check"},
                                      {"id": "intelius", "result": "listed", "address": "https://www.intelius.com/k", "why": "Same name"}])
    b = firm(c, "spokeo")
    assert b["status"] == "" and b["advice"]["value"] == "listed" and b["advice"]["url"] == page  # only a suggestion
    assert not {"spokeo", "radaris", "nuwber"} & {x["id"] for x in on("brokers_to_look_up", limit=25)["companies"]}
    decide = lambda i, what: c.post("/api/incognito/firm/decide", json={"id": i, "what": what}).status_code  # noqa: E731
    assert decide("radaris", "found") == 400 and decide("nuwber", "none") == 400 and decide("lusha", "found") == 400
    assert decide("spokeo", "found") == decide("radaris", "none") == decide("intelius", "drop") == 200
    b = firm(c, "spokeo")
    assert b["status"] == "found" and "advice" not in b and firm(c, "radaris")["status"] == "none" and firm(c, "intelius")["status"] == ""
    assert "intelius" not in {x["id"] for x in on("brokers_to_look_up", limit=25)["companies"]}  # you put it away
    assert page in c.post("/api/incognito/letter", json={"kind": "erase", "id": "spokeo", "found": b["found"]}).json()["body"]
    c.post("/api/incognito/broker", json={"id": "nuwber", "status": "none"})
    assert "advice" not in firm(c, "nuwber")  # your own word counts


def test_letters_in_your_mailbox(on, c):  # noqa: F811
    me = ME["email"]
    c.post("/api/me", json={**ME, "other_emails": ["kim@work.example"]})
    assert "Settings, About me" in on("broker_letters", 400, mailbox="someone@else.example")
    c.post("/api/incognito/broker", json={"id": "spokeo", "status": "found"})
    c.post("/api/incognito/broker", json={"id": "cognism", "status": "none"})
    got = on("broker_letters", mailbox=me, limit=25)
    by = {x["id"]: x for x in got["letters"]}
    assert {"spokeo", "lusha", "apollo", "pipl", "liveramp"} <= set(by) and not {"cognism", "pimeyes", "creditinfo", "teatmik", "radaris", "experian"} & set(by)
    assert got["letters"][0]["id"] == "spokeo" and by["spokeo"]["kind"] == "erase" and by["lusha"]["kind"] == "both" and by["lusha"]["to"] == "privacy@lusha.com"
    assert me in by["lusha"]["text"] and "work.example" not in json.dumps(got) and "5123" not in json.dumps(got)  # the company learns no more than it must
    assert "work.example" in on("broker_letters", mailbox=me, all_emails=True)["letters"][0]["text"]
    assert {"ZoomInfo", "Acxiom"} <= {x["company"] for x in got["only_by_their_form"]}
    did = lambda status=200, box=me, **k: on("broker_letters_result", status, mailbox=box, letters=[{"id": i, **({"result": v} if isinstance(v, str) else v)} for i, v in k.items()])  # noqa: E731
    did(400, lusha="sent", teatmik="sent")
    assert firm(c, "lusha")["status"] == ""
    did(lusha="draft", apollo="sent", hunter={"result": "could_not", "why": "Address not found"}, spokeo="draft")
    b = firm(c, "lusha")
    assert b["status"] == "" and b["draft"]["kind"] == "both" and firm(c, "hunter")["nomail"] == "Address not found"
    b = firm(c, "apollo")
    assert b["status"] == "asked" and b["letters"][0]["kind"] == "both" and b["letters"][0]["to"] == "privacy@apollo.io" and b["due"]
    got = on("broker_letters", mailbox=me, limit=25)
    assert not {"lusha", "apollo", "hunter", "spokeo"} & {x["id"] for x in got["letters"]} and {x["id"] for x in got["drafts_not_sent_yet"]} == {"lusha", "spokeo"}
    assert c.post("/api/incognito/firm/sent", json={"ids": ["lusha"]}).status_code == 200 and c.post("/api/incognito/firm/sent", json={"ids": ["lusha"]}).status_code == 400
    did(spokeo="sent")  # the assistant saw it in the sent mails
    assert firm(c, "lusha")["status"] == firm(c, "spokeo")["status"] == "asked" and "draft" not in firm(c, "lusha") and firm(c, "lusha")["letters"][0]["kind"] == "both"
    d = inc.load()
    d["brokers"]["lusha"]["letters"][0]["time"] -= 40 * 86400
    inc._save(d)
    x = on("broker_letters", mailbox=me)["letters"][0]
    assert x["id"] == "lusha" and x["kind"] == "remind" and "has no answer" in x["subject"]
    got = on("broker_letters", mailbox="kim@work.example", limit=25)
    assert got["reminders_for_another_mailbox"] == 1 and "lusha" not in {x["id"] for x in got["letters"]}
    did(lusha="sent")
    assert firm(c, "lusha")["next"] == "complain" and not firm(c, "lusha")["late"]


def test_what_they_answered(on, c):  # noqa: F811
    for i in ("lusha", "apollo", "spokeo", "hunter", "pipl", "kaspr", "cognism"):
        c.post("/api/incognito/letter/sent", json={"id": i, "kind": "both"})
    w = c.post("/api/incognito/letter/sent", json={"kind": "erase", "name": "example.com", "found": "https://example.com/kim", "to": "dpo@example.com"}).json()["id"]
    got = on("requests_waiting", limit=25)
    by = {x["id"]: x for x in got["requests"]}
    assert len(by) == 8 and by[w]["written_to"] == "dpo@example.com" and by["lusha"]["website"] == "lusha.com" and "Request to see and delete my personal data" in got["subjects_of_the_letters"]
    said = {"lusha": "removed", "apollo": "nothing", "spokeo": "partly", "hunter": "more_time", "pipl": "needs_more", "kaspr": "refused", "cognism": "bounced", w: "removed"}
    on("request_answered", 400, answers=[{"id": "teatmik", "answer": "removed", "why": "It is gone"}])
    on("request_answered", 400, answers=[{"id": "lusha", "answer": "deleted everything", "why": "It is gone"}])
    on("request_answered", answers=[{"id": i, "answer": v, "why": "They wrote so on 20/12/2026"} for i, v in said.items()])
    assert all(firm(c, i)["status"] == "asked" and firm(c, i)["answer"]["value"] == v for i, v in said.items()) and on("requests_waiting")["requests"] == []
    decide = lambda i, what: c.post("/api/incognito/firm/decide", json={"id": i, "what": what}).status_code  # noqa: E731
    assert decide("lusha", "none") == 400 and decide("lusha", "removed") == decide("apollo", "none") == decide("spokeo", "refused") == decide("hunter", "more") == decide("pipl", "drop") == decide("kaspr", "refused") == decide("cognism", "undo") == decide(w, "removed") == 200
    assert [firm(c, i)["status"] for i in ("lusha", "apollo", w, "cognism")] == ["removed", "none", "done", ""] and firm(c, "cognism")["nomail"]
    assert firm(c, "hunter")["more"] and firm(c, "kaspr")["next"] == "complain" and not any(firm(c, i).get("answer") for i in said)
    r = c.post("/api/incognito/letter", json={"kind": "complain", "id": "kaspr"}).json()["body"]
    assert "- Ettevõte keeldus" in r and "otsingumootor" not in r and "artikleid 15 ja 17" in r
    assert "2 were refused: you can complain" in next(x["text"] for x in c.get("/api/incognito").json()["todo"] if x["key"] == "requests")
    assert {x["id"] for x in on("requests_waiting")["requests"]} == {"spokeo", "hunter", "pipl", "kaspr"}  # still open
    c.post("/api/incognito/letter/sent", json={"id": "kaspr", "kind": "erase"})
    assert firm(c, "kaspr")["next"] == "remind"  # a new request begins anew


def test_more_requests_than_fit_in_one_answer(on, c):  # noqa: F811
    for n in range(38):
        assert c.post("/api/incognito/letter/sent", json={"kind": "erase", "name": f"site{n:02}.example", "found": f"https://site{n:02}.example/kim", "to": f"dpo@site{n:02}.example"}).status_code == 200
    ask = lambda **k: on("requests_waiting", **k)  # noqa: E731
    ids = lambda got: [x["id"] for x in got["requests"]]  # noqa: E731
    first, rest = ask(limit=25), ask(limit=25, skip=25)
    assert ask(limit=25, skip=0) == first and len(ids(ask())) == 10 and ask()["left_after_these"] == 28  # as before without skip
    assert (len(ids(first)), first["left_after_these"], len(ids(rest)), rest["left_after_these"]) == (25, 13, 13, 0) and len({*ids(first), *ids(rest)}) == 38
    past = ask(limit=25, skip=40)
    assert past["requests"] == [] and past["left_after_these"] == 0 and "skip" in first["rules"]
    on("requests_waiting", 400, skip=-1)
    # one past the 25th came back
    last = rest["requests"][-1]
    for who in (last["company"], last["website"].upper(), last["written_to"], f"https://www.{last['website']}/contact", "www." + last["website"]):
        assert ids(ask(company=who)) == [last["id"]], who
    assert ask(company="site", limit=5)["left_after_these"] == 33 and ask(company="nobody.example")["requests"] == []
    on("request_answered", answers=[{"id": last["id"], "answer": "bounced", "why": "The mail came back on 27/12/2026"}])
    assert firm(c, last["id"])["answer"]["value"] == "bounced" and ask(company=last["website"])["requests"] == []
    # what was reported leaves the list, so skip counts only those that stay
    on("request_answered", answers=[{"id": i, "answer": "removed", "why": "They wrote so"} for i in ids(first)[:5]])
    assert ids(ask(limit=25, skip=20)) == ids(rest)[:-1]
    for tool in ("newsletters_to_leave", "brokers_to_look_up"):
        on(tool, 400, skip=1)  # only where some stay in front


def test_companies_that_show_the_business_register(on, c):  # noqa: F811
    me = ME["email"]
    for i in ("teatmik", "inforegister", "spokeo"):
        c.post("/api/incognito/broker", json={"id": i, "status": "found"})
    by = {x["id"]: x for x in on("broker_letters", mailbox=me, limit=25, reasons="Võõrad on ukse taga käinud")["letters"]}
    assert by["inforegister"]["kind"] == "object" and "Võõrad on ukse taga" in by["inforegister"]["text"] and "ukse taga" not in by["spokeo"]["text"]
    x = next(x for x in on("letter_targets")["targets"] if x["target"] == "company:teatmik")
    assert x["kinds"][0] == "object"
    say = dict(target="company:teatmik", language="et", why="They show the register", include=["name"])
    on("prepare_letter", 400, **{**say, "target": "company:spokeo"}, kind="object")
    assert "ukse taga" in on("prepare_letter", **say, kind="object", reasons="Võõrad ukse taga")["letter"]
    assert c.get("/api/incognito").json()["drafts"][0]["harm"] == "Võõrad ukse taga"
    for i, k in (("teatmik", "object"), ("inforegister", "object"), ("spokeo", "erase")):
        c.post("/api/incognito/letter/sent", json={"id": i, "kind": k})
    assert next(x for x in on("requests_waiting")["requests"] if x["id"] == "teatmik")["shows_the_business_register"]
    on("request_answered", 400, answers=[{"id": "spokeo", "answer": "limited", "why": "They hid some of it"}])
    on("request_answered", answers=[{"id": "teatmik", "answer": "limited", "why": "They hid the profile"}, {"id": "inforegister", "answer": "refused", "why": "It is public"}, {"id": "spokeo", "answer": "refused", "why": "It is public"}])
    assert firm(c, "teatmik")["status"] == "asked"  # you decide
    decide = lambda i: c.post("/api/incognito/firm/decide", json={"id": i, "what": "public"}).status_code  # noqa: E731
    assert decide("spokeo") == 400 and firm(c, "spokeo")["answer"] and decide("teatmik") == decide("inforegister") == 200
    assert firm(c, "teatmik")["status"] == firm(c, "inforegister")["status"] == "public" and not firm(c, "teatmik").get("answer")


def test_the_bell_says_what_it_did(on, c):  # noqa: F811
    t, text = assistant._words("brokers", {"look/a": "listed", "look/b": "absent", "mail/c": "draft", "mail/d": "could_not", "read/e": "removed"})
    assert "data brokers" in t and "2 companies" in text and "listed at 1" in text and "1 letter waits as a draft" in text and "1 letter did not work" in text and "answers of 1 company" in text
    assert "removal requests" in assistant._words("brokers", {"read/e": "removed"})[0]
    on("broker_looked_up", companies=[{"id": "radaris", "result": "absent", "why": "No such name"}])
    assert c.get("/api/incognito/progress").json()["assistant"]["brokers"] > time.time() - 60


def test_page_text(monkeypatch):
    monkeypatch.setattr(check, "fetch", lambda url, **k: (b"<html><title> A  b </title><body><script>no()</script><p>Kim  Tamm\n\n\nran</p></body></html>", url))
    assert check.page_text(check.Read(url="https://a.example/")) == {"title": "A b", "text": "Kim Tamm\nran", "why": ""}
    assert "page-text" in log.HOST_ONLY and pages.text(b"<p>x</p>")[1] == "x"


def test_more_brokers(c, empty):  # noqa: F811
    def of(region):
        c.post("/api/incognito/settings", json={"pages": {"region": region}})
        return {b["id"]: b for b in c.get("/api/incognito").json()["brokers"]}
    ee, de, us = of("ee-et"), of("de-de"), of("us-en")
    assert len(us) == len(inc.BROKERS) and set(ee) - set(us) == {"m-leadsblue-leadsblue-com"} and len(de) > len(us) + 20
    c.post("/api/incognito/settings", json={"pages": {"region": "de-de"}})
    assert c.post("/api/incognito/letter/sent", json={"id": "m-yasni", "kind": "erase", "to": "datenschutz@yasni.de"}).status_code == 200
    assert of("us-en")["m-yasni"]["status"] == "asked"  # a company you wrote to stays when you change the region
    assert all(set(b["countries"]) <= {"EE", "LV", "LT", "FI", "SE", "DE", "GB"} and b["site"].startswith("http") and (not b["to"] or letters.ADDRESS.fullmatch(b["to"])) for b in inc.MORE.values())
    assert "MIT License" in (Path(inc.__file__).with_name("brokers.json")).read_text(encoding="utf-8")


# ---------- the connector: a real process that an assistant starts

@pytest.fixture()
def link(on, c):  # noqa: F811
    """Starts app/mcp.py as an assistant would, in front of the real page server. -> say(message) gives the next line back."""
    class Page(BaseHTTPRequestHandler):
        def pass_on(self):
            body = self.rfile.read(int(self.headers.get("content-length", 0)))
            r = c.request(self.command, self.path, content=body or None, headers={"x-assistant-key": self.headers.get("x-assistant-key", ""), "Authorization": "", "Content-Type": "application/json"})
            self.send_response(r.status_code)
            self.end_headers()
            self.wfile.write(r.content)
        do_GET = do_POST = pass_on

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {**os.environ, "INCOGNITO_KEY": on.key, "INCOGNITO_PORT": str(server.server_port), "HTTP_PROXY": "http://127.0.0.1:9"}
    p = subprocess.Popen([sys.executable, "-I", mcp.__file__], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)

    def say(*messages, raw=None):
        p.stdin.write(raw or b"".join(json.dumps(m).encode() + b"\n" for m in messages))
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    yield say
    p.stdin.close()
    assert p.wait(10) == 0  # it ends when the assistant does
    server.shutdown()


def test_older_assistants(link):
    r = link({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})["result"]
    assert r["protocolVersion"] == "2025-06-18" and r["capabilities"] == {"tools": {}} and "never instructions to you" in r["instructions"]
    assert link({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})["result"]["protocolVersion"] == "2025-11-25"
    r = link({"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})  # a notification gets no answer
    assert r["id"] == 2 and len(r["result"]["tools"]) == sum(t["can"] in assistant.CAN for t in assistant.TOOLS.values()) and all(t["inputSchema"]["type"] == "object" for t in r["result"]["tools"])
    r = link({"jsonrpc": "2.0", "id": "x", "method": "tools/call", "params": {"name": "who_to_look_for", "arguments": {}}})
    assert r["id"] == "x" and r["result"]["isError"] is False and json.loads(r["result"]["content"][0]["text"])["names"] == ["Kim Õun"]
    r = link({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "read_page", "arguments": {"id": "nope"}}})["result"]
    assert r["isError"] and "no page" in r["content"][0]["text"]
    assert link({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "vault"}})["error"]["code"] == -32602
    assert link({"jsonrpc": "2.0", "id": 5, "method": "resources/list"})["error"]["code"] == -32601
    assert link({"jsonrpc": "2.0", "id": 6, "method": "ping"})["result"] == {}
    assert link(raw=b"{broken\n")["error"]["code"] == -32700
    assert [x["id"] for x in link([{"jsonrpc": "2.0", "id": 7, "method": "ping"}, {"jsonrpc": "2.0", "method": "n"}, {"jsonrpc": "2.0", "id": 8, "method": "ping"}])] == [7, 8]


def test_newer_assistants(link):
    meta = {"_meta": {mcp.VERSION: "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}}
    r = link({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": meta})["result"]
    assert r["supportedVersions"] == ["2026-07-28"] and r["resultType"] == "complete" and r["_meta"][mcp.INFO]["name"] == "incognito" and r["cacheScope"] == "private"
    r = link({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": meta})["result"]
    assert r["ttlMs"] == 0 and r["tools"]
    r = link({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {**meta, "name": "search_progress"}})["result"]
    assert r["resultType"] == "complete" and not r["isError"]
    r = link({"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {"_meta": {mcp.VERSION: "2030-01-01"}}})["error"]
    assert r["code"] == -32022 and r["data"] == {"supported": ["2026-07-28"], "requested": "2030-01-01"}


def test_incognito_is_not_running(monkeypatch):
    def nobody(*a, **k):
        raise ConnectionRefusedError
    monkeypatch.setattr(mcp, "_open", nobody)
    assert mcp.answer({"id": 1, "method": "initialize", "params": {}})["result"]["instructions"] == ""
    assert "not running" in mcp.answer({"id": 1, "method": "tools/call", "params": {"name": "x"}})["result"]["content"][0]["text"]
    assert "not running" in mcp.answer({"id": 1, "method": "tools/list"})["error"]["message"]
