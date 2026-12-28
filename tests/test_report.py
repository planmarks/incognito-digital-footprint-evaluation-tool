"""The report's summary, the .csv files and what a scan may look for."""
import csv
import io
import time

import pytest
from test_dossier import LEAK, full, say  # noqa: F401
from test_incognito import clean, me  # noqa: F401
from test_private import c  # noqa: F401

from private import export, files
from private import incognito as inc

GIT, SHOP = "account/https://github.com/kimo", "account/https://www.shop.ee/u/kimo"


def state(c):  # noqa: F811
    return c.get("/api/incognito").json()


def sums(c):  # noqa: F811
    return {x["key"]: dict(map(tuple, x["rows"])) for x in state(c)["overview"]}


def change(fn):
    with files._lock:
        d = inc.load()
        fn(d)
        inc._save(d)


def sheet(c, what, person=""):  # noqa: F811
    r = c.post("/api/incognito/export" + (f"?person={person}" if person else ""), json={"what": what})
    assert r.status_code == 200, r.text
    x = r.json()
    assert x["text"].startswith("\ufeff") and x["name"].endswith(".csv")
    rows = list(csv.reader(io.StringIO(x["text"][1:])))
    assert len(rows) == x["count"] + 1
    return [dict(zip(rows[0], r, strict=True)) for r in rows[1:]]


def test_the_same_thing_has_one_name(full):  # noqa: F811
    def more(d):
        d["results"]["breaches"]["items"][0]["breaches"][0]["data"] = ["Dates of birth", "Phone numbers", "Usernames"]
        d["results"]["mentions"]["items"][0]["results"][0]["shows"] = ["date of birth", "phone number"]
    change(more)
    say(full, ["leak/Shop", "page/https://news.ee/1"])
    shown = dict(state(full)["report"]["exposed"])
    assert sorted(shown["Date of birth"]) == sorted(shown["Phone number"]) == ["Shop leak", "news.ee"] and shown["Usernames"] == ["Shop leak"]
    assert not {"Dates of birth", "Phone numbers"} & set(shown)


def test_summary(full):  # noqa: F811
    s = sums(full)  # nothing is marked yet: only what you gave
    assert s["given"]["Email(s)"] == 2 and s["given"]["Username(s)"] == 1 and s["given"]["Date of birth"] == "Not given" and s["found"]["Public Google account(s)"] == 0 and s["leaks"]["Email(s)"] == []
    assert s["requests"] == {"Active removal requests": 0, "Successful removals": 0} and s["ties"] == {"Stand-alone accounts": 0, "Connected accounts": 0, "Connected to leaks": 0}
    say(full, ["leak/Shop", GIT, SHOP, "account/https://gravatar.com/x", "google/kim@x.ee", "password/mail", "page/https://news.ee/1"])
    full.post("/api/incognito/state", json={"keys": [GIT], "value": "active"})
    full.post("/api/incognito/broker", json={"id": "acxiom", "status": "asked"})
    full.post("/api/incognito/broker", json={"id": "pipl", "status": "removed"})
    full.post("/api/incognito/details", json={"born": "1997-04-04"})
    change(lambda d: d["results"]["usernames"]["items"][0]["sites"][1].update(info={"fullname": "Kimmo Muu", "phone": "+372 512 3456"}))
    s = sums(full)
    assert s["given"]["Date of birth"] == "04.04.1997"
    assert s["leaks"]["Email(s)"] == ["kim@x.ee", "two@y.com"] and s["leaks"]["Password(s)"] == 1 and s["leaks"]["Phone number(s)"] == []
    assert s["found"] == {"Email(s)": 0, "Username(s)": 0, "Phone number(s)": 1, "Name(s)": 2, "Infected computer(s)": 0, "Leaked email(s)": 2, "Leaked password(s)": 1, "Other page(s) found": 1, "Public Google account(s)": 1}
    # the shop leaked, its profile names GitHub and an email; Gravatar hangs from one email only
    assert s["ties"] == {"Stand-alone accounts": 1, "Connected accounts": 2, "Connected to leaks": 1}
    assert s["emails"] == {"kim@x.ee": ["Gravatar"]} and s["pulse"] == {"Active": 1, "Inactive": 0, "Not set yet": 2}
    assert s["requests"] == {"Active removal requests": 1, "Successful removals": 1} and s["brokers"]["Waiting for an answer"] == 1
    d = state(full)
    lost = {x["name"]: x["lost"] for x in d["score"]["parts"] if x["done"]}
    title = next(x["title"] for x in d["overview"] if x["key"] == "score")
    assert title == f"Privacy Score: {d['score']['value']}/100" and s["score"] == {k: f"-{v:g}" if v else 0 for k, v in lost.items()}


