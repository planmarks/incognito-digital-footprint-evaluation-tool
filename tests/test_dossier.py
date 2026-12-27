"""Incognito's dossier: marking findings, more details, connections, the report and its PDF."""
import base64
import io
import time

import pytest
from test_incognito import ANNA, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import dossier, files
from private import incognito as inc

LEAK = {"name": "Shop", "domain": "shop.ee", "date": "2021-04-01", "data": ["Email addresses", "Passwords"]}
RESULTS = {
    "passwords": {"time": 5, "items": [{"where": "mail", "count": 42}, {"where": "bank", "count": 0}]},
    "breaches": {"time": 5, "items": [{"email": "kim@x.ee", "source": "X", "breaches": [LEAK, {"name": "Old", "domain": "", "date": "", "data": []}]},
                                      {"email": "two@y.com", "source": "X", "breaches": [LEAK]}]},
    "google": {"time": 5, "items": [{"email": "kim@x.ee", "found": True, "name": "Kim", "calendar": True, "maps_reviews": 3, "maps_photos": 1, "maps": "https://maps.google.com/k"}]},
    "accounts": {"time": 5, "items": [{"email": "kim@x.ee", "accounts": [{"site": "Gravatar", "found": True, "url": "https://gravatar.com/x"}]}]},
    "usernames": {"time": 5, "items": [{"username": "kimo", "by_hand": [], "checked": {}, "sites": [
        {"site": "Shop", "url": "https://www.shop.ee/u/kimo", "found": True, "info": {"bio": "write to two@y.com, see github.com/kimo"}},
        {"site": "GitHub", "url": "https://github.com/kimo", "found": True, "info": {}}, {"site": "Nope", "url": "https://nope.ee", "found": False}]}]},
    "mentions": {"time": 5, "who": ["Kim Õun"], "items": [{"query": '"Kim Õun"', "results": [
        {"url": "https://news.ee/1", "title": "News", "on": "yes", "quote": "Kim Õun", "shows": ["date of birth"], "also": ["kimo"], "date": "2020-02-03"},
        {"url": "https://news.ee/2", "title": "Other", "on": "no"}, {"url": "https://news.ee/3", "title": "Closed", "on": "unknown"}]}]},
}


@pytest.fixture()
def full(c, clean):  # noqa: F811
    me(c, usernames=["kimo"], other_emails=["two@y.com"], social={})
    with files._lock:
        d = inc.load()
        d["results"] = RESULTS
        inc._save(d)
    return c


def say(c, keys, value="me", **k):  # noqa: F811
    return c.post("/api/incognito/mark", json={"keys": keys, "value": value}, **k)


def test_marks(full):
    r = full.get("/api/incognito").json()
    assert r["summary"] == {"passwords": 1, "passwords_total": 2, "breaches": 2, "stealers": 0, "accounts": 3, "accounts_now": 3, "accounts_sure": 0, "accounts_active": 0, "accounts_old": 0, "google": 1, "pages": 2, "pages_new": 0, "pages_sure": 0, "pages_open": 2}
    assert r["report"]["unmarked"] == 8 and r["report"]["tasks"] == [] and r["report"]["findings"] == []
    assert say(full, ["leak/Old", "account/https://github.com/kimo", "google/kim@x.ee", "password/mail"], "not").status_code == 200
    r = full.get("/api/incognito").json()
    assert (r["summary"]["breaches"], r["summary"]["accounts"], r["summary"]["google"], r["summary"]["passwords"]) == (1, 2, 0, 0)
    assert r["report"]["false"] == 4 and "leak/Old" not in {n["id"] for n in r["dossier"]["nodes"]}
    assert say(full, ["leak/Old"], "").status_code == 200 and "leak/Old" not in inc.load()["marks"]
    # a page that could not be opened counts once you say so
    assert say(full, ["page/https://news.ee/3"]).status_code == 200
    assert "page/https://news.ee/3" in {n["id"] for n in full.get("/api/incognito").json()["dossier"]["nodes"]}
    for bad in (["leak/Never"], ["page/https://zzz.ee"], ["leak/Shop", "x"]):
        assert say(full, bad).status_code == 400
    assert say(full, []).status_code == 422


