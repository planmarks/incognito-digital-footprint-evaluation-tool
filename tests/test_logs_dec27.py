"""What the logs of 27 December, 03:16, showed: GHunt stopped at 9 of 12 emails and lost what it had found."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_marks import c, clean, me  # noqa: F401

from app import check, ghuntfix
from private import incognito as inc


def test_a_date_that_google_does_not_send():
    class Source:
        lastUpdated = None

        def _scrape(self, data):
            self.lastUpdated = data.get("t")
    ghuntfix.dated(Source)
    a, b = Source(), Source()
    a._scrape({})
    b._scrape({"t": 5})
    assert a.lastUpdated.strftime("%Y") == "unknown" and json.dumps(a.lastUpdated) == '""' and b.lastUpdated == 5


def test_an_extra_that_fails_does_not_stop_the_rest(monkeypatch):
    monkeypatch.setattr(ghuntfix, "missed", [])

    async def reviews(how):
        if how == "html":
            return json.loads("<html>")
        return ("failed", {}) if how == "sorry" else ("", {"Reviews": 1})
    m = SimpleNamespace(get_reviews=reviews, output=lambda x: x.nothing)
    ghuntfix.extra(m, "get_reviews", ("", {}), "maps", lambda got: got[0] == "failed")
    ghuntfix.quiet(m, "output")
    m.output(None)
    assert asyncio.run(m.get_reviews("good")) == ("", {"Reviews": 1}) and ghuntfix.missed == []
    assert [asyncio.run(m.get_reviews(x)) for x in ("html", "sorry")] == [("", {})] * 2 and ghuntfix.missed == ["maps"] * 2


@pytest.mark.parametrize("stats, missed, want", [
    ({"Reviews": 4, "Ratings": 2, "Photos": 3}, None, (6, 3, False, False)),
    ({}, None, (0, 0, False, False)),
    ({}, ["maps"], (None, None, False, False)),
    ({}, ["games", "maps", "calendar"], (None, None, None, None))])
def test_what_google_did_not_say_is_not_a_no(monkeypatch, tmp_path, stats, missed, want):
    monkeypatch.setattr(check, "_need", lambda tool: tmp_path / tool)
    monkeypatch.setattr(check, "_ghunt_signed_in", lambda: True)

    def run(cmd, d, seconds, done=None):
        (Path(d) / "out.json").write_text(json.dumps({"PROFILE_CONTAINER": {"profile": {"personId": "42", "sourceIds": {"PROFILE": {"lastUpdated": ""}}},
                                                                            "play_games": None, "calendar": None, "maps": {"photos": [], "reviews": [], "stats": stats}}}))
        if missed:
            (Path(d) / "missed.json").write_text(json.dumps(missed))
        return 0, ""
    monkeypatch.setattr(check, "_run", run)
    r = check.ghunt(check.GEmail(email="kim@x.ee"))
    assert r["found"] and r["last_edit"] == "" and (r["maps_reviews"], r["maps_photos"], r["calendar"], r["games"]) == want


def test_what_was_known_stays_when_google_does_not_say(c, clean, monkeypatch):  # noqa: F811
    assert c.post("/api/me", json={"name": "Kim Tamm", "email": "kim@x.ee"}).status_code == 200
    now = {"found": True, "name": "Kim", "maps_reviews": 6, "maps_photos": 3, "calendar": True, "games": False}
    monkeypatch.setattr(inc, "installed", lambda: {"ghunt": True, "ghunt_signed_in": True})
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: dict(now))
    item = lambda: inc._all(["google"]) or inc.load()["results"]["google"]["items"][0]  # noqa: E731
    assert item()["maps_reviews"] == 6
    now.update(maps_reviews=None, maps_photos=None, calendar=None, games=True)
    x = item()
    assert (x["maps_reviews"], x["maps_photos"], x["calendar"], x["games"]) == (6, 3, True, True)
    now.update(maps_reviews=0, maps_photos=0, calendar=False)  # a clear answer counts
    x = item()
    assert (x["maps_reviews"], x["maps_photos"], x["calendar"]) == (0, 0, False)
