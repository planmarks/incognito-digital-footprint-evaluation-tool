"""Your own Claude, started from the page: off until you say so, one job at a time, only that job's tools, and nothing is sent."""
import sys
import time

import pytest
from fastapi.testclient import TestClient
from test_private import c, empty  # noqa: F401

from app import claude as helper
from private import assistant, claude, mailbox, main, newsletters, notify
from private import incognito as inc

HELPER = {"x-notify-key": "n" * 40}
FINE = {"found": True, "signed_in": True, "version": "2.1.358 (Claude Code)"}
MAIL = "Welcome! For kim@x.ee, also friend@other.ee and kimo_77. Your handle here is moonwalker. Password: hunter2x"


@pytest.fixture()
def go(c, empty, monkeypatch):  # noqa: F811
    """Switched on, with mails, pages and newsletters. -> a function that asks as the helper does"""
    monkeypatch.setenv("INCOGNITO_NOTIFY_KEY", "n" * 40)
    monkeypatch.setattr(inc, "installed", lambda: None)
    claude._job.clear()
    claude._helper.update(time=0.0, found=False, signed_in=False, version="", look=False)
    assert c.post("/api/me", json={"name": "Kim Tamm", "email": "kim@x.ee", "usernames": ["kimo_77"]}).status_code == 200
    hosts = [f"site{i}.example" for i in range(20)]
    mailbox.add([{"host": h, "name": "Site", "first": "2015-01-01", "last": "2019-01-01", "n": 3, "why": ["welcome"], "to": ["kim@x.ee"]} for h in hosts], 60)
    mailbox.keep([{"host": h, "date": "2015-01-01", "kind": "welcome", "sender": f"hi@{h}", "subject": "Welcome", "to": ["kim@x.ee"], "text": MAIL} for h in hosts])
    bare = TestClient(main.app, base_url="http://localhost:8091")

    def ask(path="next", status=200, headers=HELPER, **body):
        r = bare.post("/api/claude/" + path, json=body or FINE, headers=headers)
        assert r.status_code == status, r.text
        return r.json()

    def tool(key, name, status=200, **args):
        r = bare.post("/api/assistant", json={"tool": name, "args": args}, headers={"x-assistant-key": key})
        assert r.status_code == status, r.text
        return r.json()["result"] if status == 200 else r.json()["detail"]
    ask.tool, ask.bare = tool, bare
    c.post("/api/claude/settings", json={"on": True})
    yield ask
    claude._job.clear()


def test_off_until_you_switch_it_on(c, empty, monkeypatch):  # noqa: F811
    claude._job.clear()
    assert c.get("/api/claude").json() == {"on": False, "missing": "", "version": claude._helper["version"], "job": None, "left": {}}
    r = c.post("/api/claude/start", json={"kind": "mail"})
    assert r.status_code == 400 and "Switch Claude on" in r.json()["detail"]


def test_says_what_is_missing(c, go):  # noqa: F811
    says = lambda: c.post("/api/claude/start", json={"kind": "mail"}).json().get("detail", "")  # noqa: E731
    assert "helper" in says() and c.get("/api/claude").json()["missing"] == "helper"
    assert go(found=False, signed_in=False)["look"] is True and "not installed" in says()
    assert go(found=True, signed_in=False)["look"] is False and "not signed in" in says()
    go()
    assert c.get("/api/claude").json()["missing"] == ""


def test_keys_open_only_their_own(c, go):  # noqa: F811
    go(status=403, headers={"x-notify-key": "x" * 40})
    assert go.bare.post("/api/claude/start", json={"kind": "mail"}, headers=HELPER).status_code == 401  # the helper cannot start a job by itself
    go()
    c.post("/api/claude/start", json={"kind": "mail"})
    job = go()["job"]
    assert set(job["tools"]) == {"mails_to_read", "usernames_found"} == {t["name"] for t in go.bare.get("/api/assistant/tools", headers={"x-assistant-key": job["key"]}).json()["tools"]}
    for other in ("pages_to_judge", "prepare_letter", "newsletters_to_leave", "write_mails"):
        go.tool(job["key"], other, 404)
    # an assistant from outside never gets these, whatever is allowed
    c.post("/api/assistant/settings", json={"pages": True, "letters": True, "newsletters": True})
    assert not assistant.may() & {"mails_to_read", "usernames_found", "senders_to_write_to", "write_mails"}
    c.post("/api/claude/stop", json={})
    go.tool(job["key"], "mails_to_read", 403)


