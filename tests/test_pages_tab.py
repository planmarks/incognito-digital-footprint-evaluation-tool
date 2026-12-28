"""Pages that mention you: what may stay and what has to go, and the Pages tab of the dossier with what was found on each page."""
import pytest
from test_private import c, empty  # noqa: F401

from app import pages as reader
from private import assistant, dossier, removals
from private import incognito as inc

NEWS, BLOG, TEATMIK, POD, OTHER = "https://www.postimees.ee/1/kim", "https://blog.example/kim", "https://www.teatmik.ee/et/person/1", "https://pods.example/7", "https://other.example/x"
ME = {"name": "Kim Tamm", "email": "kim@mail.example", "phone": "+372 5123 4567", "other_phones": ["+372 5000 0000"], "usernames": ["kimo_77"], "address": "Kase 5, Tartu"}


@pytest.fixture()
def go(c, empty):  # noqa: F811
    c.post("/api/me", json=ME)
    d = inc.load()
    d["settings"]["pages"].update(names=["Kimberly Tamm"], words=["Tartu"])
    d["details"] = {**(d.get("details") or {}), "born": "1990-02-01"}
    t = inc.targets()
    d["results"]["mentions"] = {"time": 1, "items": [{"query": '"Kim Tamm"', "results": [
        {"url": NEWS, "title": "Kim Tamm won", "text": "", "on": "yes", "quote": "Then Kim Tamm said", "also": ["Tartu", t["phones"][0]], "shows": ["date of birth", "phone number"], "date": "2024-05-06"},
        {"url": BLOG, "title": "A blog", "text": "", "on": "yes", "quote": "", "names": ["Kimberly Tamm"], "also": ["kim@mail.example", "gone@old.example"], "shows": ["email"]},
        {"url": TEATMIK, "title": "Company", "text": "", "on": "yes", "quote": "", "where": "code"},
        {"url": POD, "title": "Show 7", "text": "", "on": "yes", "where": "podcast", "quote": "With Kim Tamm"},
        {"url": OTHER, "title": "Kim Tamm", "text": "", "on": "yes"}]}]}
    d["marks"] = {NEWS: "me", BLOG: "me", OTHER: "not"}
    inc._save(d)
    return c


def tab(c):  # noqa: F811
    return {f["url"]: {**f, "type": k["name"], "site": x["name"]} for k in c.get("/api/incognito").json()["pages"]["types"] for x in k["platforms"] for f in x["finds"]}


def wish(c, url, value, status=200):  # noqa: F811
    r = c.post("/api/incognito/wish", json={"keys": [url if "/" in url and not url.startswith("http") else "page/" + url], "value": value})
    assert r.status_code == status, r.text


def test_what_is_on_each_page(go):
    got = tab(go)
    assert set(got) == {NEWS, BLOG, TEATMIK, POD}  # a false one is not among them
    assert got[NEWS]["holds"] == [["Name", "Kim Tamm"], ["Date of birth", "01/02/1990"], ["Phone number", inc.targets()["phones"][0]], ["Other words", "Tartu"]]
    assert got[BLOG]["holds"] == [["Name", "Kimberly Tamm"], ["Email", "kim@mail.example"]]  # an address that is no longer in the settings is not yours to filter by
    assert got[TEATMIK]["holds"] == [["Name", "Kim Tamm"]]  # it names you where nothing was kept of
    assert (got[NEWS]["type"], got[NEWS]["site"]) == ("News", "Postimees") and got[TEATMIK]["type"] == "Registers and data brokers" and got[POD]["type"] == "Podcasts"
    assert got[BLOG]["site"] == "blog.example" and got[NEWS]["title"] == "Kim Tamm won"


def test_the_reader_says_which_names_are_there():
    html = "<html><head><title>x</title></head><body>" + "<p>word </p>" * 100 + "<p>Kim Tamm and Kimberly Tamm met.</p></body></html>"
    names = ["Kim Tamm", "Kimberly Tamm", "Jaan Kask"]
    assert reader.look(html.encode(), "https://a.example/", names)["names"] == names[:2]
    assert reader.look(b"<html><body>" + b"word " * 200 + b"</body></html>", "https://a.example/kimberly-tamm", names)["names"] == ["Kimberly Tamm"]