def test_account_tile_counts(full):  # dashboard shows only the correct ones; the New Scan tile shows what this scan found
    s = full.get("/api/incognito").json()["summary"]
    assert (s["accounts"], s["accounts_now"], s["accounts_sure"]) == (3, 3, 0)
    say(full, ["account/https://github.com/kimo"], "me")
    assert full.get("/api/incognito").json()["summary"]["accounts_sure"] == 1
    with files._lock:  # an account kept from an earlier scan is "old": still found, but not found in this scan
        d = inc.load()
        d["results"]["usernames"]["items"][0]["sites"].append({"site": "Keep", "url": "https://keep.ee/kimo", "found": True, "old": True, "by": ["Sherlock"]})
        inc._save(d)
    s = full.get("/api/incognito").json()["summary"]
    assert (s["accounts"], s["accounts_now"]) == (4, 3)


def test_account_pulse(full):  # of the accounts you marked correct, how many are active and how many old
    now = lambda: [full.get("/api/incognito").json()["summary"][k] for k in ("accounts_sure", "accounts_active", "accounts_old")]  # noqa: E731
    keys = ["account/" + u for u in sorted({s["url"] for x in inc.load()["results"]["usernames"]["items"] for s in x["sites"] if s["found"]} | {a["url"] for x in inc.load()["results"]["accounts"]["items"] for a in x["accounts"] if a["found"]})]
    live = lambda k, v: full.post("/api/incognito/state", json={"keys": [k], "value": v}).status_code  # noqa: E731
    live(keys[0], "active")
    assert now() == [0, 0, 0]  # not marked correct, so it does not count
    say(full, keys[:2], "me")
    assert now() == [2, 0, 0] and live(keys[0], "active") == live(keys[1], "old") == 200 and now() == [2, 1, 1]
    assert live(keys[1], "") == 200 and now() == [2, 1, 0]
    say(full, keys[:1], "gone")
    assert now() == [1, 0, 0]


def test_devices_on_the_map(full):  # the MAC addresses from More details, and the home network's devices, each once by its MAC
    with files._lock:
        d = inc.load()
        d["details"] = {**(d.get("details") or {}), "macs": ["0A:1B:2C:3D:4E:5F", "aa-bb-cc-dd-ee-ff"]}
        inc._save(d)
    g = full.get("/api/incognito").json()["dossier"]
    assert any(n["id"] == "home" and n["kind"] == "home" for n in g["nodes"])
    subs = {n["sub"] for n in g["nodes"] if n["kind"] == "device"}
    assert {"0a:1b:2c:3d:4e:5f", "aa:bb:cc:dd:ee:ff"} <= subs  # normalised and unique by MAC
    edges = {(e["a"], e["b"]) for e in g["edges"]} | {(e["b"], e["a"]) for e in g["edges"]}
    assert ("me", "home") in edges and all(("home", n["id"]) in edges for n in g["nodes"] if n["kind"] == "device")


def test_brokers_on_the_map(full):  # data brokers that have your data ("found") or that you have written to ("asked") show on the map, tied to you
    full.post("/api/incognito/broker", json={"id": "acxiom", "status": "found"})
    full.post("/api/incognito/broker", json={"id": "pipl", "status": "asked"})
    full.post("/api/incognito/broker", json={"id": "spokeo", "status": "none"})  # nothing found: left off the map
    g = full.get("/api/incognito").json()["dossier"]
    brokers = {n["id"] for n in g["nodes"] if n["kind"] == "broker"}
    assert "broker:acxiom" in brokers and "broker:pipl" in brokers and "broker:spokeo" not in brokers
    edges = {(e["a"], e["b"]) for e in g["edges"]} | {(e["b"], e["a"]) for e in g["edges"]}
    assert ("me", "broker:acxiom") in edges and ("me", "broker:pipl") in edges


