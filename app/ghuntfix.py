"""Starts GHunt with one correction. Started by check.py with GHunt's own Python.

GHunt 2.3.4 stops with KeyError 'container' when Google sends a cover photo that does not say which kind of profile it is from. Its
author corrected that later, in a version that is not released yet. Until then the missing word is filled in here, as that version does.
Usage: ghuntfix.py email --json OUT.json -- EMAIL
"""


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


if __name__ == "__main__":
    try:
        from ghunt.parsers.people import Person
        mend(Person)
    except (ImportError, AttributeError):  # another version: it runs as it is
        pass
    from ghunt.ghunt import main
    main()
