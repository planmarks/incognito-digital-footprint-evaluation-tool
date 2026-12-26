"""Letters to data brokers: the text, what is told to the company, the deadlines and the reminders."""
import time
from datetime import datetime

import pytest
from test_incognito import clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import files, letters
from private import incognito as inc

DAY = 86400


@pytest.fixture(autouse=True)
def no_helper(monkeypatch):
    monkeypatch.setattr(inc, "installed", lambda: None)  # asking for a program that is not running takes seconds on Windows


@pytest.fixture()
def kim(c, clean):  # noqa: F811
    me(c)
    return c


def write(c, **k):  # noqa: F811
    return c.post("/api/incognito/letter", json=k)


def sent(c, bid, kind="erase", to="", ago=0):  # noqa: F811
    r = c.post("/api/incognito/letter/sent", json={"id": bid, "kind": kind, "to": to})
    if ago:
        with files._lock:
            d = inc.load()
            d["brokers"][bid]["letters"][-1]["time"] = time.time() - ago * DAY
            inc._save(d)
    return r


def firm(c, bid):  # noqa: F811
    return next(b for b in c.get("/api/incognito").json()["brokers"] if b["id"] == bid)


def test_companies():
    ids = inc.KNOWN
    assert set(letters.MAIL) <= ids and all(letters.ADDRESS.fullmatch(m) for m in letters.MAIL.values())
    assert all(r == "" or r.startswith("https://") for *_, r in inc.BROKERS)


def test_letter_text(kim):
    r = write(kim, kind="erase", id="spokeo").json()
    assert r["to"] == "privacy@spokeo.com" and r["lang"] == "en" and "Article 17" in r["body"] and "two@y.com" in r["body"]
    assert "+372 5123 4567" not in r["body"]  # a phone number only when you choose it
    assert "Phone: +372 5123 4567" in write(kim, kind="erase", id="spokeo", show=["Kim Õun", "+372 5123 4567", "someone else"]).json()["body"]
    assert "someone else" not in write(kim, kind="erase", id="spokeo", show=["someone else"]).json()["body"]
    r = write(kim, kind="access", id="inforegister", found="  https://www.inforegister.ee/kim \n\n my phone").json()
    assert r["lang"] == "et" and r["to"] == "andmekaitse@ir.ee" and "artikli 15" in r["body"] and "järgmisi andmeid:\nhttps://www.inforegister.ee/kim\nmy phone\n" in r["body"]
    assert "Article 15" in write(kim, kind="access", id="inforegister", lang="en").json()["body"]
    assert write(kim, kind="erase").json()["to"] == ""  # to any website
    for bad in ({"kind": "remind"}, {"kind": "erase", "id": "nobody"}):
        assert write(kim, **bad).status_code == 400
    assert write(kim, kind="erase", show=[]).json()["body"].count("@") == 0


def test_ask_and_delete_in_one_letter(kim):
    r = write(kim, kind="both", id="lusha").json()
    assert "Article 15" in r["body"] and "Article 17" in r["body"] and "where you got it" in r["body"] and r["subject"] == "Request to see and delete my personal data"
    et = write(kim, kind="both", id="lusha", lang="et").json()
    assert "artikli 15" in et["body"] and "artikli 17" in et["body"] and et["subject"].startswith("Taotlus isikuandmetega")
    sent(kim, "lusha", "both", ago=40)
    b = firm(kim, "lusha")
    assert b["late"] and b["next"] == "remind"
    assert "see and delete the personal data you hold about me (Articles 15 and 17" in write(kim, kind="remind", id="lusha").json()["body"]
    assert "artiklid 15 ja 17" in write(kim, kind="remind", id="lusha", lang="et").json()["body"]
    body = write(kim, kind="complain", id="lusha").json()["body"]
    assert "artikleid 15 ja 17." in body and "tutvumiseks ja nende kustutamiseks" in body and "kustutaks need" in body


def test_how_to_begin(kim):
    now = lambda: {b["id"]: b for b in kim.get("/api/incognito").json()["brokers"]}  # noqa: E731
    b = now()
    assert {b[k]["way"] for k in ("zoominfo", "lusha", "hunter", "acxiom", "liveramp", "pipl")} == {"write"} and b["lusha"]["first"] == "both"
    assert {b[k]["way"] for k in ("spokeo", "teatmik", "1182")} == {"look"} and b["spokeo"]["first"] == "erase"
    assert b["pimeyes"]["way"] == "photo" and b["creditinfo"]["way"] == b["experian"]["way"] == "ask" and b["creditinfo"]["first"] == "access"
    kim.post("/api/incognito/broker", json={"id": "creditinfo", "status": "found"})
    kim.post("/api/incognito/settings", json={"pages": {"region": "uk-en"}})
    b = now()
    assert b["creditinfo"]["first"] == "object" and b["experian"]["way"] == "write" and len([x for x in b.values() if x["way"] == "write"]) > 50