def test_connections(full):
    g = full.get("/api/incognito").json()["dossier"]
    edges = {(e["a"], e["b"]): e["why"] for e in g["edges"]}
    assert ("email:kim@x.ee", "leak/Shop") in edges and ("email:two@y.com", "leak/Shop") in edges  # one leak, two emails
    assert edges["leak/Shop", "account/https://www.shop.ee/u/kimo"] == "same site, shop.ee"
    assert "says it" in edges["email:two@y.com", "account/https://www.shop.ee/u/kimo"]
    assert "links to it" in edges["account/https://www.shop.ee/u/kimo", "account/https://github.com/kimo"]
    assert ("user:kimo", "page/https://news.ee/1") in edges and ("name:Kim Õun", "page/https://news.ee/1") in edges
    ids = {n["id"] for n in g["nodes"]}
    assert all(a in ids and b in ids for a, b in edges) and "password" not in {n["kind"] for n in g["nodes"]}
    assert dossier._site("m.shop.co.uk") == "shop.co.uk" and dossier._site("a.b.example.ee") == "example.ee"


def test_report(full):
    everything = [f["key"] for f in dossier.findings(inc.load(), inc.targets())]
    say(full, everything)
    full.post("/api/incognito/broker", json={"id": "acxiom", "status": "found"})
    full.post("/api/incognito/broker", json={"id": "pipl", "status": "asked"})
    with files._lock:
        d = inc.load()
        d["brokers"]["pipl"]["letters"][0]["time"] = time.time() - 40 * 86400
        inc._save(d)
    r = full.get("/api/incognito").json()["report"]
    level = {a["key"]: a["level"] for a in r["tasks"]}
    assert level["password/mail"] == level["leak/Shop"] == level["google/kim@x.ee/calendar"] == level["page/https://news.ee/1"] == 1
    assert level["leak/Old"] == 3 and level["broker/acxiom"] == 1 and level["broker/pipl/late"] == 1
    assert [a["level"] for a in r["tasks"]] == sorted(a["level"] for a in r["tasks"])
    assert dict(map(tuple, ((k, tuple(v)) for k, v in r["exposed"])))["Date of birth"] == ("news.ee",)
    # ticked off: it goes last and stays ticked
    assert full.post("/api/incognito/done", json={"key": "leak/Shop"}).status_code == 200
    assert full.post("/api/incognito/done", json={"key": "nothing"}).status_code == 400
    last = full.get("/api/incognito").json()["report"]["tasks"][-1]
    assert last["key"] == "leak/Shop" and last["done"]
    # the PDF is A4 and says the same
    raw = full.post("/api/incognito/report", json={})
    assert raw.headers["content-type"] == "application/pdf"
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(raw.content))
    text = "\n".join(p.extract_text() for p in pdf.pages)
    assert [round(float(x)) for x in pdf.pages[0].mediabox[2:]] == [595, 842]
    for want in ("Kim Õun", "Do now", "Change the password of mail", "same site, shop.ee", "news.ee/1", "03/02/2020"):
        assert want in text
    # only what is correct
    say(full, everything, "not")
    say(full, ["account/https://gravatar.com/x"])
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(full.post("/api/incognito/report", json={}).content)).pages)
    assert "Gravatar" in text and "GitHub" not in text and "shop.ee" not in text


def test_a_long_report_and_an_empty_one(full):
    raw = full.post("/api/incognito/report", json={}).content
    assert raw.startswith(b"%PDF")
    with files._lock:
        d = inc.load()
        d["results"] = {"mentions": {"time": 5, "items": [{"query": '"Kim Õun"', "results": [
            {"url": f"https://n{i}.ee/" + "x" * 200, "title": "Long title 你好 " * 20, "on": "yes", "quote": "q " * 200} for i in range(300)]}]}}
        d["marks"] = {f"https://n{i}.ee/" + "x" * 200: "me" for i in range(300)}
        inc._save(d)
    g = full.get("/api/incognito").json()["dossier"]
    assert g["more"] == 0 and sum(1 for n in g["nodes"] if n["kind"] == "page") == 300  # the map draws every finding, nothing is capped
    assert full.post("/api/incognito/report", json={}).content.startswith(b"%PDF")