def test_usernames_in_rounds(c, go):  # noqa: F811
    go()
    assert c.post("/api/claude/start", json={"kind": "mail"}).json()["total"] == 20
    keys = []
    for left in (8, 0):
        job = go()["job"]
        keys.append(job["key"])
        got = go.tool(job["key"], "mails_to_read", limit=12)
        text = str(got)
        assert "moonwalker" in text and not any(w in text for w in ("kim@x.ee", "friend@other.ee", "kimo_77", "hunter2x"))
        saved = go.tool(job["key"], "usernames_found", websites=[{"website": x["website"], "usernames": ["MoonWalker", "invented_9", "kimo_77"]} for x in got["websites"]] + [{"website": "else.example", "usernames": ["moonwalker"]}])
        assert saved == {"saved": len(got["websites"]), "websites_not_asked_about": ["else.example"]}  # only what the mails say
        assert c.get("/api/incognito/progress").json()["assistant"]["active"]
        go("done", id=job["id"], ok=True)
        assert c.get("/api/claude").json()["job"]["left"] == left
    j = c.get("/api/claude").json()["job"]
    assert j["state"] == "done" and j["note"] == "Finished." and keys[0] != keys[1] and go()["job"] is None
    x = inc.load()["results"]["mailbox"]["items"][0]
    assert x["users"] == x["ai"] == ["moonwalker"] and "username/moonwalker" not in inc.load()["marks"]  # you mark it
    assert "nothing left" in c.post("/api/claude/start", json={"kind": "mail"}).json()["detail"]
    mailbox.keep([{"host": "site3.example", "date": "2016-01-01", "kind": "reset", "sender": "hi@site3.example", "subject": "New password", "to": [], "text": "Hi"}])
    assert [x["host"] for x, _ in mailbox.unread()] == ["site3.example"]  # a new mail is read
    [n] = notify._load()["items"]
    assert "1 possible username " in n["title"] and "20 websites" in n["text"]


def test_a_job_always_ends(c, go):  # noqa: F811
    def job():
        return c.get("/api/claude").json()["job"]

    def start():
        go()
        assert c.post("/api/claude/start", json={"kind": "mail"}).status_code == 200
        return go()["job"]["id"]
    go("done", id=start(), ok=True)
    assert job()["state"] == "done" and "20 were left out" in job()["note"]  # nothing done: not again and again
    go("done", id=start(), ok=False, said="Invalid API key · Please run /login")
    assert job()["bad"] and "not signed in" in job()["note"]
    go("done", id=start(), ok=False, said="You've hit your session limit · resets 5pm")
    assert "limit" in job()["note"] and "kept" in job()["note"]
    i = start()
    assert go(**FINE, running=i)["stop"] is False
    c.post("/api/claude/stop", json={})
    assert go(**FINE, running=i)["stop"] is True and job()["note"].startswith("Stopped")
    start()
    go()  # the helper is there, but knows nothing of the job
    assert "restarted" in job()["note"]
    start()
    claude._job["heard"] -= 100
    assert "stopped answering" in job()["note"]
    i = start()
    c.post("/api/claude/settings", json={"on": False})
    assert go(**FINE, running=i)["stop"] is True and go()["on"] is False


def subs(*rows):
    newsletters.add([{"sender": s, "to": "kim@x.ee", "name": "Shop", "subject": "Allahindlus kimo_77", "n": 5, "first": "2025-01-01", "last": "2026-12-01", "at": "2026-12-01", "forged": False,
                      "post": "", "link": "https://shop.example/unsub?x=1", "mail": "", "alt": "", **more} for s, more in rows])
    ids = {x["sender"]: x["id"] for x in newsletters.state()["items"]}
    if new := [x["id"] for x in newsletters.state()["items"] if not x["fail"]]:
        newsletters.done(new, "failed")
    return ids


