"""Removal requests that your assistant writes in your own mailbox, over MCP (assistant.py has the tools): to websites with pages about you, platforms
with an old account of yours, data brokers, and the Internet Archive.

You decide what is about you and has to go: only pages you marked Correct and Unwanted count, and accounts you marked Correct and Old. The assistant finds the privacy address on
the website itself; one that does not belong to the website is only for a draft, which you check. It says what it did with each letter: a mail that was
sent starts the month to answer, a draft waits until you say that you sent it. Kept in Incognito's file:
    given   {target: the letter as it was handed out}, until the assistant says what became of it
    drafts  the list of prepared letters, here with box (it is a draft in that mailbox) or failed (why no mail could be written)
    leave   addresses of pages whose draft you put away: they are not taken again
A letter to a company that is in a list already is kept with that company, see firms.py.
"""
import hashlib
import secrets
import time

from . import business as biz
from . import company, files, firms, letters
from . import incognito as inc
from .mailbox import same_email
from .newsletters import NOBODY

LONG = 2500  # letters.sent keeps 3000 characters of what a letter is about
KEEP = 7 * 86400  # how long a letter that was handed out can still be reported
ALSO = {"e-krediidiinfo.ee": "creditinfo", "krediidiinfo.ee": "creditinfo", "ir.ee": "inforegister"}  # other names of companies in the list
STATE = ("rik.ee", "riigiteataja.ee", "ametlikudteadaanded.ee")  # the state's own registers: a letter changes nothing there


def lines(text):
    """The addresses in what a letter is about."""
    return [x.strip() for x in str(text or "").splitlines() if x.strip().startswith(("https://", "http://"))]


def ours(x):
    """Is this prepared letter one of these, and not one that you send from Incognito?"""
    return bool(x.get("box") or x.get("failed"))


def _asked(d):
    return {inc.spelling(u) for b in d["asks"].values() if not b.get("leak") and not b.get("engine") and not b.get("copy") for u in lines(b["found"])}


def open_(d, x):
    """Is this draft still needed? Not when you wrote about all of it in another way."""
    asked = _asked(d)
    return all(b.get("copy") != x["copy"] for b in d["asks"].values()) if x["copy"] else any(inc.spelling(u) not in asked for u in lines(x["found"]))


def taken(d):
    """What a letter was written about, or what you do not want one about."""
    return _asked(d) | {inc.spelling(u) for x in d["drafts"].values() if ours(x) and not x["copy"] for u in lines(x["found"])} | {inc.spelling(u) for u in d["leave"] if not u.startswith("copy:")}


def _found(d):
    """What you want gone: {address: (key, title, what it shows)}. Pages you marked Unwanted, and accounts that are Old, because the others you still use."""
    pages, out, seen = {y["url"]: y for y in inc._rows(d["results"].get("mentions"))}, {}, taken(d)
    for k, value in d["marks"].items():
        account = k.startswith("account/")
        url = k.removeprefix("account/")
        y = {} if account else pages.get(url)
        if value != "me" or y is None or y.get("gone") or not lines(url) or (d["state"].get(k) != "old" if account else d["wish"].get("page/" + url) != "unwanted") or inc.spelling(url) in seen:
            continue
        seen.add(inc.spelling(url))
        out[url] = (k if account else "page/" + url, y.get("page_title") or y.get("title") or "", y.get("shows") or [])
    return out