def test_details(full, monkeypatch):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (320, 320), "red").save(b, "JPEG")
    photo = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    good = {"born": "1990-05-07", "birthplace": "Rannaküla", "nationality": "Estonian", "national_id": "39005070000", "domains": ["https://www.Kimo.ee/x"],
            "macs": ["0a-1b-2c-3d-4e-5f"], "photo": photo}
    save = lambda **k: full.post("/api/incognito/details", json={**good, **k})  # noqa: E731
    for bad in ({"born": "2990-01-01"}, {"born": "x"}, {"national_id": "!"}, {"domains": ["not a domain"]}, {"macs": ["12:34"]}, {"photo": "data:image/jpeg;base64,AAAA"},
                {"photo": "https://x.ee/a.jpg"}):
        assert save(**bad).status_code == 400, bad
    assert save().json()["domains"] == ["kimo.ee"]
    d = full.get("/api/incognito").json()
    assert d["details"]["macs"] == ["0A:1B:2C:3D:4E:5F"] and d["details"]["photo"] == photo
    # what is searched for: the domain and the place of birth, never the rest
    q = " ".join(d["queries"] + d["browser"])
    assert '"kimo.ee" -site:kimo.ee' in q and "Rannaküla" in q
    assert not any(x in q for x in ("39005070000", "1990", "0A:1B", "Estonian"))
    # the pages found are looked through for them on this computer, and the values themselves are not kept with the page
    sent = []

    def call(path, body, seconds=180):
        sent.append((path, body))
        return {"on": "yes", "title": "T", "quote": "", "where": "text", "also": ["07.05.1990", "39005070000", "kimo"], "date": "", "gone": False, "why": ""}
    monkeypatch.setattr(inc, "call", call)
    t = inc.targets()
    got = inc._look(["https://p.ee/1"], ["Kim Õun"], t, inc.load()["settings"]["pages"], tell=False)["https://p.ee/1"]
    assert got["shows"] == ["date of birth", "national ID number"] and got["also"] == ["kimo"]
    assert sent[0][0] == "/page" and "39005070000" in sent[0][1]["also"] and "39005070000" not in sent[0][1]["terms"]
    assert full.post("/api/incognito/report", json={}).content.startswith(b"%PDF")  # with the photo


def test_each_person_has_their_own(full):
    a = full.post("/api/incognito/family", json=ANNA).json()["id"]
    say(full, ["leak/Shop"])
    d = full.get("/api/incognito", params={"person": a}).json()
    assert d["marks"] == {} and d["report"]["findings"] == [] and d["report"]["name"] == "Anna Maria Kask"
    assert say(full, ["leak/Shop"], params={"person": a}).status_code == 400
    full.post("/api/incognito/details", params={"person": a}, json={"nationality": "Finnish"})
    assert full.get("/api/incognito").json()["details"]["nationality"] == ""
    assert full.get("/api/incognito", params={"person": a}).json()["details"]["nationality"] == "Finnish"


def test_number_plates(full):
    save = lambda p: full.post("/api/incognito/details", json={"plates": p})  # noqa: E731
    for bad in ("ABC", "1", '12"34', "x" * 20):
        assert save([bad]).status_code == 400
    assert save(["123abc", "123 ABC", "AB-1234", ""]).json()["plates"] == ["123 ABC", "AB-1234"]
    t = inc.targets()
    assert {'"123 ABC"', '"123ABC"', '"AB-1234"', '"AB1234"'} <= set(inc.queries(t)) and "123-ABC" in inc._terms(t)
    with files._lock:
        d = inc.load()
        d["results"]["mentions"] = {"time": 5, "who": [], "items": [{"query": '"123ABC"', "results": [{"url": "https://cars.ee/1", "title": "For sale", "on": "yes", "also": ["123ABC"]}]}]}
        inc._save(d)
    g = full.get("/api/incognito").json()["dossier"]
    assert ("plate:123 ABC", "page/https://cars.ee/1") in {(e["a"], e["b"]) for e in g["edges"]}
    save([])