def test_register_copies_are_asked_to_show_less(kim):
    b = firm(kim, "teatmik")
    assert b["register"] and b["first"] == "object" and not firm(kim, "spokeo")["register"] and firm(kim, "inforegister")["removal"].endswith("/profiili_piiramine/")
    r = write(kim, kind="object", id="teatmik", harm="  Võõrad on  \n\n ukse taga käinud ").json()
    assert r["lang"] == "et" and r["subject"] == "Vastuväide minu isikuandmete avaldamisele" and r["body"].count("Võõrad on\nukse taga käinud") == 1
    assert all(x in r["body"] for x in ("artikli 21 lõike 1", "lõigete 2 ja 3", "artikli 18 lõike 1 punkt d", "artikli 17 lõike 1 punkt c", "isikukood", "Kim Õun"))
    en = write(kim, kind="object", id="teatmik", lang="en").json()["body"]
    assert "Article 21(1)" in en and "Article 21(2) and (3)" in en and "In my situation" not in en and "None" not in en
    for bad in ({"id": "spokeo"}, {"id": "1182"}, {}):
        assert write(kim, kind="object", **bad).status_code == 400
        assert kim.post("/api/incognito/letter/sent", json={"kind": "object", "name": "example.com", **bad}).status_code == 400
    kim.post("/api/incognito/letter/sent", json={"kind": "object", "id": "teatmik", "harm": "Võõrad ukse taga"})
    with files._lock:
        d = inc.load()
        d["brokers"]["teatmik"]["letters"][0]["time"] -= 40 * DAY
        inc._save(d)
    b = firm(kim, "teatmik")
    assert b["late"] and b["next"] == "remind" and b["harm"] == "Võõrad ukse taga"
    assert "vastuväite oma isikuandmete töötlemisele (IKÜM artikkel 21). IKÜM artikli 12" in write(kim, kind="remind", id="teatmik").json()["body"]
    assert "sent you an objection to the way you use my personal data (Article 21 of the GDPR). Article 12(3)" in write(kim, kind="remind", id="teatmik", lang="en").json()["body"]
    body = write(kim, kind="complain", id="teatmik").json()["body"]
    assert "artiklit 21." in body and "vastuväide isikuandmete töötlemisele" in body and "lõpetaks vaidlustatud" in body and "kahjustab:\nVõõrad ukse taga" in body and "artiklit 17" not in body


def test_public_by_law(kim):
    put = lambda i, s: kim.post("/api/incognito/broker", json={"id": i, "status": s}).status_code  # noqa: E731
    assert put("spokeo", "public") == 400 and put("inforegister", "asked") == 200
    assert firm(kim, "inforegister")["letters"][0]["kind"] == "object"  # you used their form
    score = lambda: next(x for x in kim.get("/api/incognito").json()["score"]["parts"] if x["key"] == "brokers")["lost"]  # noqa: E731
    before = score()
    assert put("inforegister", "public") == 200 and score() < before
    b = firm(kim, "inforegister")
    assert b["status"] == "public" and not b["due"] and not b["next"]
    d = kim.get("/api/incognito").json()
    assert d["statuses"]["public"] == "Public by law" and not [t for t in d["report"]["tasks"] if "inforegister" in t["key"]]


def test_creditinfo_is_one_company(kim):
    old = {"status": "asked", "note": "wrote", "time": 100.0, "letters": [{"kind": "access", "time": 100.0, "to": "andmekaitse@creditinfo.ee"}]}
    for credit, want in ((None, "asked"), ({"status": "removed", "note": "gone", "time": 50.0, "letters": [{"kind": "erase", "time": 50.0, "to": ""}]}, "asked"), ({"status": "", "note": "", "time": 0}, "asked")):
        with files._lock:
            d = inc.load()
            d["brokers"] = {"ekrediidiinfo": old, **({"creditinfo": credit} if credit else {})}
            d["drafts"] = {"a": {"bid": "ekrediidiinfo", "target": "company:ekrediidiinfo"}}
            inc._save(d)
        b = firm(kim, "creditinfo")
        assert b["status"] == want and "wrote" in b["note"] and [x["time"] for x in b["letters"]] == ([50.0, 100.0] if credit and credit.get("letters") else [100.0])
        assert "ekrediidiinfo" not in inc.load()["brokers"] and not inc.load()["drafts"] and not [x for x in kim.get("/api/incognito").json()["brokers"] if x["id"] == "ekrediidiinfo"]
    assert b["to"] == "andmekaitse@creditinfo.ee"


def test_removal_request_remembers_the_finding(kim):  # a "Request removal" from a page or account keeps the finding key, so the dashboard can close it later
    r = kim.post("/api/incognito/letter/sent", json={"kind": "erase", "name": "example.com", "found": "https://example.com/kim", "about": "page/https://example.com/kim"})
    assert r.status_code == 200
    bid = r.json()["id"]
    ask = next(a for a in kim.get("/api/incognito").json()["asks"] if a["id"] == bid)
    assert ask["about"] == "page/https://example.com/kim" and ask["status"] == "asked" and ask["found"] == "https://example.com/kim"