def test_only_a_correct_page_can_be_acceptable_or_unwanted(go):
    wish(go, NEWS, "ok")
    wish(go, POD, "unwanted")  # not marked yet
    assert go.get("/api/incognito").json()["wish"] == {"page/" + NEWS: "ok"}
    wish(go, NEWS, "unwanted")
    assert inc.load()["wish"] == {"page/" + NEWS: "unwanted"}
    wish(go, NEWS, "")
    assert inc.load()["wish"] == {}
    wish(go, "account/https://a.example/kim", "ok", 400)
    wish(go, NEWS, "active", 422)


@pytest.mark.parametrize("say", ["", "not", "gone"])
def test_it_goes_with_the_mark(go, say):
    wish(go, NEWS, "unwanted")
    go.post("/api/incognito/mark", json={"keys": ["page/" + NEWS], "value": say})
    assert inc.load()["wish"] == {}


def test_it_stands_next_to_active_and_old_and_colours_the_map(go):
    go.post("/api/incognito/state", json={"keys": ["page/" + NEWS], "value": "active"})
    wish(go, NEWS, "unwanted")
    wish(go, BLOG, "ok")
    d = go.get("/api/incognito").json()
    assert d["state"] == {"page/" + NEWS: "active"} and d["wish"]["page/" + NEWS] == "unwanted"
    at = {n["id"]: n.get("state") for n in d["dossier"]["nodes"]}
    assert at["page/" + NEWS] == "old" and at["page/" + BLOG] == "active"  # orange and green


def test_your_assistant_gets_only_the_unwanted_ones(go):
    pages = lambda: {u for x in removals.targets(inc.load(), "kim@mail.example")[0].values() for u, *_ in x["rows"]}  # noqa: E731
    letters = lambda **k: {x["url"] for x in assistant._targets(inc.load(), **k).values() if "url" in x}  # noqa: E731
    assert not pages() and not letters()  # correct is not enough
    assert letters(had=True) == {NEWS, BLOG}  # a letter that was prepared before stays
    wish(go, NEWS, "unwanted")
    wish(go, BLOG, "ok")
    assert pages() == letters() == letters(had=True) == {NEWS}


def test_to_do(go):
    step = lambda: next((x for x in go.get("/api/incognito").json()["todo"] if x["key"] == "old"), None)  # noqa: E731
    assert step() is None
    wish(go, NEWS, "unwanted")
    assert step()["title"] == "Have 1 unwanted page deleted" and step()["rows"][0][:2] == ["Unwanted pages", ["Kim Tamm won"]] and step()["text"].startswith("You marked them Unwanted.")
    go.post("/api/incognito/state", json={"keys": ["page/" + NEWS, "page/" + BLOG], "value": "old"})
    assert step()["title"] == "Have 1 unwanted page and 1 old page deleted" and step()["n"] == 2
    wish(go, BLOG, "ok")  # it may stay, also when it is old
    assert step()["n"] == 1


def test_export(go):
    wish(go, NEWS, "unwanted")
    x = go.post("/api/incognito/export", json={"what": "pages"}).json()
    head, *rows = x["text"].lstrip("\ufeff").splitlines()
    assert x["name"].startswith("Pages - ") and x["count"] == 4 and head.startswith("Type,Website,Page,Your mark,Acceptable or unwanted")
    news = next(r for r in rows if NEWS in r)
    assert news.startswith("News,Postimees,Kim Tamm won,Correct,Unwanted,") and "Name; Date of birth; Phone number; Other words" in news and "01/02/1990" in news
    assert "Unwanted" in next(r for r in go.post("/api/incognito/export", json={"what": "findings"}).json()["text"].splitlines() if NEWS in r)


def test_two_spellings_are_one_page(go):
    d = inc.load()
    d["results"]["mentions"]["items"][0]["results"].append({"url": BLOG + "/?utm_source=x", "title": "A blog", "text": "", "on": "yes", "names": ["Kim Tamm"]})
    inc._save(d)
    wish(go, BLOG, "unwanted")
    x = [f for u, f in tab(go).items() if "blog" in u]
    assert len(x) == 1 and x[0]["key"] == "page/" + BLOG and [v for k, v in x[0]["holds"] if k == "Name"] == ["Kim Tamm", "Kimberly Tamm"]


def test_a_menu_name_for_each_kind():
    from pathlib import Path
    js = (Path(dossier.__file__).parent / "web" / "dossier.js").read_text(encoding="utf-8").split("const DOS_HOLDS = {")[1].split("};")[0]
    assert all(k in js for k in dossier.HOLDS)