def test_removed(full):
    hub, page = "account/https://github.com/kimo", "page/https://news.ee/1"
    get = lambda: full.get("/api/incognito").json()  # noqa: E731
    for bad in ("leak/Shop", "password/mail"):
        assert say(full, [bad], "gone").status_code == 400
    say(full, [hub, page])
    full.post("/api/incognito/done", json={"key": hub, "done": True})
    before = get()
    assert say(full, [hub, page], "gone").status_code == 200
    r = get()
    assert (r["summary"]["accounts"], r["summary"]["pages"]) == (before["summary"]["accounts"] - 1, before["summary"]["pages"] - 1)
    assert not {hub, page} & ({n["id"] for n in r["dossier"]["nodes"]} | {a["key"] for a in r["report"]["tasks"]} | {f["key"] for f in r["report"]["findings"]})
    assert [(x["title"], x["url"]) for x in r["report"]["removed"]] == [("GitHub", "https://github.com/kimo"), ("News", "https://news.ee/1")]
    assert full.post("/api/incognito/report", json={}).content[:4] == b"%PDF"
    site = {"items": [{"username": "kimo", "sites": [{"site": "GitHub", "url": "https://github.com/kimo", "found": True, "by": ["Sherlock"]}]}]}  # a real tool confirmed it, not just the built-in check
    read = lambda **k: {"items": [{"query": "x", "results": [{"url": "https://news.ee/1", "title": "News", "on": "yes", **k}]}]}  # noqa: E731
    now = time.time()
    with files._lock:
        d = inc.load()
        inc._again(d, "usernames", site, now - 60)  # a check that began before you said so proves nothing
        inc._again(d, "mentions", read(read=now - 60), now + 5)  # read before
        inc._again(d, "mentions", read(read=now + 60, where="search"), now + 5)  # only the search result still has it
        inc._again(d, "usernames", {"items": [{"username": "kimo", "sites": [{"site": "GitHub", "url": "https://github.com/kimo", "found": None}]}]}, now + 5)
        assert not d["back"] and len(d["removed"]) == 2
        inc._again(d, "usernames", site, now + 5)
        inc._again(d, "mentions", read(read=now + 60), now + 5)
        inc._save(d)
    r = get()
    tasks = {a["key"]: a for a in r["report"]["tasks"]}
    assert set(r["back"]) == {"account/https://github.com/kimo", "https://news.ee/1"} and r["marks"]["https://news.ee/1"] == "gone" and len(r["report"]["removed"]) == 2  # a scan says so, and leaves the mark to you
    assert tasks["back/" + hub]["level"] == 1 and hub not in tasks
    say(full, [hub])
    assert hub not in get()["back"] and get()["marks"][hub] == "me"  # you looked, and said it is there
    say(full, [hub], "gone")
    with files._lock:  # the account really disappears: the record stays, and can be undone
        d = inc.load()
        d["results"]["usernames"] = {"time": now, "items": []}
        inc._save(d)
    assert {x["key"] for x in get()["report"]["removed"]} == {hub, page} and "account/https://github.com/kimo" not in get()["back"]
    assert say(full, [hub, page], "").status_code == 200 and get()["report"]["removed"] == []


def test_built_in_check_alone_does_not_resurrect_a_removed_account(full):
    key = "account/https://last.fm/user/kimo"
    with files._lock:
        d = inc.load()
        d["marks"][key] = "gone"
        d["removed"][key] = {"key": key, "title": "Last.fm", "url": "https://last.fm/user/kimo", "time": 1}
        site = {"items": [{"username": "kimo", "sites": [{"site": "Last.fm", "url": "https://last.fm/user/kimo", "found": True, "by": ["Built-in check"]}]}]}
        inc._again(d, "usernames", site, time.time())  # a quick scan's built-in hit is a false positive and must not override your "Removed"
        assert not d["back"] and d["marks"][key] == "gone"
        site["items"][0]["sites"][0]["by"] = ["Built-in check", "Sherlock"]  # but when a real tool finds it again, you are told
        inc._again(d, "usernames", site, time.time())
        assert d["back"].get(key) and d["marks"][key] == "gone"


def test_removed_page_is_read_again(full, monkeypatch):
    page, opened = "https://news.ee/1", []
    say(full, ["page/" + page], "gone")
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: opened.append(body["url"]) or {"on": "no", "gone": True, "title": "", "also": []})
    d = inc.load()
    t = inc.targets()
    who = inc.names(t, d["settings"]["pages"])
    rows = [{"url": page, "title": "News", "text": "", "on": "yes"}]
    inc._look([page], who, t, d["settings"]["pages"], tell=False)
    sig = inc._look([page], who, t, d["settings"]["pages"], tell=False)[page]["sig"]
    opened.clear()
    d["results"]["mentions"]["items"][0]["results"][0].update(read=time.time() - 100, sig=sig)
    inc._check(rows, [page], d, t, who, [])
    assert opened == [page]  # not taken from what was read before