def test_mails_to_newsletters(c, go):  # noqa: F811
    ids = subs(("news@shop.example", {}), ("info@two.example", {}), ("no-reply@a.example", {}), ("donotreply@b.example", {}), ("x@forged.example", {"forged": True}), ("m@mail.example", {"mail": "mailto:out@mail.example?subject=stop"}))
    assert {x["sender"] for _, x in newsletters.to_write()} == {"news@shop.example", "info@two.example"}
    go()
    c.post("/api/claude/start", json={"kind": "write"})
    key, good = go()["job"]["key"], "Palun eemaldage [address] oma nimekirjadest. Teie link ei töötanud."
    rows = go.tool(key, "senders_to_write_to", limit=25)["senders"]
    assert len(rows) == 2 and "kim@x.ee" not in str(rows) and "kimo_77" not in str(rows)
    one = lambda **k: {"mails": [{"id": ids["news@shop.example"], "subject": "Eemaldage mind", "text": good, **k}]}  # noqa: E731
    for bad in (one(text=good.replace("[address]", "me")), one(text=good + " https://evil.example"), one(text=good + " a@b.ee"), one(text=good + " [phone 1]"), one(id="0" * 16), one(id=ids["x@forged.example"])):
        go.tool(key, "write_mails", 400, **bad)
    assert go.tool(key, "write_mails", mails=[one()["mails"][0], {**one()["mails"][0], "id": ids["info@two.example"]}]) == {"saved": 2}
    now = lambda s: next(x for x in c.get("/api/incognito/subs").json()["items"] if x["sender"] == s)  # noqa: E731
    assert now("news@shop.example")["wrote"]["text"] == good.replace("[address]", "kim@x.ee") and not now("news@shop.example")["done"]  # nothing was sent
    assert newsletters.to_write() == []
    subs(("news@shop.example", {"last": "2026-12-05"}))  # reading a mailbox again keeps the mail
    assert now("news@shop.example")["wrote"]
    assert c.post("/api/incognito/subs/done", json={"ids": [ids["news@shop.example"]], "outcome": "sent"}).status_code == 200
    assert c.post("/api/incognito/subs/unwrite", json={"id": ids["info@two.example"]}).status_code == 200
    assert now("news@shop.example")["how"] == "mail" and now("news@shop.example")["done"] and not now("info@two.example")["wrote"]
    assert newsletters.to_write() == []  # neither is written to again


# ---------- the helper

def test_claude_gets_no_files_and_no_commands(tmp_path, monkeypatch):
    monkeypatch.setenv("INCOGNITO_NOTIFY_KEY", "secret")
    cmd = helper.command("claude", {"key": "k" * 43, "tools": ["mails_to_read"], "system": "S", "prompt": "P"}, tmp_path)
    of = lambda flag: cmd[cmd.index(flag) + 1]  # noqa: E731
    assert of("--tools") == "" and of("--allowedTools") == "mcp__incognito__mails_to_read" and of("--permission-mode") == "dontAsk" and of("--setting-sources") == ""
    assert "--strict-mcp-config" in cmd and "--no-session-persistence" in cmd and not any("k" * 43 in x or x == "P" for x in cmd)  # the key is not in the list of running programs
    assert "k" * 43 in (tmp_path / "tools.json").read_text() and not any(k.startswith("INCOGNITO_") for k in helper.env())


def test_what_claude_said():
    assert helper.outcome(0, '{"type":"result","subtype":"success","is_error":false,"result":"Done"}', "") == (True, "")
    assert helper.outcome(0, '{"type":"result","subtype":"success","is_error":true,"result":"Not logged in"}', "") == (False, "Not logged in")
    assert helper.outcome(1, '{"type":"result","subtype":"error_max_turns","is_error":true}', "") == (False, "error_max_turns")
    assert helper.outcome(1, "", "error: unknown option") == (False, "error: unknown option")


def test_stop_ends_the_program(monkeypatch):
    job = {"id": "a", "key": "k", "tools": [], "system": "", "prompt": "hello"}
    monkeypatch.setattr(helper, "ask", lambda path, body, key: {"stop": True})
    monkeypatch.setattr(helper, "command", lambda *a: [sys.executable, "-c", "import time; time.sleep(60)"])
    began = time.time()
    assert helper.work("claude", job, FINE, "n", every=0.3) == (False, "Stopped.") and time.time() - began < 15
    monkeypatch.setattr(helper, "ask", lambda path, body, key: {"stop": False})
    monkeypatch.setattr(helper, "command", lambda *a: [sys.executable, "-c", "import sys, json; print(json.dumps({'type': 'result', 'is_error': sys.stdin.read() != 'hello', 'result': 'x'}))"])
    assert helper.work("claude", job, FINE, "n", every=0.3) == (True, "")
