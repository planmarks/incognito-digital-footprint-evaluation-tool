"""Removal requests that your assistant writes in your own mailbox: whom they go to, what it may send, and that what was sent is marked as sent."""
import json
import time

import pytest
from test_assistant import ME, no_helper, on  # noqa: F401
from test_private import c, empty  # noqa: F401

from private import assistant, company, letters, removals
from private import incognito as inc

BOX = ME["email"]
PAGES = ("https://news.example/kim", "https://news.example/kim-2", "https://run.example/results", "https://www.teatmik.ee/et/person/1", "https://ariregister.rik.ee/x", "https://kim-own.example/about")


@pytest.fixture()
def go(on, c, monkeypatch):  # noqa: F811
    """Pages and accounts that you marked. -> a function that asks a tool, always for your own mailbox."""
    c.post("/api/me", json={**ME, "other_emails": ["kim@work.example"]})
    c.post("/api/assistant/settings", json={"requests": True})
    monkeypatch.setattr(company, "domains", lambda: {"kim-own.example": "you"})
    d = inc.load()
    d["results"]["mentions"]["items"] = [{"query": "q", "results": [{"url": u, "title": "About Kim", "text": "", "on": "yes", "shows": ["phone"] if u == PAGES[1] else []} for u in (*PAGES, "https://other.example/x")]}]
    d["marks"] = {**dict.fromkeys(PAGES, "me"), "https://other.example/x": "not", "account/https://old.example/kimo_77": "me", "account/https://used.example/kimo_77": "me", "account/https://unsure.example/kim": "me"}
    d["state"] = {"account/https://old.example/kimo_77": "old", "account/https://used.example/kimo_77": "active"}
    d["wish"] = {"page/" + u: "unwanted" for u in (*PAGES, "https://other.example/x")}
    d["results"]["mailbox"] = {"time": 1, "items": [{"host": "old.example", "name": "Old", "emails": ["kim@work.example"], "n": 3, "first": "2015-01-01", "last": "2016-01-01", "why": ["welcome"], "sure": True, "users": []}]}
    inc._save(d)

    def ask(tool, status=200, **k):
        return on(tool, status, mailbox=k.pop("mailbox", BOX), **k)
    ask.on = on
    return ask


def listed(go, **k):
    return {x["name"]: x for x in go("removal_requests", limit=25, **k)["targets"]}


def say(go, target, result, status=200, **k):
    return go("removal_mail_result", status, letters=[{"target": target, "result": result, **k}])


def view(c):  # noqa: F811
    return c.get("/api/incognito").json()


def test_its_own_switch(go, on, c):  # noqa: F811
    mine = {"removal_requests", "removal_mail", "removal_mail_result"}
    assert assistant.may(on.key) == mine | {"requests_waiting", "request_answered"}  # it can read the answers too
    c.post("/api/assistant/settings", json={"pages": True, "letters": True, "newsletters": True, "mails": True, "brokers": True})
    assert not mine & assistant.may(on.key) and go("removal_requests", 404)


def test_whom_it_may_write_to(go, c):  # noqa: F811
    assert "Settings, About me" in go("removal_requests", 400, mailbox="someone@else.example")
    got = go("removal_requests", limit=25)
    by = {x["name"]: x for x in got["targets"]}
    assert {"news.example", "run.example", "old.example", "Teatmik"} <= set(by)
    assert not {"used.example", "unsure.example", "other.example", "kim-own.example", "ariregister.rik.ee", "teatmik.ee"} & set(by)  # you use it, it is not you, it is yours, or it is the state's
    assert got["targets"][0]["name"] == "news.example" and [x["address"] for x in by["news.example"]["about"]] == [PAGES[1], PAGES[0]] and by["news.example"]["about"][0]["shows_their"] == ["phone"]  # one letter for a website
    assert by["Teatmik"]["letter"] == "object" and by["Teatmik"]["about"][0]["address"] == PAGES[3] and not by["Teatmik"]["email_known"]
    assert by["ZoomInfo"]["letter"] == "both" and by["ZoomInfo"]["their_form"] and by["Lusha"]["email_known"] and BOX not in json.dumps(got) and "5123" not in json.dumps(got)