def targets(d, box):
    """{target: what a letter to it needs}, and how many reminders have to go from another mailbox."""
    out, others, sites, there = {}, 0, {}, {}
    mine, known = company.domains(), [(firms.host(b["site"]), b["id"]) for b in letters.brokers()] + list(ALSO.items())
    for url, x in _found(d).items():
        host = firms.host(url)
        bid = next((i for h, i in known if firms.same(host, h)), "")
        if bid:
            there.setdefault(bid, []).append(url)
        elif not any(firms.same(host, h) for h in (*mine, *STATE)):
            sites.setdefault(host, []).append((url, *x))
    for host, rows in sites.items():
        rows.sort(key=lambda r: not r[3])  # those that show private details first
        accounts = all(r[1].startswith("account/") for r in rows)
        out["site:" + hashlib.sha256(host.encode()).hexdigest()[:12]] = {
            "what": "a platform with an old account of the person" if accounts else "a website with pages about the person", "kind": "erase", "bid": "", "copy": "", "name": host, "host": host, "to": "", "rows": rows, "form": ""}
    for b in letters.firms():
        if b.get("engine") or b.get("draft") or (b.get("nomail") and b.get("tried")):  # tried: no address was found on their website either
            continue
        kind = firms.step(b) if not b.get("own") else "remind" if b["status"] == "asked" and b["late"] and b["next"] == "remind" else ""
        if not kind and not b["status"] and there.get(b["id"]):  # you want a page of theirs gone, so they have you
            kind = "object" if b.get("register") else "erase"
        if not kind:
            continue
        if kind == "remind" and b.get("box") and same_email(b["box"]) != same_email(box):
            others += 1  # a reminder from an address they do not know helps nobody
            continue
        out[("request:" if b.get("own") else "company:") + b["id"]] = {
            "what": "a request without an answer in time" if kind == "remind" else "a data broker", "kind": kind, "bid": b["id"], "copy": "", "name": b["name"], "host": firms.host(b["site"]),
            "to": "" if b.get("nomail") else b["to"], "bad": b["to"] if b.get("nomail") else "", "form": b.get("removal", ""), "register": b.get("register", False), "harm": b.get("harm", ""),
            "rows": [(u, "", "", []) for u in dict.fromkeys([*lines(b.get("found")), *(there.get(b["id"], []) if kind != "remind" else [])])]}
    done = {b.get("copy") for b in d["asks"].values()} | {x["copy"] for x in d["drafts"].values() if ours(x)} | {u.removeprefix("copy:") for u in d["leave"] if u.startswith("copy:")}
    for x in inc.old_copies(d):
        if x["url"] not in done:
            out["copy:" + hashlib.sha256(x["url"].encode()).hexdigest()[:12]] = {
                "what": "an old copy of a removed page in the Internet Archive", "kind": "erase", "bid": "", "copy": x["url"], "name": letters.ARCHIVE["name"], "host": letters.ARCHIVE["site"], "to": letters.ARCHIVE["to"], "form": "",
                "rows": [(x["url"], "", "", [])]}
    first = lambda t: (t[1]["kind"] != "remind", not any(r[3] for r in t[1]["rows"]), not t[0].startswith("site:"), t[1]["name"].lower())  # noqa: E731
    return dict(sorted(out.items(), key=first)), others


def waiting(d):
    """Drafts in a mailbox that nobody said were sent: [(target, address)]"""
    return [(x["target"], x["to"]) for x in d["drafts"].values() if x.get("box") and open_(d, x)] + \
           [(("request:" if b.get("own") else "company:") + b["id"], b["draft"].get("to") or b["to"]) for b in letters.firms() if b.get("draft")]


def give(target, box, to="", lang="", said="", every=False, harm="", only=()):
    """The letter for one target: (letter, may it be sent). to: the privacy address, if it is not known here. only: these of its pages and no others."""
    with files._lock:
        d = inc.load()
        x = targets(d, box)[0].get(target)
        if not x:
            raise files.Bad("That target is not open. Ask for the list again.")
        if not x["bid"]:
            letters.room(d, 1 + sum(not v["bid"] for k, v in d["given"].items() if k != target and v["time"] > time.time() - KEEP))  # before the mail goes out: all that were taken must fit in the list
        rows = [r for r in x["rows"] if not only or r[0] in only]
        if only and len(rows) != len(set(only)):
            raise files.Bad("Not all of these addresses belong to this target.")
        to = x["to"] or to.strip()  # the address that is known counts
        if not letters.ADDRESS.fullmatch(to):
            raise files.Bad("The address of this one is not known. Find the privacy or contact address on the website itself, for example in its privacy policy, and give it in “to”.")
        if NOBODY.search(to.partition("@")[0]):
            raise files.Bad("Nobody reads that address. Look for another one on the website.")
        if x.get("bad") and to.lower() == x["bad"].lower():
            raise files.Bad("A mail to that address did not work before. Look for another one on the website.")
        got, entry = _write(d, target, x, rows, box, to, lang, said, every, harm)
        d["given"] = {k: v for k, v in d["given"].items() if v["time"] > time.time() - KEEP}
        d["given"][target] = entry
        inc._save(d)
        return {**got, "to": to}, not entry["odd"]


