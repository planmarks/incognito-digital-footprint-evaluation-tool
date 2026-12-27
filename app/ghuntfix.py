"""Starts GHunt with a few corrections. Started by check.py with GHunt's own Python.

GHunt 2.3.4 reads a Google account in steps, and one step that fails throws away everything it found. What goes wrong:
- KeyError 'container', when a cover photo does not say which kind of profile it is from. Its author corrected that later, in a version
  that is not released yet. The missing word is filled in here, as that version does.
- AttributeError 'strftime', when Google does not say when the profile was last changed.
- JSONDecodeError, when Google Maps answers with something else than its numbers.
- NameError 'photos', when it saves the result of any account that it did find: it no longer reads the reviews one by one, but still saves them.
Maps, Play Games and the calendar are extras here: if one fails, the rest is kept, and missed.json next to the result says which one.
Usage: ghuntfix.py email --json OUT.json -- EMAIL
"""
import json

missed = []  # the extras that gave no answer


def fill(data):
    for photo in (data.get("coverPhoto") or []) if isinstance(data, dict) else []:
        if isinstance(photo, dict):
            if not isinstance(photo.get("metadata"), dict):
                photo["metadata"] = {}
            photo["metadata"].setdefault("container", "unknown")


def mend(person):
    was = person._scrape

    async def scrape(self, client, data):
        fill(data)
        return await was(self, client, data)
    person._scrape = scrape


class NoDate(str):
    """GHunt prints it as a date and saves it as an empty text."""

    def strftime(self, how):
        return "unknown"


def dated(source):
    was = source._scrape

    def scrape(self, data):
        was(self, data)
        if self.lastUpdated is None:
            self.lastUpdated = NoDate()
    source._scrape = scrape


def extra(module, name, instead, part="", no=lambda got: False):
    """If it fails, GHunt goes on with this instead. no(what it gave): an answer that is none."""
    was = getattr(module, name)

    async def get(*a, **k):
        try:
            got = await was(*a, **k)
            if not no(got):
                return got
        except Exception as e:
            print(f"[-] {name}: {type(e).__name__}: {e}")
        if part:
            missed.append(part)
        return instead
    setattr(module, name, get)


def quiet(module, name):
    """It only prints what is saved anyway."""
    was = getattr(module, name)

    def out(*a, **k):
        try:
            was(*a, **k)
        except Exception as e:
            print(f"[-] {name}: {type(e).__name__}: {e}")
    setattr(module, name, out)


def correct():
    def people():
        from ghunt.parsers import people
        mend(people.Person)
        dated(people.PersonSourceIds)

    def maps():
        from ghunt.helpers import gmaps
        extra(gmaps, "get_reviews", ("", {}), "maps", lambda got: got[0] == "failed")
        quiet(gmaps, "output")

    def games():
        from ghunt.helpers import playgames
        extra(playgames, "search_player", [], "games")
        extra(playgames, "get_player", (True, {"found": True}))  # there is a player, only no more about it
        quiet(playgames, "output")

    def calendar():
        from ghunt.helpers import calendar
        extra(calendar, "fetch_all", (False, None, None), "calendar")
        quiet(calendar, "out")

    def saving():
        from ghunt.modules import email
        for name in ("photos", "reviews"):
            if not hasattr(email, name):
                setattr(email, name, [])
    for one in (people, maps, games, calendar, saving):
        try:
            one()
        except (ImportError, AttributeError):  # another version: that part runs as it is
            pass


if __name__ == "__main__":
    correct()
    from ghunt.ghunt import main
    try:
        main()
    finally:
        if missed:
            with open("missed.json", "w", encoding="utf-8") as f:
                json.dump(missed, f)