def test_platforms(full):
    with files._lock:
        d = inc.load()
        d["results"]["usernames"]["items"][0]["sites"] += [
            {"site": "Steam", "url": "https://steamcommunity.com/id/kimo", "found": True, "info": {}}, {"site": "Steam (shop)", "url": "https://store.steampowered.com/kimo", "found": True},
            {"site": "Tiny board", "url": "https://kimo.tiny.example", "found": True, "tags": ["forum", "gaming"]}]
        inc._save(d)
    def types():
        r = full.get("/api/incognito").json()["platforms"]
        return r["count"], {k["name"]: [x["name"] for x in k["platforms"]] for k in r["types"]}
    n, was = types()
    assert n == 6 and was == {"Games": ["Steam", "Tiny board"], "Code and tech": ["GitHub"], "Email and cloud": ["Google"], "Forums and blogs": ["Gravatar"], "Other": ["Shop"]}
    steam = full.get("/api/incognito").json()["platforms"]["types"][0]["platforms"][0]["finds"]
    assert [f["with"] for f in steam] == [["kimo"], ["kimo"]] and steam[0]["key"] == "account/https://steamcommunity.com/id/kimo"  # two addresses, one platform
    say(full, ["account/https://github.com/kimo"], "not")
    say(full, ["google/kim@x.ee"], "gone")
    assert types()[0] == 4 and "Code and tech" not in types()[1]
    say(full, ["account/https://steamcommunity.com/id/kimo"])
    assert dossier.make(inc.load())[:4] == b"%PDF"
    assert dossier.on_platforms([]) == {"count": 0, "types": []}


def test_spelling():
    s = inc.spelling
    assert s("page/https://www.News.ee/a/?utm_source=x&fbclid=1#comments") == s("http://news.ee/a") == s("page/https://news.ee/a/")
    assert s("https://news.ee/%C3%B5un") == s("https://news.ee/õun")
    for a, b in (("https://news.ee/a?id=1", "https://news.ee/a?id=2"), ("https://v.ee/watch?v=aB", "https://v.ee/watch?v=ab"), ("https://m.news.ee/a", "https://news.ee/a"),
                 ("https://app.ee/#/user/kim", "https://app.ee/#/user/tom"), ("account/https://a.ee/kim", "page/https://a.ee/kim"), ("https://news.ee/a", "https://news.ee/b")):
        assert s(a) != s(b)
    assert s("account/https://A.ee/Kim/") == s("account/http://www.a.ee/kim")