def _write(d, target, x, rows, box, to="", lang="", said="", every=False, harm=""):
    """(the letter, what to remember of it)"""
    while len("\n".join(r[0] for r in rows)) > LONG:
        rows = rows[:-1]  # the rest goes into the next letter
    t = inc.targets()
    used = {e for i in (d["results"].get("mailbox") or {}).get("items", []) if firms.same(i["host"], x["host"]) for e in i.get("emails", [])} if any(r[1].startswith("account/") for r in rows) else set()
    show = None if target.startswith("request:") else [t["name"], *(e for e in t["emails"] if every or same_email(e) == same_email(box) or e in used)]  # the platform has the address of the account already
    found = "" if x["copy"] else "\n".join([*(r[0] for r in rows), *filter(None, [biz.line(said, 600)])])
    got = letters.letter(x["kind"], x["bid"], lang, show, biz.line(said, 600) if x["copy"] else found, "", x["copy"], "" if x["bid"] or x["copy"] else x["host"], harm if x["kind"] == "object" else "")
    odd = bool(to) and not x["to"] and not firms.same(to.rpartition("@")[2].lower(), x["host"])
    return got, {"target": target, "kind": x["kind"], "bid": x["bid"], "name": "" if x["bid"] or x["copy"] else x["host"], "title": x["name"], "copy": x["copy"], "found": found, "lang": got["lang"], "show": show, "to": to, "odd": odd,
                          "about": "\n".join(r[1] for r in rows if r[1]), "harm": harm.strip() if x["kind"] == "object" else "", "why": "", "box": box, "time": time.time()}


def _sent(x, box, key=""):
    """The mail went out: the month to answer is counted from now."""
    bid = letters.sent(x["bid"], x["kind"], x["to"], None, x["name"], x["found"], "", x["lang"], x["show"], x["copy"], x["about"], key, x["harm"])
    d = inc.load()
    b = letters._firm(d, bid)
    b["box"] = box
    if x["bid"] and x["found"] and x["kind"] != "remind":
        b["found"] = x["found"]
    inc._save(d)


def record(rows, box):
    """{target: (draft, sent or could_not, why)}. Nothing is saved if one of them was not handed out."""
    with files._lock:
        d = inc.load()
        mine = {x["target"]: (k, x) for k, x in d["drafts"].items() if x.get("box")}
        firm = {("request:" if b.get("own") else "company:") + b["id"]: b for b in letters.firms() if b.get("draft")}
        there = targets(d, box)[0]
        for t, (what, _) in rows.items():
            if t not in d["given"] and t not in mine and t not in firm:
                if what != "could_not" or t not in there:
                    raise files.Bad(f"{t}: ask for its letter first.")
                d["given"][t] = _write(d, t, there[t], there[t]["rows"], box)[1]  # they have only a form, so there was no address to write to
        new = [t for t, (what, _) in rows.items() if what == "sent" and (t in d["given"] or t in mine) and not (d["given"].get(t) or mine[t][1])["bid"]]
        if new:
            letters.room(d, len(new))  # all or nothing: a letter that was sent is not forgotten halfway
        inc._save(d)
        for t, (what, why) in rows.items():
            d = inc.load()
            key, x = mine.get(t, ("", None))
            x = d["given"].pop(t, None) or x
            inc._save(d)
            if not x:  # a draft that was written with broker_letters
                firms.was_sent(firm[t]["id"]) if what == "sent" else _keep(firm[t]["id"], None if what == "could_not" else firm[t]["draft"], why)
            elif what == "sent":
                _sent(x, box, key)
            elif x["bid"]:
                _keep(x["bid"], {k: x[k] for k in ("kind", "to", "odd", "harm", "found")} | {"time": time.time(), "box": box} if what == "draft" else None, why)
            else:
                d = inc.load()
                d["drafts"].pop(key, None)
                d["drafts"][key or secrets.token_hex(5)] = {**{k: v for k, v in x.items() if k not in ("box", "failed")}, "time": time.time(),
                                                            **({"box": box} if what == "draft" else {"failed": biz.line(why, 200) or "It did not say why"})}
                inc._save(d)


def _keep(bid, draft, why):
    """A company in a list: the draft, or why there is none."""
    d = inc.load()
    b = letters._firm(d, bid)
    b.pop("draft", None)
    if draft:
        b["draft"] = draft
        b.pop("nomail", None)
    else:
        b.update(nomail=biz.line(why, 200) or "It did not say why", tried=True)
    inc._save(d)


def was_sent(key):
    """You sent the draft that waited in your mailbox."""
    with files._lock:
        x = inc.load()["drafts"].get(key)
        if not x or not x.get("box"):
            raise files.Bad("That draft is not in the list any more.")
        _sent(x, x["box"], key)


def leave(d, x):
    """You put it away: its pages are not taken again."""
    if ours(x):
        d["leave"] = list(dict.fromkeys([*d["leave"], *lines(x["found"]), *(["copy:" + x["copy"]] if x["copy"] else [])]))[-2000:]
