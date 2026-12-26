"""What the logs of 26 December, 14:07, showed."""
import asyncio

import pytest
from test_logs_dec26 import search_with
from test_marks import c, clean, me  # noqa: F401

from app import check, ghuntfix, search
from app.netguard import FetchError
from private import incognito as inc

BANNER = "[+] Stored session loaded !\n[+] Authenticated !\n"


def test_ghunt_gets_the_missing_word():
    got = []

    class Person:
        async def _scrape(self, client, data):
            got.append([x["metadata"]["container"] for x in data["coverPhoto"]] if data.get("coverPhoto") else None)
    ghuntfix.mend(Person)
    for data in ({"coverPhoto": [{"imageUrl": "x"}, {"metadata": {"primary": True}}, {"metadata": {"container": "PROFILE"}}]}, {}, {"coverPhoto": None}):
        asyncio.run(Person()._scrape(None, data))
    assert got == [["unknown", "unknown", "PROFILE"], None, None]


@pytest.mark.parametrize("said, status, words", [
    (BANNER + "Traceback (most recent call last):\n  File x\nKeyError: 'container'", 502, "KeyError: 'container'"),
    ("[-] No stored session found.", 409, "run out"),
    ("ghunt.errors.GHuntInvalidSession: the session is not valid", 409, "run out"),
    ("Killed", 502, "did not finish")])
def test_ghunt_says_what_went_wrong(monkeypatch, tmp_path, said, status, words):
    monkeypatch.setattr(check, "_need", lambda tool: tmp_path / tool)
    monkeypatch.setattr(check, "_ghunt_signed_in", lambda: True)
    fine = []
    monkeypatch.setattr(check, "_run", lambda cmd, d, s, done=None: fine.append(done(said)) or (1, said))
    with pytest.raises(check.HTTPException) as e:
        check.ghunt(check.GEmail(email="kim@x.ee"))
    assert e.value.status_code == status and words in e.value.detail and fine == [False]
    said = BANNER + "[-] The target wasn't found."
    assert check.ghunt(check.GEmail(email="kim@x.ee")) == {"found": False} and fine[-1] is True  # nobody there is an answer, not a problem


def test_unticked_emails_are_not_searched_in_the_news(c, clean, monkeypatch):  # noqa: F811
    assert c.post("/api/me", json={"name": "Kim Tamm", "email": "kim@x.ee", "other_emails": ["old@x.ee"]}).status_code == 200
    asked = []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: asked.append((path, body.get("query"))) or {"results": []})
    monkeypatch.setattr(inc, "PAUSE", 0)

    def run(**settings):
        asked.clear()
        with inc.files._lock:
            d = inc.load()
            d["settings"].update(settings)
            inc._save(d)
        inc._all(["mentions"])
        return {q for _, q in asked if q and "@" in q}, {p for p, q in asked if q and "@" in q}
    assert run() == ({'"kim@x.ee"', '"old@x.ee"'}, {"/news", "/mentions"})
    assert run(skip={"emails": ["old@x.ee"]})[0] == {'"kim@x.ee"'}
    assert run(scope=["usernames"])[0] == set()


def test_google_links_lead_to_the_page(monkeypatch):
    to = {"https://www.google.com/goto?x=abc": "https://a.example/kim", "https://www.google.com/goto?x=self": "https://consent.google.com/x"}

    def fetch(url, **k):
        if url.endswith("closed"):
            e = FetchError("answered 403", 403)
            e.url = "https://closed.example/kim"
            raise e
        return b"", to[url]
    monkeypatch.setattr(check, "fetch", fetch)
    monkeypatch.setattr(check.time, "sleep", lambda s: None)
    real = check._real
    assert real("https://www.google.com/goto?x=abc") == "https://a.example/kim" and real("https://www.google.com/goto?x=closed") == "https://closed.example/kim"
    assert real("https://www.google.com/url?q=https://b.example/x&sa=U") == "https://b.example/x"
    for same in ("https://www.google.com/goto?x=self", "https://www.google.com/maps?q=https://b.example", "https://notgoogle.com/?q=https://b.example", "https://a.example/?url=https://b.example"):
        assert real(same) == same
    monkeypatch.setitem(search.CALLS, "serper", lambda *a: [("https://a.example/kim", "A", ""), ("https://www.google.com/goto?x=abc", "A", ""), (None, "", "")])
    assert [x["url"] for x in check.mentions(check.Query(query="kim", service="serper", key="k"))["results"]] == ["https://a.example/kim"]


def test_an_engine_that_works_stays_when_it_refuses_one_kind(c, clean, monkeypatch):  # noqa: F811
    no = "Serper does not allow this search on its free plan."
    asked, m = search_with(c, monkeypatch, {"serper": lambda n: no if n in (3, 4, 5) else ""}, {"serper": "k1", "tavily": "k2"})
    of = lambda e: [q for x, q in asked if x == e]  # noqa: E731
    assert m["moved"] == [] and of("tavily") == of("serper")[2:5] and len(of("serper")) > 5
    asked, m = search_with(c, monkeypatch, {"serper": lambda n: no}, {"serper": "k1", "tavily": "k2"})
    assert len(of("serper")) == 2 and m["moved"] == [no + " Tavily did the rest."]  # one that never works is left