def test_one_address_in_two_spellings_counts_once(full):
    site = lambda u: {"site": "Adobe", "url": u, "found": True}  # noqa: E731
    with files._lock:
        d = inc.load()
        d["results"]["accounts"]["items"] = [{"email": "kim@x.ee", "accounts": [site("https://adobe.com")]}, {"email": "two@y.com", "accounts": [site("https://www.adobe.com/")]}]
        d["results"]["mentions"]["items"].append({"query": '"kimo"', "results": [{"url": "https://www.news.ee/1/?utm_source=x", "title": "News", "on": "yes", "shows": ["address"]}]})
        inc._save(d)
    one, two, page, again = "account/https://adobe.com", "account/https://www.adobe.com/", "page/https://news.ee/1", "page/https://www.news.ee/1/?utm_source=x"

    def now():
        r = full.get("/api/incognito").json()
        nodes = {n["id"]: n for n in r["dossier"]["nodes"]}
        finds = [f for k in r["platforms"]["types"] for p in k["platforms"] if p["name"] == "Adobe" for f in p["finds"]]
        assert len({one, two} & set(nodes)) == len(finds) <= 1 and len({page, again} & set(nodes)) <= 1
        return nodes, finds, r
    nodes, finds, r = now()
    assert finds[0]["key"] == one and finds[0]["with"] == ["kim@x.ee", "two@y.com"] and nodes[page]["shows"] == ["date of birth", "address"]
    assert {(e["a"], e["b"]) for e in r["dossier"]["edges"]} >= {("email:kim@x.ee", one), ("email:two@y.com", one), ("user:kimo", page)}  # both details lead to it
    # New Scan still lists both, and each can be marked: the newest word counts for the address
    assert say(full, [two]).status_code == 200 and now()[1][0]["key"] == two and now()[1][0]["mark"] == "me"
    assert say(full, [one], "not").status_code == 200 and now()[1] == [] and two not in inc.load()["marks"]
    assert say(full, [two]).status_code == 200 and now()[1][0]["mark"] == "me" and one not in inc.load()["marks"]
    # both correct: it stays the one you marked first, with what you said about it
    assert full.post("/api/incognito/state", json={"keys": [two], "value": "old"}).status_code == 200
    assert say(full, [one]).status_code == 200
    nodes, finds, _ = now()
    assert finds[0]["key"] == two and nodes[two]["state"] == "old" and inc.load()["marks"][one] == inc.load()["marks"][two] == "me"
    assert say(full, [two], "").status_code == 200 and now()[1][0]["mark"] == "" and not {one, two} & set(inc.load()["marks"])
    assert say(full, [again], "gone").status_code == 200 and inc.load()["removed"]["https://www.news.ee/1/?utm_source=x"]["url"] == "https://www.news.ee/1/?utm_source=x"
    assert not {page, again} & set(now()[0])


def test_connections_follow_a_merged_account():
    f = lambda k, **m: {"key": k, "kind": k.split("/")[0], "url": k.split("/", 1)[1], "sub": "", "by": ["email:a@b.ee"], "mark": "", **m}  # noqa: E731
    a, b = "account/https://a.ee", "account/https://www.a.ee/"
    rows = dossier._once({a: f(a), b: f(b, mark="me", mail=True), "username/kim": f("username/kim", links=[[a, "A", "its mail names it"]])}, {b: "me"}, {})
    assert [x["key"] for x in rows] == [b, "username/kim"] and rows[0]["also"] == [a] and rows[0]["mail"] and rows[1]["links"] == [[b, "A", "its mail names it"]]


def test_a_profile_without_a_path(full):  # kim.example.com is an account, not only a sign of your email
    with files._lock:
        d = inc.load()
        d["results"]["usernames"]["items"][0]["sites"].append({"site": "Board", "url": "https://kimo.board.example", "found": True})
        d["results"]["accounts"]["items"][0]["accounts"].append({"site": "Board", "url": "https://board.example", "found": True})
        inc._save(d)
    [finds] = [p["finds"] for k in full.get("/api/incognito").json()["platforms"]["types"] for p in k["platforms"] if p["name"] == "Board"]
    assert {f["url"]: f["profile"] for f in finds} == {"https://kimo.board.example": True, "https://board.example": False}


def test_profile_addresses():
    from private.platforms import ROOT, OWN_HOST, SITES, profile
    for u, who in {"https://vk.ru/id12345": "id12345", "https://m.vk.com/Kim.Test": "kim.test", "https://ok.ru/profile/57123": "57123", "https://www.facebook.com/profile.php?id=1000": "1000",
                   "https://facebook.com/people/Kim-Test/10001/": "10001", "https://ee.linkedin.com/in/kim-test-12ab/": "kim-test-12ab", "https://instagram.com/kim/?hl=en": "kim", "https://twitter.com/kim/with_replies": "kim",
                   "https://tiktok.com/@kim": "kim", "https://youtube.com/@kim/videos": "kim", "https://reddit.com/user/kim/": "kim", "https://kim.tumblr.com": "kim", "https://t.me/kim": "kim"}.items():
        assert profile(u) and profile(u)[1] == who, u
    for u in ("https://vk.com/wall-1_2", "https://vk.ru/club123", "https://vk.com/photo1_2", "https://facebook.com/groups/123", "https://facebook.com/kim/posts/123", "https://linkedin.com/company/x", "https://linkedin.com/pulse/x",
              "https://instagram.com/p/abc", "https://x.com/kim/status/1", "https://x.com/search?q=kim", "https://youtube.com/watch?v=1", "https://youtu.be/abc", "https://reddit.com/r/eesti/comments/1/x", "https://github.com/kim/repo",
              "https://delfi.ee/kim", "https://news.example/user/kim", "https://kim.tumblr.com/post/1", "https://facebook.com/", "https://tiktok.com/@kim/video/1", "not an address", "https://[bad"):
        assert profile(u) is None, u
    assert ROOT | OWN_HOST <= {name for name, _ in SITES.values()}