def test_false_ones_can_be_brought_back(full):  # noqa: F811
    say(full, [GIT, "page/https://news.ee/1"], "not")
    r = state(full)["report"]
    assert r["false"] == 2 and {x["key"]: x["title"] for x in r["hidden"]} == {GIT: "GitHub", "page/https://news.ee/1": "News"}
    say(full, [GIT], "")
    assert [x["key"] for x in state(full)["report"]["hidden"]] == ["page/https://news.ee/1"]


@pytest.mark.parametrize(("what", "there", "gone"), [("details", ("Provided data", "What others can find out", "Privacy Score"), ("What to do", "Use long")), ("todo", ("What to do", "Change the password of your mailboxes", "https://mail.google.com/", "From your vault: mail"), ("Provided data", "GitHub")),
                                                     ("advice", ("Passwords and signing in", "Use long"), ("Provided data", "What to do"))])
def test_each_part_as_pdf(full, what, there, gone):  # noqa: F811
    from pypdf import PdfReader
    me(full, usernames=["kimo"], other_emails=["two@y.com", "kim@gmail.com"], social={})
    change(lambda d: d["results"]["breaches"]["items"].append({"email": "kim@gmail.com", "source": "X", "breaches": [LEAK]}))
    say(full, ["leak/Shop", GIT, "password/mail", "page/https://news.ee/1"])
    advice = [{"name": "Passwords and signing in", "items": [{"q": "What is good?", "a": "Use long ones.", "do": ["Write 你好 it down"]}]}] if what == "advice" else []
    raw = full.post("/api/incognito/report", json={"what": what, "advice": advice})
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(raw.content)).pages)
    assert raw.status_code == 200 and all(x in text for x in there) and not any(x in text for x in gone)