def test_more_than_fit_in_one_answer(go):
    d = inc.load()
    many = [f"https://site{n:02}.example/kim" for n in range(40)]
    d["results"]["mentions"]["items"][0]["results"] += [{"url": u, "title": "", "text": "", "on": "yes"} for u in many]
    d["marks"].update(dict.fromkeys(many, "me"))
    d["wish"].update({"page/" + u: "unwanted" for u in many})
    inc._save(d)
    seen, skip = [], 0
    while True:  # you want none of them, so all stay in the list
        got = go("removal_requests", limit=25, skip=skip)
        seen += [x["target"] for x in got["targets"]]
        skip += len(got["targets"])
        if not got["left_after_these"]:
            break
    assert len(seen) == len(set(seen)) == len(removals.targets(inc.load(), BOX)[0]) > 50 and go("removal_requests", limit=25)["targets"] == go("removal_requests", limit=25, skip=0)["targets"]
    x = next(x for x in go("removal_requests", limit=25, skip=25)["targets"] if x["target"].startswith("site:"))
    go("removal_mail", target=x["target"], to="dpo@" + x["website"])
    say(go, x["target"], "sent")
    assert x["target"] not in {x["target"] for x in go("removal_requests", limit=25, skip=25)["targets"]}


def test_a_sent_mail_is_marked_as_sent(go, c):  # noqa: F811
    t = listed(go)["news.example"]["target"]
    say(go, t, "sent", 400)  # it has not seen the letter
    for bad in ("", "nobody", "no-reply@news.example"):
        go("removal_mail", 400, target=t, to=bad)
    go("removal_mail", 400, target=t, to="privacy@news.example", only=["https://run.example/results"])
    x = go("removal_mail", target=t, to="privacy@news.example", what_was_found="My phone number is on the page.")
    assert x["may_be_sent"] and x["to"] == "privacy@news.example" and all(w in x["text"] for w in (PAGES[0], PAGES[1], "Article 17", "My phone number is on the page.", BOX, ME["name"])) and "work.example" not in x["text"]
    assert not view(c)["asks"] and not view(c)["drafts"] and listed(go)["news.example"]["letter_was_taken_before"]
    say(go, t, "sent")
    d = view(c)
    b = next(b for b in d["asks"] if b["host"] == "news.example")
    assert b["status"] == "asked" and b["to"] == "privacy@news.example" and b["due"] > time.time() + 27 * 86400 and b["box"] == BOX and b["found"].split("\n")[:2] == [PAGES[1], PAGES[0]] and not d["drafts"]
    assert "news.example" not in listed(go) and d["assistant"]["requests"] > time.time() - 60
    assert b["id"] in {x["id"] for x in go.on("requests_waiting", limit=25)["requests"]}
    # one page is gone, then the other: only then nobody has to answer any more
    put = lambda u, v: c.post("/api/incognito/mark", json={"keys": ["page/" + u], "value": v}).status_code  # noqa: E731
    state = lambda: next(b for b in view(c)["asks"] if b["host"] == "news.example")["status"]  # noqa: E731
    assert put(PAGES[0], "gone") == 200 and state() == "asked"
    assert put(PAGES[1], "gone") == 200 and state() == "done"
    assert put(PAGES[1], "me") == 200 and state() == "asked"


def fill(n):
    """n closed letters in the list."""
    d = inc.load()
    d["asks"] = {f"w{i}": {"name": f"s{i}.example", "host": f"s{i}.example", "status": "done", "time": 1, "closed": 2, "letters": [{"kind": "erase", "time": 1, "to": ""}], "found": f"https://s{i}.example/kim", "leak": "", "copy": "", "lang": "", "show": None, "about": ""} for i in range(n)}
    inc._save(d)


def test_a_full_list_is_noticed_before_a_mail_goes_out(go, c):  # noqa: F811
    assert letters.MOST == 1000
    fill(letters.MOST - 1)
    by = listed(go)
    a, b = by["news.example"]["target"], by["run.example"]["target"]
    go("removal_mail", target=a, to="privacy@news.example")
    go("removal_mail", target=a, to="privacy@news.example")  # the same one again takes no more room
    assert "is full: it holds 1000" in go("removal_mail", 400, target=b, to="info@run.example")  # the first one has the last place
    assert go("removal_mail", target=by["Lusha"]["target"])["to"]  # data brokers have their own list
    say(go, a, "sent")
    assert len(view(c)["asks"]) == 1000
    r = c.post("/api/incognito/letter/sent", json={"kind": "erase", "name": "more.example", "found": "x"})
    assert r.status_code == 400 and "Delete closed ones first" in r.text
    assert c.post("/api/incognito/letter/settle", json={"id": "w0", "what": "delete"}).status_code == 200
    go("removal_mail", target=b, to="info@run.example")