def test_profiles_found_as_pages_are_on_platforms(full):
    page = lambda u, **k: {"url": u, "title": "Kim Õun | VK", "on": "yes", **k}  # noqa: E731
    with files._lock:
        d = inc.load()
        d["results"]["usernames"]["items"][0]["sites"].append({"site": "VK", "url": "https://vk.com/kimo", "found": True})
        d["results"]["mentions"]["items"].append({"query": '"Kim Õun" VK', "results": [page("https://vk.ru/id777"), page("https://vk.ru/kimo"), page("https://vk.com/wall-1_2"), page("https://vk.ru/id888", on="unknown")]})
        inc._save(d)

    def vk():
        r = full.get("/api/incognito").json()["platforms"]
        return {f["key"]: f for k in r["types"] for p in k["platforms"] if p["name"] == "VK" for f in p["finds"]}
    new, both = "page/https://vk.ru/id777", "account/https://vk.com/kimo"
    was = vk()
    assert set(was) == {new, both} and was[new]["page"] and was[new]["profile"] and not was[both]["page"]  # found both ways: once. A post, and a page nobody read: not
    assert set(was[both]["with"]) == {"kimo"}
    say(full, ["page/https://vk.ru/id888"])  # it could not be opened, but you say that it is yours
    assert set(vk()) == {new, both, "page/https://vk.ru/id888"}
    say(full, [new], "not")
    assert new not in vk()
    say(full, ["page/https://vk.ru/kimo"], "not")  # the same profile
    assert both not in vk()
    say(full, [both])
    assert vk()[both]["mark"] == "me"
    assert inc.spelling("https://vk.ru/id777") == inc.spelling("https://vk.com/id777") and inc.spelling("account/https://twitter.com/kim") == inc.spelling("account/https://x.com/Kim")
    assert dossier.make(inc.load())[:4] == b"%PDF"


def test_platform_list_is_sound():
    from private import platforms as p
    hosts = [h for text in p.KNOWN.values() for x in text.split(";") for h in x.split("=")[1].split()]
    assert len(hosts) == len(set(hosts)) and all(dossier._site(h) == h for h in hosts)  # none twice, and each can be matched
    assert {k for k, _ in p.TAGS} <= set(p.KNOWN)
    assert p.which("x.com", "Twitter") == ("X (Twitter)", "Social media") and p.which("a.example", "A", ["ru"]) == ("A", "Other")


def test_a_platform_says_which_username_and_email_led_to_it(full):
    at = {f["key"]: f for k in full.get("/api/incognito").json()["platforms"]["types"] for x in k["platforms"] for f in x["finds"]}
    assert (at["account/https://github.com/kimo"]["users"], at["account/https://github.com/kimo"]["emails"]) == (["kimo"], [])
    assert (at["account/https://gravatar.com/x"]["users"], at["account/https://gravatar.com/x"]["emails"]) == ([], ["kim@x.ee"])


def test_the_other_spellings_of_an_account_are_found_among_many_marks():
    marks = {f"account/https://site{i}.ee/kimo": "not" for i in range(300)} | {"account/https://www.shop.ee/profile/kimo": "me", "account/https://shop.ee/u/other": "me"}
    d = {"marks": marks, "state": {}, "removed": {}, "back": {}}
    assert inc.others(d, "account/https://shop.ee/u/kimo", ["kimo", "other"]) == []  # this spelling is not marked itself
    d["marks"]["account/https://shop.ee/u/kimo"] = "not"
    assert inc.others(d, "account/https://shop.ee/u/kimo", ["kimo", "other"]) == ["account/https://www.shop.ee/profile/kimo"]