def test_everything_is_a_zip_of_five_files(full):  # noqa: F811
    import csv
    import zipfile

    from pypdf import PdfReader
    say(full, ["leak/Shop", GIT, "password/mail", "page/https://news.ee/1"])
    full.post("/api/incognito/letter/sent", json={"name": "GitHub", "found": "https://github.com/kimo", "kind": "erase", "about": GIT})
    raw = full.post("/api/incognito/report", json={"what": "all", "advice": [{"name": "Passwords and signing in", "items": [{"q": "What is good?", "a": "Use long ones."}]}]})
    assert raw.status_code == 200 and raw.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(raw.content))
    assert z.testzip() is None and [(n.split(" - ")[0], n.rsplit(".", 1)[1]) for n in z.namelist()] == [("Details", "pdf"), ("Removal requests", "csv"), ("To Do", "pdf"), ("Recommendations", "pdf"), ("Links to findings", "csv")]
    assert all(state(full)["report"]["name"] in n and "/" not in n for n in z.namelist())
    f = {n.split(" - ")[0]: z.read(n) for n in z.namelist()}
    pdf = {k: "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(v)).pages) for k, v in f.items() if v[:4] == b"%PDF"}
    assert "Provided data" in pdf["Details"] and "What to do" in pdf["To Do"] and "Use long" in pdf["Recommendations"] and "Use long" not in pdf["Details"] + pdf["To Do"]
    rows = {k: list(csv.reader(io.StringIO(v.decode("utf-8-sig")))) for k, v in f.items() if k not in pdf}
    assert rows["Removal requests"][1][0] == "GitHub" and {r[2] for r in rows["Links to findings"][1:]} == {"https://github.com/kimo", "https://news.ee/1"}
    assert [r["Active or old"] for r in sheet(full, "findings") if r["Link"] == "https://news.ee/1"] == [""]
    full.post("/api/incognito/state", json={"keys": ["page/https://news.ee/1"], "value": "active"})
    assert [r["Active or old"] for r in sheet(full, "findings") if r["Link"] == "https://news.ee/1"] == ["Active"]


def test_files_for_a_spreadsheet(full):  # noqa: F811
    change(lambda d: d["results"]["usernames"]["items"][0]["sites"][0].update(site="=HYPERLINK(1)", url="https://evil.example/kimo", info={"bio": "@SUM(1)\nsecond, line"}))
    say(full, [GIT])
    say(full, ["leak/Old"], "not")
    say(full, ["page/https://news.ee/1"], "gone")
    full.post("/api/incognito/state", json={"keys": [GIT], "value": "old"})
    rows = {r["Link"] or r["Name"]: r for r in sheet(full, "findings")}
    assert rows["https://github.com/kimo"]["Your mark"] == "Correct" and rows["https://github.com/kimo"]["Active or old"] == "Old" and rows["https://github.com/kimo"]["Found with"] == "kimo"
    assert rows["Old"]["Your mark"] == "False" and rows["https://news.ee/1"]["Your mark"] == "Removed" and rows["mail"]["Kind"] == "leaked password" and rows["Shop"]["Your mark"] == "Not looked at"
    assert rows["https://evil.example/kimo"]["Name"] == "'=HYPERLINK(1)"  # not a formula: the name comes from a website
    assert export.cell("+372 5555 123") == "+372 5555 123" and export.cell(["-1+1", "b"]) == "'-1+1; b"
    # removed ones stay in the file after a scan that no longer finds them
    change(lambda d: d["results"]["mentions"].update(items=[]))
    assert "https://news.ee/1" in {r["Link"] for r in sheet(full, "findings")}
    full.post("/api/incognito/letter/sent", json={"name": "GitHub", "found": "https://github.com/kimo", "kind": "erase", "about": GIT})
    plat = {r["Link"]: r for r in sheet(full, "platforms")}
    assert plat["https://github.com/kimo"]["Type"] == "Code and tech" and plat["https://github.com/kimo"]["What it is"] == "account" and plat["https://github.com/kimo"]["Removal requested"] == "Yes"
    assert len(plat) == sum(len(x["finds"]) for k in state(full)["platforms"]["types"] for x in k["platforms"])
    ask = sheet(full, "requests")
    assert [(r["Status"], r["About"]) for r in ask] == [("Waiting for an answer", "https://github.com/kimo")] and ask[0]["First asked"]
    assert [r["Link"] for r in sheet(full, "links")] == ["https://github.com/kimo"]
    assert full.post("/api/incognito/export", json={"what": "vault"}).status_code == 422


def test_pages_copies_and_domains_can_be_switched_off(c, clean, monkeypatch):  # noqa: F811
    me(c)
    assert c.post("/api/incognito/details", json={"domains": ["kim.example"]}).status_code == 200
    change(lambda d: d["settings"].update(scope=["emails"], auto=True))  # as saved before they were in the list: they stay on
    assert inc.load()["settings"]["scope"] == ["emails", "domains", "plates", "pages", "copies"]
    asked = []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: asked.append(body.get("query") or "") or {"results": []})
    monkeypatch.setattr(inc, "PAUSE", 0)
    monkeypatch.setattr(inc, "GAP", 0)
    inc._all(["mentions"])
    assert any("kim.example" in q for q in asked)
    n = state(c)["plan"]
    assert c.post("/api/incognito/settings", json={"scope": ["pages", "emails"]}).status_code == 200
    s = inc.load()["settings"]
    assert s["scope"] == ["emails", "pages"] and s["auto"] is True  # what is not named stays
    asked.clear()
    inc._all(["mentions"])
    assert asked and not any("kim.example" in q for q in asked) and state(c)["plan"] == n - 1
    t = inc.targets()
    assert inc._off_parts(t, {"scope": ["emails", "pages"], "skip": {}}) == {"passwords", "usernames", "copies"}
    # one check that is switched off says so
    r = c.post("/api/incognito/run", json={"parts": ["copies"]})
    assert r.status_code == 400 and "switched off" in r.json()["detail"]


def test_a_check_that_is_switched_off_does_not_start_the_weekly_one(c, clean, monkeypatch):  # noqa: F811
    me(c)
    now, old, began = time.time(), time.time() - 30 * 86400, []
    monkeypatch.setattr(inc, "start_all", lambda people, parts, depth="": began.append(people))
    change(lambda d: (d["settings"].update(auto=True), d["results"].update({k: {"time": now, "items": []} for k in inc.PARTS} | {"mentions": {"time": old, "items": []}})))
    inc.weekly()
    assert began == [[""]]
    assert c.post("/api/incognito/settings", json={"scope": ["emails", "usernames"]}).status_code == 200
    inc.weekly()
    assert len(began) == 1  # the pages are old, but nobody wants them looked for
    c.post("/api/incognito/settings", json={"scope": []})
    change(lambda d: d.update(results={}))
    inc.weekly()
    assert len(began) == 1
