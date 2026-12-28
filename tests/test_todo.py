"""What to do next: a few steps for all findings together, each only while there is something to do."""
import time

from test_dossier import LEAK, full, say  # noqa: F401
from test_incognito import ANNA, clean, me  # noqa: F401
from test_newsletters import ONE, items, post, sub
from test_private import c  # noqa: F401

from private import files, newsletters, todo
from private import incognito as inc

GIT = "account/https://github.com/kimo"


def steps(c, who=""):  # noqa: F811
    return {x["key"]: x for x in c.get("/api/incognito" + (f"?person={who}" if who else "")).json()["todo"]}


def tick(c, key, yes=True):  # noqa: F811
    return c.post("/api/incognito/done", json={"key": key, "done": yes}).status_code


def change(fn):
    with files._lock:
        d = inc.load()
        fn(d)
        inc._save(d)


def test_leaks(full):  # noqa: F811
    assert steps(full) == {} and tick(full, "emails") == tick(full, "nothing") == 400  # nothing is marked correct yet
    say(full, ["leak/Old"])
    s = steps(full)
    assert list(s) == ["emails"] and s["emails"]["rows"] == [["Other mailboxes", ["kim@x.ee"], ""]] and "This email is in 1 leak." in s["emails"]["text"]
    me(full, usernames=["kimo"], other_emails=["two@y.com", "kim@gmail.com", "k@hotmail.com"], social={})
    change(lambda d: d["results"]["breaches"]["items"].extend({"email": e, "source": "X", "breaches": [LEAK]} for e in ("kim@gmail.com", "k@hotmail.com")))
    say(full, ["leak/Shop", "password/mail"])
    s = steps(full)
    assert {name: (about, url) for name, about, url in s["emails"]["rows"]} == {"Gmail": (["kim@gmail.com"], "https://mail.google.com/"), "Outlook": (["k@hotmail.com"], "https://outlook.live.com/mail/"), "Other mailboxes": (["kim@x.ee", "two@y.com"], "")}
    assert s["emails"]["rows"][-1][0] == "Other mailboxes" and "These 4 emails are in 2 leaks." in s["emails"]["text"]
    assert s["passwords"]["rows"] == [["From your vault", ["mail"], ""], ["Leaks with passwords", ["Shop"], ""]]  # the other leak held none
    say(full, ["leak/Old", "leak/Shop", "password/mail"], "not")
    assert steps(full) == {}


def test_ticking_off(full):  # noqa: F811
    say(full, ["leak/Shop", "password/mail"])
    assert tick(full, "emails") == 200
    s = steps(full)
    assert s["emails"]["done"] and s["emails"]["rows"] and not s["passwords"]["done"]
    new = {**LEAK, "name": "New", "domain": "new.ee"}  # another leak opens it again, for that leak only
    change(lambda d: d["results"]["breaches"]["items"][1]["breaches"].append(new))
    say(full, ["leak/New"])
    s = steps(full)["emails"]
    assert not s["done"] and s["n"] == 1 and s["rows"] == [["Other mailboxes", ["two@y.com"], ""]]
    assert tick(full, "emails") == 200 and steps(full)["emails"]["done"] and tick(full, "emails", False) == 200 and steps(full)["emails"]["n"] == 2
    # ticked in the report as it was before: that was about both steps
    change(lambda d: d.update(done={"leak/Shop": 5, "leak/New": 6, "password/mail": 7}))
    s = steps(full)
    assert (s["emails"]["done"], s["passwords"]["done"]) == (6, 7)
    assert tick(full, "emails", False) == 200
    s = steps(full)
    assert not s["emails"]["done"] and s["passwords"]["done"] == 7


