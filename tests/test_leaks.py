"""Passwords in the vault against the emails and websites in known leaks."""
import time

import pytest
from test_dossier import LEAK, RESULTS, full, say  # noqa: F401
from test_incognito import clean, fake, me  # noqa: F401
from test_private import c  # noqa: F401

from private import dossier, files, leaks, vault
from private import incognito as inc

T = {"emails": ["kim@x.ee", "k.im+a@gmail.com"], "usernames": ["Kimo", "dot.ted"]}
CANVA = {"name": "Canva", "domain": "canva.com", "date": "2019", "data": ["Email addresses", "Passwords"]}
HINTS = {"name": "Hinted", "domain": "hinted.com", "date": "2020", "data": ["Email addresses", "Password hints"]}


def find(where, breaches=(LEAK, CANVA, HINTS), marks=None, changed=0, count=0, email="kim@x.ee", **res):
    return leaks.leaked({"passwords": {"items": [{"where": where, "count": count, "changed": changed}]},
                         "breaches": {"items": [{"email": email, "breaches": list(breaches)}]}, **res}, marks or {}, T).get(where)


@pytest.mark.parametrize("where,sure,maybe", [
    ("shop.ee, kim@x.ee", ["Shop"], []), ("https://www.shop.ee/login?a=1", ["Shop"], []), ("Shop", ["Shop"], []), ("m.shop.ee; KIM@x.ee", ["Shop"], []),
    ("canva, shop.ee", ["Shop", "Canva"], []), ("Canva, kimo", ["Canva"], []),
    ("kim@x.ee", [], ["Shop", "Canva"]), ("old one, kim@x.ee (2)", [], ["Shop", "Canva"]), ("kim", [], ["Shop", "Canva"]),  # no website: every leak of that email
])
def test_leaked(where, sure, maybe):
    x = find(where)
    assert (x["leaks"], x["maybe"], x["sure"]) == (sure, maybe, bool(sure)) and "Hinted" not in str(x)


@pytest.mark.parametrize("where", ["netflix.com, kim@x.ee", "Netflix, kim@x.ee", "shop.ee, other@y.com", "mail", "kimo", "hinted.com", "", "dot.ted"])
def test_not_leaked(where):  # another website, another email, nothing to go by, or only the hint leaked
    assert find(where) is None


def test_more_ways():
    assert find("mail", count=1200)["say"] == "Seen 1,200 times in leaks"
    assert find("shop.ee")["say"] == "Password of kim@x.ee leaked at Shop (2021)"
    assert find("kim@x.ee")["say"] == "A password of kim@x.ee leaked at Shop (2021), Canva (2019), maybe this one"
    assert find("kim@gmail.com", email="k.im+a@gmail.com")["emails"] == ["k.im+a@gmail.com"]  # the same Gmail address
    # a username has no leaks of its own: it counts where it has an account
    sites = {"usernames": {"items": [{"username": "Kimo", "sites": [{"site": "Shop", "url": "https://www.shop.ee/u/kimo", "found": True}]}]}}
    assert find("@kimo", **sites)["maybe"] == ["Shop"] and find("@kimo", marks={"account/https://www.shop.ee/u/kimo": "not"}, **sites) is None
    assert find("shop.ee", marks={"leak/Shop": "not"}) is None
    # changed since: the older leaks no longer count, a later one does
    day = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d"))
    assert find("kim@x.ee", changed=day("2020-06-01"))["maybe"] == ["Shop"] and find("kim@x.ee", changed=day("2021-04-02")) is None
    assert find("shop.ee", changed=day("2021-03-01"))["leaks"] == ["Shop"]