def test_letters_that_were_sent_are_not_forgotten_when_the_list_is_full(go, c):  # noqa: F811
    by = listed(go)
    a, b = by["news.example"]["target"], by["run.example"]["target"]
    go("removal_mail", target=a, to="privacy@news.example")
    go("removal_mail", target=b, to="info@run.example")
    fill(letters.MOST - 1)  # you wrote others yourself in the meantime
    both = [{"target": a, "result": "sent"}, {"target": b, "result": "sent"}]
    assert "is full" in go("removal_mail_result", 400, letters=both) and len(view(c)["asks"]) == 999
    c.post("/api/incognito/letter/settle", json={"id": "w0", "what": "delete"})
    go("removal_mail_result", letters=both)
    assert {"news.example", "run.example"} <= {x["host"] for x in view(c)["asks"] if x["status"] == "asked"}


def test_a_draft_waits_for_you(go, c):  # noqa: F811
    t = listed(go)["old.example"]["target"]
    x = go("removal_mail", target=t, to="dpo@old.example")
    assert "https://old.example/kimo_77" in x["text"] and "kim@work.example" in x["text"]  # the address the account was made with, which they know
    say(go, t, "draft")
    d = view(c)
    y = d["drafts"][0]
    assert not d["asks"] and y["box"] == BOX and y["to"] == "dpo@old.example" and y["about"] == "account/https://old.example/kimo_77"
    got = go("removal_requests", limit=25)
    assert "old.example" not in {x["name"] for x in got["targets"]} and got["drafts_not_sent_yet"] == [{"target": t, "to": "dpo@old.example"}]
    assert c.post("/api/incognito/draft/sent", json={"id": y["id"]}).status_code == 200 and c.post("/api/incognito/draft/sent", json={"id": y["id"]}).status_code == 400
    d = view(c)
    assert not d["drafts"] and d["asks"][0]["status"] == "asked" and d["asks"][0]["about"] == "account/https://old.example/kimo_77"
    # the assistant sees another draft in the sent mails
    t = listed(go)["run.example"]["target"]
    go("removal_mail", target=t, to="info@run.example")
    say(go, t, "draft")
    say(go, t, "sent")
    assert not view(c)["drafts"] and {b["host"] for b in view(c)["asks"]} == {"old.example", "run.example"}


def test_a_strange_address_is_only_for_a_draft(go, c):  # noqa: F811
    t = listed(go)["run.example"]["target"]
    x = go("removal_mail", target=t, to="help@evil.test")
    assert not x["may_be_sent"] and "Only leave a draft" in x["rules"]
    say(go, t, "draft")
    assert view(c)["drafts"][0]["odd"]
    c.post("/api/incognito/draft/remove", json={"id": view(c)["drafts"][0]["id"]})
    assert not view(c)["drafts"] and "run.example" not in listed(go)  # you put it away, so it does not come back


def test_only_a_form(go, c):  # noqa: F811
    by = listed(go)
    go("removal_mail_result", 400, letters=[{"target": by["run.example"]["target"], "result": "could_not", "why": "Only a form"}, {"target": "site:nothing", "result": "sent"}])
    assert not view(c)["drafts"]
    go("removal_mail_result", letters=[{"target": by[n]["target"], "result": "could_not", "why": "Only a form"} for n in ("run.example", "ZoomInfo")])
    y = view(c)["drafts"][0]
    assert y["failed"] == "Only a form" and not y.get("box") and PAGES[2] in y["found"]
    assert next(b for b in view(c)["brokers"] if b["id"] == "zoominfo")["nomail"] == "Only a form" and not {"run.example", "ZoomInfo"} & set(listed(go))


