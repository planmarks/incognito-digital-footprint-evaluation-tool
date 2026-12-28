"""The Privacy Score, and what the vault's page needs to score each password."""
import time

from test_dossier import RESULTS, full, say  # noqa: F401
from test_incognito import ANNA, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import files
from private import incognito as inc


def of(c, who=""):  # noqa: F811
    s = c.get("/api/incognito" + (f"?person={who}" if who else "")).json()["score"]
    return s["value"], {x["key"]: x["lost"] for x in s["parts"]}, s


def test_nothing_checked(c, clean):  # noqa: F811
    me(c)
    value, lost, s = of(c)
    assert value is None and s["done"] == 0 and not any(lost.values()) and not any(x["done"] for x in s["parts"])


def test_score(full):  # noqa: F811
    value, lost, s = of(full)
    # one password in the lists; a leak with passwords and one without details; a page with a birthday; 3 accounts; an open calendar
    assert lost == {"passwords": 12, "stealers": 0, "breaches": 6.5, "mentions": 2.5, "brokers": 0, "accounts": 0.3, "google": 5}
    assert value == round(100 - sum(lost.values())) == 74 and (s["done"], s["checks"]) == (5, 7)
    assert {x["key"]: x["text"] for x in s["parts"]}["breaches"] == "2 leaks, 1 with passwords, cards or ID data"
    say(full, ["page/https://news.ee/1", "leak/Shop"])
    assert of(full)[1]["mentions"] == 5  # certain now, so it counts whole
    assert full.post("/api/incognito/done", json={"key": "emails"}).status_code == 200 and of(full)[1]["breaches"] == 6.5  # it held passwords too, so half is left
    assert full.post("/api/incognito/done", json={"key": "passwords"}).status_code == 200
    assert of(full)[1]["breaches"] == 2.8  # dealt with: a quarter of 5, and 1.5 for the other
    say(full, ["password/mail", "google/kim@x.ee", "leak/Old"], "not")
    say(full, ["page/https://news.ee/1"], "gone")
    value, lost, _ = of(full)
    assert (lost["passwords"], lost["google"], lost["mentions"], lost["breaches"]) == (0, 0, 0, 1.2) and value == 98
    full.post("/api/incognito/broker", json={"id": "acxiom", "status": "found"})
    full.post("/api/incognito/broker", json={"id": "pipl", "status": "asked"})
    assert of(full)[1]["brokers"] == 3


def test_limits(full):  # noqa: F811
    with files._lock:
        d = inc.load()
        many = [{"where": f"w{i}", "count": 1} for i in range(300)]
        leaks = [{"name": f"L{i}", "domain": "", "date": "", "data": ["Passwords"]} for i in range(300)]
        computers = [{"date": f"2020-01-{i:02}", "computer": f"PC{i}", "virus": "", "system": "", "sites": 1, "work": 0} for i in range(1, 9)]
        d["results"] = {**RESULTS, "passwords": {"time": 1, "items": many}, "breaches": {"time": 1, "items": [{"email": "kim@x.ee", "source": "X", "breaches": leaks}]}, "stealers": {"time": 1, "items": [{"email": "kim@x.ee", "computers": computers}]}}
        inc._save(d)
    value, lost, s = of(full)
    assert (lost["passwords"], lost["breaches"], lost["stealers"]) == (25, 20, 25) and 0 <= value < 30
    assert sum(x["max"] for x in s["parts"]) >= 100


def test_each_person(full):  # noqa: F811
    who = full.post("/api/incognito/family", json=ANNA).json()
    who = who.get("id") or next(m["id"] for m in full.get("/api/incognito").json()["family"])
    value, lost, _ = of(full, who)
    assert value is None and "passwords" not in lost and of(full)[0] == 74  # the vault is only yours
    with inc.person(who), files._lock:
        d = inc.load()
        d["results"] = {"breaches": {"time": 5, "items": [{"email": "anna@x.ee", "source": "X", "breaches": []}]}}
        inc._save(d)
    assert of(full, who)[0] == 100 and of(full)[0] == 74


def test_for_the_vault(full):  # noqa: F811
    r = full.get("/api/vault/leaked").json()
    assert r == {"time": 5, "leaked": {"mail": {"count": 42, "sure": True, "say": "Seen 42 times in leaks"}}} and r["time"] < time.time()
    say(full, ["password/mail"], "not")
    assert full.get("/api/vault/leaked").json()["leaked"] == {}