def test_brokers_and_requests(full):  # noqa: F811
    for i in ("acxiom", "kaspr"):
        full.post("/api/incognito/broker", json={"id": i, "status": "found"})
    s = steps(full)
    assert list(s) == ["brokers"] and s["brokers"]["title"].startswith("Ask 2 data brokers") and sorted(s["brokers"]["rows"][0][1]) == ["Acxiom", "Kaspr"]
    full.post("/api/incognito/letter/sent", json={"id": "kaspr", "kind": "erase"})
    s = steps(full)
    assert s["brokers"]["n"] == 1 and "1 request is open. The next answer is due on " in s["requests"]["text"]
    change(lambda d: d["brokers"]["kaspr"]["letters"][0].update(time=time.time() - 40 * 86400))
    assert "1 has not been answered in time" in steps(full)["requests"]["text"] and "next answer" not in steps(full)["requests"]["text"]
    assert tick(full, "requests") == 400  # it goes away when they answered
    full.post("/api/incognito/broker", json={"id": "kaspr", "status": "removed"})
    assert "requests" not in steps(full)


def test_newsletters(full):  # noqa: F811
    try:
        post(full, items=[sub(**ONE), sub("k@keep.example", **ONE)])
        s = steps(full)["newsletters"]
        assert "2 newsletters were found" in s["text"] and "2 not looked at." in s["text"] and s["n"] == 2
        ids = {k: v["id"] for k, v in items(full).items()}
        post(full, "/tag", ids=[ids["k@keep.example"]], tag="keep")
        post(full, "/tag", ids=[ids["news@shop.example"]], tag="unwanted")
        assert "1 to unsubscribe from." in steps(full)["newsletters"]["text"]
        post(full, "/done", ids=[ids["news@shop.example"]], outcome="done")
        assert "newsletters" not in steps(full)  # all are dealt with
    finally:
        newsletters._file().unlink(missing_ok=True)


def test_old_accounts(full):  # noqa: F811
    say(full, [GIT, "account/https://gravatar.com/x"])
    assert steps(full) == {}  # an account is nothing to do by itself
    full.post("/api/incognito/state", json={"keys": [GIT, "account/https://gravatar.com/x"], "value": "old"})
    s = steps(full)["old"]
    assert s["title"] == "Have 2 old accounts deleted" and sorted(s["rows"][0][1]) == ["GitHub", "Gravatar"]
    full.post("/api/incognito/letter/sent", json={"name": "GitHub", "found": "https://github.com/kimo", "kind": "erase", "about": GIT})
    s = steps(full)
    assert s["old"]["rows"][0][1] == ["Gravatar"] and "requests" in s  # one is on its way


def test_old_pages(full):  # noqa: F811
    page = "page/https://news.ee/1"
    say(full, [page, GIT])
    assert steps(full) == {}
    full.post("/api/incognito/state", json={"keys": [page], "value": "old"})
    s = steps(full)["old"]
    assert s["title"] == "Have 1 old page deleted" and s["rows"] == [["Old pages", ["News"], ""]] and s["n"] == 1
    full.post("/api/incognito/state", json={"keys": [GIT], "value": "old"})
    s = steps(full)["old"]
    assert s["title"] == "Have 1 old account and 1 old page deleted" and [r[0] for r in s["rows"]] == ["Old accounts", "Old pages"]
    full.post("/api/incognito/letter/sent", json={"name": "News", "found": "https://news.ee/1", "kind": "erase", "about": page})
    assert steps(full)["old"]["title"] == "Have 1 old account deleted"


def test_everyone_has_their_own(full):  # noqa: F811
    say(full, ["leak/Shop"])
    who = full.post("/api/incognito/family", json=ANNA).json()
    who = who.get("id") or next(m["id"] for m in full.get("/api/incognito").json()["family"])
    assert steps(full, who) == {} and "emails" in steps(full)


def test_dealt_with_for_the_score():
    leak, plain = {"kind": "leak", "key": "leak/A", "data": ["Passwords"]}, {"kind": "leak", "key": "leak/B", "data": ["Names"]}
    assert not todo.dealt({"emails/leak/A": 1}, leak) and todo.dealt({"emails/leak/A": 1, "passwords/leak/A": 1}, leak) and todo.dealt({"leak/A": 1}, leak)
    assert todo.dealt({"emails/leak/B": 1}, plain) and not todo.dealt({}, plain) and not todo.dealt({}, {"kind": "page", "key": "x", "data": []})