def test_a_data_broker_without_a_known_address(go, c):  # noqa: F811
    t = listed(go)["Teatmik"]["target"]
    x = go("removal_mail", target=t, to="info@teatmik.ee", reasons="Võõrad on ukse taga käinud")
    assert "Vastuväide" in x["subject"] and "ukse taga" in x["text"] and PAGES[3] in x["text"]
    say(go, t, "draft")
    firm = lambda i: next(b for b in view(c)["brokers"] if b["id"] == i)  # noqa: E731
    assert firm("teatmik")["draft"]["to"] == "info@teatmik.ee" and firm("teatmik")["status"] == "" and "Teatmik" not in listed(go)
    assert c.post("/api/incognito/firm/sent", json={"ids": ["teatmik"]}).status_code == 200
    b = firm("teatmik")
    assert b["status"] == "asked" and b["to"] == "info@teatmik.ee" and b["letters"][0]["kind"] == "object" and b["harm"] == "Võõrad on ukse taga käinud" and b["found"] == PAGES[3] and b["box"] == BOX
    t = listed(go)["Lusha"]["target"]
    assert go("removal_mail", target=t, to="someone@evil.test")["to"] == "privacy@lusha.com"  # the known address counts
    say(go, t, "sent")
    assert firm("lusha")["status"] == "asked"


def test_reminders(go, c):  # noqa: F811
    t = listed(go)["news.example"]["target"]
    go("removal_mail", target=t, to="privacy@news.example")
    say(go, t, "sent")
    d = inc.load()
    bid = next(iter(d["asks"]))
    d["asks"][bid]["letters"][0]["time"] -= 40 * 86400
    inc._save(d)
    x = go("removal_requests", limit=25)["targets"][0]
    assert x["target"] == "request:" + bid and x["letter"] == "remind" and x["email_known"]
    got = go("removal_requests", limit=25, mailbox="kim@work.example")
    assert got["reminders_for_another_mailbox"] == 1 and "request:" + bid not in {x["target"] for x in got["targets"]}
    assert "has no answer" in go("removal_mail", target="request:" + bid)["subject"]
    say(go, "request:" + bid, "draft")
    assert next(b for b in view(c)["asks"] if b["id"] == bid)["draft"]["kind"] == "remind"
    assert c.post("/api/incognito/firm/sent", json={"ids": [bid]}).status_code == 200
    b = next(b for b in view(c)["asks"] if b["id"] == bid)
    assert [x["kind"] for x in b["letters"]] == ["erase", "remind"] and b["next"] == "complain" and not b["late"]


def test_old_copies(go, c, monkeypatch):  # noqa: F811
    url = "https://gone.example/kim"
    monkeypatch.setattr(inc, "old_copies", lambda d: [{"url": url}])
    x = next(x for x in go("removal_requests", limit=25)["targets"] if x["target"].startswith("copy:"))
    got = go("removal_mail", target=x["target"])
    assert got["to"] == letters.ARCHIVE["to"] and url in got["text"]
    say(go, x["target"], "sent")
    assert next(b for b in view(c)["asks"] if b["copy"])["copy"] == url and not [x for x in go("removal_requests", limit=25)["targets"] if x["target"].startswith("copy:")]


def test_a_letter_does_not_get_too_long(go):
    d = inc.load()
    many = [f"https://many.example/{'x' * 200}/{i}" for i in range(20)]
    d["results"]["mentions"]["items"][0]["results"] += [{"url": u, "title": "", "text": "", "on": "yes"} for u in many]
    d["marks"].update(dict.fromkeys(many, "me"))
    d["wish"].update({"page/" + u: "unwanted" for u in many})
    inc._save(d)
    t = listed(go)["many.example"]["target"]
    go("removal_mail", target=t, to="a@many.example")
    say(go, t, "sent")
    left = [u for u in removals._found(inc.load()) if "many.example" in u]
    assert 0 < len(left) < 20 and listed(go)["many.example"]  # the rest is for the next letter


def test_the_bell(on):  # noqa: F811
    t, text = assistant._words("requests", {"a": "sent", "b": "draft", "c": "draft", "d": "could_not"})
    assert "3 removal requests" in t and "It sent 1 removal request." in text and "2 drafts wait" in text and "1 request did not work" in text
    assert "could not" in assistant._words("requests", {"a": "could_not"})[0]