def test_in_the_numbers_and_on_the_map(full):  # noqa: F811
    with files._lock:
        d = inc.load()
        d["results"] = {**RESULTS, "passwords": {"time": 5, "items": [{"where": "shop.ee, kim@x.ee", "count": 0}, {"where": "bank", "count": 0}, {"where": "mail", "count": 3}, {"where": "new@z.com", "count": 0}]}}
        inc._save(d)
    key, r = "password/shop.ee, kim@x.ee", full.get("/api/incognito").json()
    assert r["summary"]["passwords"] == 2 and set(r["leaked"]) == {"shop.ee, kim@x.ee", "mail"} and r["unchecked"] == ["new@z.com"]
    nodes, edges = {n["id"]: n for n in r["dossier"]["nodes"]}, {(e["a"], e["b"]): e["why"] for e in r["dossier"]["edges"]}
    assert key in nodes and "password/mail" not in nodes  # "mail" is tied to nothing
    assert ("email:kim@x.ee", key) in edges and edges[key, "leak/Shop"] == "this leak held the password" and edges[key, "account/https://www.shop.ee/u/kimo"]
    assert {i for i, n in nodes.items() if n.get("hot")} == {"email:kim@x.ee", "leak/Shop", "account/https://www.shop.ee/u/kimo"}
    assert say(full, [key]).status_code == 200
    r = full.get("/api/incognito").json()
    assert next(a for a in r["report"]["tasks"] if a["key"] == key)["why"] == "Password of kim@x.ee leaked at Shop (2021)."
    assert dossier.make(inc.load())
    say(full, [key], "not")
    r = full.get("/api/incognito").json()
    assert r["summary"]["passwords"] == 1 and key not in {n["id"] for n in r["dossier"]["nodes"]} and not any(n.get("hot") for n in r["dossier"]["nodes"])


def test_scan(c, clean, monkeypatch):  # noqa: F811
    me(c)
    vault.create("vault pass 1")
    rows = [{"where": "big.com, " + "x" * 300, "password": "something else 9"}, {"where": "kim@x.ee", "password": "one"}, {"where": "kim@x.ee", "password": "two", "changed": 9e12}]
    kept = c.post("/api/vault/save", json={"entries": rows}).json()["entries"]
    assert len(kept[0]["where"]) == 309 and "changed" not in kept[0] and kept[2]["changed"] <= time.time()
    assert c.post("/api/vault/save", json={"entries": [{"where": "a", "changed": -1}]}).status_code == 422
    real, calls = fake([]), []

    def call(path, body, seconds=180):
        calls.append(str(body))
        r = real(path, body, seconds)
        return {**r, "breaches": [{**r["breaches"][0], "data": ["Emails", "Passwords"]}]} if path == "/email-breaches" else r
    monkeypatch.setattr(inc, "call", call)
    inc._run.update(events=[], live={}, errors=[], parts=[])
    inc._all(["passwords", "breaches"])
    r = c.get("/api/incognito").json()
    assert [x["where"][:12] for x in r["results"]["passwords"]["items"]] == ["big.com, xxx", "kim@x.ee", "kim@x.ee (2)"]
    assert r["summary"]["passwords"] == 2 and r["history"][-1]["passwords"] == 2 and "kim@x.ee (2)" not in r["leaked"]  # that one was changed since
    g = inc.progress()
    assert g["live"]["passwords"] == 2 and [e["title"][:8] for e in g["events"] if e.get("what") == "Leaked password"] == ["big.com,", "kim@x.ee"]
    assert "big.com" not in str(calls) and "something" not in str(calls)  # nothing from the vault goes online
    # False was said about a guess; when the password itself turns up in the lists, you are told, and the mark stays yours
    say(c, ["password/kim@x.ee"], "not")
    c.post("/api/vault/save", json={"entries": [{"where": "kim@x.ee", "password": "Secret-Hunter-77"}]})
    inc._all(["passwords"])
    r = c.get("/api/incognito").json()
    assert r["marks"]["password/kim@x.ee"] == "not" and "password/kim@x.ee" in r["back"] and "back/password/kim@x.ee" in [t["key"] for t in r["report"]["tasks"]]
    say(c, ["password/kim@x.ee"], "me")
    assert "password/kim@x.ee" not in c.get("/api/incognito").json()["back"]
    assert c.get("/api/incognito").json()["leaked"]["kim@x.ee"]["count"] == 42