def test_months():
    at = lambda *a: datetime(*a, 12).timestamp()  # noqa: E731
    assert letters.months(at(2027, 1, 31), 1) == at(2027, 2, 28) and letters.months(at(2026, 12, 5), 1) == at(2027, 1, 5) and letters.months(at(2026, 11, 30), 3) == at(2027, 2, 28)


def test_deadlines(kim):
    assert sent(kim, "spokeo", "remind").status_code == 400 and sent(kim, "spokeo", to="nope").status_code == 400 and sent(kim, "nobody").status_code == 400
    assert sent(kim, "spokeo", to="privacy@spokeo.com").status_code == 200
    b = firm(kim, "spokeo")
    assert b["status"] == "asked" and not b["late"] and b["next"] == "remind" and 27 * DAY < b["due"] - time.time() < 32 * DAY
    kim.post("/api/incognito/broker", json={"id": "spokeo", "status": "asked", "note": "wrote again"})
    assert firm(kim, "spokeo")["due"] == b["due"] and len(firm(kim, "spokeo")["letters"]) == 1  # a note does not restart the clock
    kim.post("/api/incognito/letter/undo", json={"id": "spokeo"})
    assert firm(kim, "spokeo")["status"] == ""  # as it was before
    sent(kim, "spokeo", ago=40)
    assert firm(kim, "spokeo")["late"]
    kim.post("/api/incognito/letter/more", json={"id": "spokeo"})
    assert not firm(kim, "spokeo")["late"]
    kim.post("/api/incognito/letter/more", json={"id": "spokeo", "yes": False})
    day = time.strftime("%d/%m/%Y", time.localtime(time.time() - 40 * DAY))
    assert f"On {day} I sent" in write(kim, kind="remind", id="spokeo").json()["body"]
    sent(kim, "spokeo", "remind")
    b = firm(kim, "spokeo")
    assert not b["late"] and b["next"] == "complain" and 13 * DAY < b["due"] - time.time() < 15 * DAY
    with files._lock:
        d = inc.load()
        d["brokers"]["spokeo"]["letters"][-1]["time"] -= 20 * DAY / 2 + 5 * DAY
        inc._save(d)
    assert firm(kim, "spokeo")["late"]
    assert "broker/spokeo/complain" in [a["key"] for a in kim.get("/api/incognito").json()["report"]["tasks"]]
    r = write(kim, kind="complain", id="spokeo", lang="en").json()
    assert r["lang"] == "et" and r["form"].startswith("https://www.aki.ee/") and "Spokeo" in r["body"] and "meeldetuletus" in r["body"] and "taotlus isikuandmete kustutamiseks" in r["body"]
    sent(kim, "spokeo", "complain")
    assert not firm(kim, "spokeo")["due"]  # nothing more to count
    kim.post("/api/incognito/broker", json={"id": "spokeo", "status": "removed"})
    assert not any(a["key"].startswith("broker/spokeo") for a in kim.get("/api/incognito").json()["report"]["tasks"])


def test_marked_before_letters_existed(kim):
    with files._lock:
        d = inc.load()
        d["brokers"]["pipl"] = {"status": "asked", "note": "", "time": time.time() - 50 * DAY}
        inc._save(d)
    assert firm(kim, "pipl")["late"] and sent(kim, "pipl", "remind").status_code == 200
    assert [x["kind"] for x in firm(kim, "pipl")["letters"]] == ["erase", "remind"] and firm(kim, "pipl")["next"] == "complain"


def test_own_address(kim):
    sent(kim, "mylife", to="help@mylife.example", ago=33)
    assert firm(kim, "mylife")["to"] == "help@mylife.example"


def test_ask_what_leaked(kim):
    shop = {"name": "Shop", "domain": "shop.com", "date": "2021-04-01", "data": ["Emails", "Passwords"]}
    with files._lock:
        d = inc.load()
        d["results"]["breaches"] = {"time": 5, "items": [{"email": "two@y.com", "source": "X", "breaches": [shop, {"name": "Pood", "domain": "pood.ee", "date": "", "data": []}, {"name": "Big list", "domain": "", "date": "2019-01-01", "data": []}]}]}
        inc._save(d)
    r = write(kim, kind="access", leak="Shop").json()
    assert r["company"] == "Shop" and r["form"] == "https://shop.com" and r["to"] == "" and "Shop" in r["subject"] and r["lang"] == "en"
    for part in ("Article 15", "(shop.com), dated 01/04/2021.", "Emails, Passwords", "Exactly which of my data", "Email: two@y.com"):
        assert part in r["body"]
    assert r["body"].count("@") == 1  # the emails that were not in the leak stay out
    r = write(kim, kind="access", leak="Pood").json()
    assert r["lang"] == "et" and "andmelekkes" in r["body"] and "kuupäev" not in r["body"] and "artikli 15" in r["body"]
    for bad in ({"kind": "access", "leak": "Big list"}, {"kind": "access", "leak": "Never"}, {"kind": "erase", "leak": "Shop"}, {"kind": "access", "leak": "Shop", "id": "spokeo"}):
        assert write(kim, **bad).status_code == 400
