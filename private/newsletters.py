"""Newsletters and other mail with an unsubscribe link, found while the browser reads the mailbox file. You tag each one Keep or Unwanted.

Three ways out, as the sender offers them:
auto: the sender takes a "one-click" request (RFC 8058, the same as the button in Gmail). The online helper sends it, when you press the button.
page: a page of the sender that you open and confirm yourself. Your own AI assistant can try it before you, if you allowed that (assistant.py).
mail: a mail that you send yourself, or that your assistant writes in your own mailbox, if you allowed that and connected it there.
When one does not work, the next one is offered. When none is left, the sender can be blocked in your own mail program (a file for that is made here).
A sender that did not work but has not written for a year either is put away by itself: there is nothing left to stop.
The links hold a code that belongs to you, so they are kept in a hidden file and only sent to the sender they came from.
"""
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import parse_qs, quote, unquote, urlsplit
from xml.sax.saxutils import quoteattr

from . import business as biz
from . import files
from . import incognito as inc
from .mailbox import EMAIL, same_email

MOST = 10_000
PATIENCE = 10  # days a sender gets to stop
A_DAY = 100  # mails that an assistant may write in a day: many alike at once can get a mailbox blocked
SAID = "You said this did not work"  # in lists from before each way was remembered on its own
LABEL = "Blocked newsletters"  # in Gmail


def _file():
    p = inc._person.get()
    return files.ROOT / "me" / (f".incognito-subs-{p}.json" if p else ".incognito-subs.json")


def web(u, kinds=("https", "http")):
    """The address if it is a normal web address, else nothing."""
    try:
        x = urlsplit(u)
        ok = x.scheme.lower() in kinds and x.hostname and "." in x.hostname and not x.username and not x.password and x.port in (None, 80, 443)
    except ValueError:
        return ""
    return u if ok and u.isprintable() and not re.search(r"[\s<>\"\\]", u) else ""


def mailto(u):
    """A mail that asks to stop, with nothing else in it than the address, the subject and the text the sender wants."""
    if not u.lower().startswith("mailto:"):
        return ""
    to, _, q = u[7:].partition("?")
    to, q = unquote(to).strip(), {k.lower(): v[0] for k, v in parse_qs(q).items()}
    if not EMAIL.fullmatch(to):
        return ""
    body = biz.line(q.get("body"), 500)
    return f"mailto:{quote(to, safe='@+')}?subject={quote(biz.line(q.get('subject'), 300) or 'unsubscribe')}" + (f"&body={quote(body)}" if body else "")


def add(rows):
    """What one mailbox showed. Tags stay, and the newest link of a sender counts, because old ones stop working."""
    with files._lock:
        all_ = biz._load(_file(), {})
        for r in rows:
            sender = r["sender"].lower()
            ways = {"post": web(r["post"], ("https",)), "link": web(r["link"]), "mail": mailto(r["mail"]), "alt": web(r.get("alt", ""))}
            if not EMAIL.fullmatch(sender) or not any(ways.values()):
                continue
            to = r["to"].lower() if EMAIL.fullmatch(r["to"]) else ""
            k = hashlib.sha256(f"{sender}|{to}".encode()).hexdigest()[:16]
            o = all_.get(k)
            x = {"sender": sender, "to": to, "name": biz.line(r["name"], 80), "subject": biz.line(r["subject"], 200), "n": r["n"], "first": r["first"], "last": r["last"],
                 "at": r["at"], "forged": r["forged"], **ways}
            if o:
                if o["at"] > x["at"]:
                    x.update({f: o.get(f, "") for f in ("at", "forged", *ways)})
                if o["last"] > x["last"]:
                    x.update({f: o[f] for f in ("last", "name", "subject")})
                x.update(n=max(o["n"], x["n"]), first=min(o["first"], x["first"]))
                x.update({f: o[f] for f in ("tag", "done", "how", "helper", "wrote", "asked", "draft", "nomail") if o.get(f)})
                x["alt"] = x["alt"] or o.get("alt", "")
                tried = _tried(o)
                if tried:
                    newer = x["at"] > o["at"]
                    x["tried"] = [t for t in tried if not newer or t != _key("auto", o["post"])]  # the automatic request may work the next time
                    if o.get("fail") and not (newer and any(kind != "mail" for kind, _ in _left(x))):  # with a newer link it is worth another try
                        x["fail"] = o["fail"]
            all_[k] = x
        if len(all_) > MOST:
            all_ = dict(sorted(all_.items(), key=lambda t: (bool(t[1].get("tag")), t[1]["last"]), reverse=True)[:MOST])
        biz._write(_file(), json.dumps(all_, ensure_ascii=False))
    return {"subs": len(all_)}


OPEN = ("unwanted", "stuck")  # the lists with senders that still have to stop


def _again(x):
    """Did they write after they had time to stop? One that you blocked may go on writing: you do not see it."""
    return bool(x.get("done")) and x.get("how") != "block" and x["last"] > date.fromtimestamp(x["done"] + PATIENCE * 86400).isoformat()


def _key(kind, url):
    return hashlib.sha256(f"{kind} {url}".encode()).hexdigest()[:12]


def _ways(x):
    """All ways this sender offers, the easiest first. alt is the link in the text of a mail that also has one in its header."""
    ways = [("auto", x["post"])] if x["post"] and not x["forged"] else []
    ways += [("page", u) for u in dict.fromkeys((x["link"] or x["post"], x.get("alt", ""))) if u]
    return ways + ([("mail", x["mail"])] if x["mail"] else [])


def _tried(x):
    """The ways that did not work. Older lists only say that something did not."""
    if "tried" in x:
        return x["tried"]
    if not x.get("fail"):
        return []
    page = x["link"] or x["post"]
    if x["fail"] != SAID:
        return [_key("auto", x["post"])]
    return [_key("auto", x["post"]), _key("page", page)] if page else [_key("mail", x["mail"])]


def _left(x):
    tried = _tried(x)
    return [(kind, url) for kind, url in _ways(x) if _key(kind, url) not in tried]


def _way(x):
    """What to do next: (auto, page or mail, its address), or block when nothing is left."""
    return (_left(x) or [("block", "")])[0]


def _newest(all_):
    """The day of the newest mail to each address of yours: silence is measured from there, because the mailbox file may be old."""
    out = {}
    for x in all_.values():
        out[x["to"]] = max(out.get(x["to"], ""), x["last"])
    return out


def _quiet(x, newest):
    """More than a year older than your newest mail."""
    n = newest[x["to"]]
    return x["last"] < f"{int(n[:4]) - 1}{n[4:]}"


def _place(x, newest):
    """The list it is shown in. newsletters.js does the same in nwsIn."""
    if x.get("tag") != "unwanted":
        return x.get("tag") or "open"
    if x.get("done") and not _again(x):
        return "closed" if x.get("how") == "block" else "done"
    if x.get("fail"):
        return "closed" if _quiet(x, newest) else "stuck"
    return "unwanted"


def state():
    out, all_ = [], biz._load(_file(), {})
    newest = _newest(all_)
    for k, x in all_.items():
        (way, url), again = _way(x), _again(x)
        out.append({"id": k, **{f: x[f] for f in ("sender", "to", "name", "subject", "n", "first", "last", "forged")}, "tag": x.get("tag", ""), "way": way, "link": url if way == "page" else "", "mail": x["mail"],
                    "goes": (urlsplit(url).hostname or "").removeprefix("www.") if way in ("auto", "page") else "", "done": 0 if again else x.get("done", 0), "how": x.get("how", ""), "again": again, "fail": x.get("fail", ""),
                    "helper": x["helper"]["why"] if _was_helped(x) else "", "wrote": x.get("wrote") if _place(x, newest) == "stuck" else None, "draft": x.get("draft", 0) if _place(x, newest) in OPEN else 0, "nomail": x.get("nomail", ""), "quiet": _quiet(x, newest)})
    return {"items": sorted(out, key=lambda x: (-x["n"], x["sender"], x["to"]))}


def counts():
    """For the statistics. unwanted: still to leave; stuck: something did not work; closed: blocked by you, or silent; done: left, and not written again since."""
    n, all_ = {"total": 0, "keep": 0, "unwanted": 0, "stuck": 0, "closed": 0, "done": 0, "open": 0}, biz._load(_file(), {})
    newest = _newest(all_)
    for x in all_.values():
        n["total"] += 1
        n[_place(x, newest)] += 1
    return n


def _change(ids, fn):
    with files._lock:
        all_ = biz._load(_file(), {})
        if not ids or not set(ids) <= set(all_):
            raise files.Bad("That subscription is not in the list any more.")
        for k in ids:
            fn(all_[k])
        biz._write(_file(), json.dumps(all_, ensure_ascii=False))


def tag(ids, value):
    if value not in ("", "keep", "unwanted"):
        raise files.Bad("Choose Keep or Unwanted.")

    def one(x):
        x.pop("tag", None)
        if value:
            x["tag"] = value
    _change(ids, one)


def done(ids, outcome):
    """You unsubscribed (done), tried it and it did not work (failed), blocked the sender in your mail program (blocked), sent
    the mail that Claude wrote or left as a draft (sent), or take the last one back ("")."""
    if outcome not in ("", "done", "failed", "blocked", "sent"):
        raise files.Bad("Choose an outcome.")

    def one(x):
        kind, url = _way(x)
        if outcome == "sent":
            if x.pop("draft", None) or x.get("wrote"):
                x.pop("wrote", None)
                x.update(tag="unwanted", done=time.time(), how="mail", asked=time.time())
            return
        if outcome == "failed":
            if url:
                x["tried"] = [*_tried(x), _key(kind, url)]
                x["fail"] = "You said the mail did not work" if kind == "mail" else "You said their page did not work"
            x["tag"] = "unwanted"
        elif outcome:
            x.update(tag="unwanted", done=time.time(), how="block" if outcome == "blocked" else kind if kind == "mail" else "page")
            return
        elif not x.get("done"):  # nothing was done yet, so what did not work is taken back
            x.pop("fail", None)
            x.pop("tried", None)
        x.pop("done", None)
        x.pop("how", None)
    _change(ids, one)


# ---------- what your AI assistant tried, before you have to

def _was_helped(x):
    """The assistant could not do it with the link that is next now. With a newer link it may try again."""
    return bool(x.get("helper")) and x["helper"]["key"] == _key(*_way(x))


def to_help():
    """(senders with a page that the assistant can try, how many take an automatic request that was not sent yet). Never one that may be
    forged: its page could be anybody's."""
    rows, waiting, all_ = [], 0, biz._load(_file(), {})
    newest = _newest(all_)
    for k, x in all_.items():
        if _place(x, newest) not in OPEN or x.get("draft"):  # a mail to them is on its way
            continue
        way, url = _way(x)
        if way == "auto":
            waiting += 1
        elif way == "page" and not x["forged"] and not _was_helped(x):
            rows.append({"id": k, "sender": x["sender"], "name": x["name"], "page": url, "address_that_gets_the_mails": x["to"], "mails": x["n"]})
    return sorted(rows, key=lambda r: -r["mails"]), waiting


def helped(k, ok, why):
    def one(x):
        way, url = _way(x)
        if x.get("tag") != "unwanted" or way != "page" or x["forged"] or (x.get("done") and not _again(x)):
            raise files.Bad("That sender does not wait for you.")
        if ok:
            x.pop("helper", None)
            x.update(done=time.time(), how="assistant")
        else:
            x["helper"] = {"key": _key(way, url), "why": biz.line(why, 200), "time": time.time()}
    _change([k], one)


# ---------- mails that your Claude writes, for you to send (claude.py)

NOBODY = re.compile(r"no[-_.]?(?:t[-_.]?)?repl(?:y|ies)|bounce|mailer|noresponse|no[-_.]?response|unattended|postmaster|ne-?pas-?repondre|nicht-?antworten|ei-?vasta|automat", re.I)


def to_write():
    """Senders where nothing worked and that have an address somebody may read. One that may be forged gets no answer: it would only learn
    that your address is in use. A sender that takes a mail with a fixed text is not here either: that mail is ready already."""
    all_ = biz._load(_file(), {})
    newest = _newest(all_)
    rows = [(k, x) for k, x in all_.items() if _place(x, newest) == "stuck" and _way(x)[0] in ("page", "block") and x["to"] and not x["forged"]
            and not x.get("wrote") and not x.get("asked") and not NOBODY.search(x["sender"].partition("@")[0])]
    return sorted(rows, key=lambda r: -r[1]["n"])


def wrote(rows):
    """[(id, subject, text with [address] in it)]: kept with the sender until you sent it or threw it away."""
    open_ = {k for k, _ in to_write()}
    if odd := [k for k, *_ in rows if k not in open_]:
        raise files.Bad(f"Not in the list of senders to write to: {', '.join(odd[:5])}")
    text = {k: (s, t) for k, s, t in rows}
    with files._lock:
        all_ = biz._load(_file(), {})
        for k, (s, t) in text.items():
            if k in all_:
                all_[k]["wrote"] = {"subject": biz.line(s, 150), "text": t.replace("[address]", all_[k]["to"]), "time": time.time()}
        biz._write(_file(), json.dumps(all_, ensure_ascii=False))


def unwrite(k):
    def one(x):
        x.pop("wrote", None)
        x.pop("draft", None)
        x["asked"] = time.time()  # you did not want it, so it is not written again
    _change([k], one)


# ---------- mails that your assistant writes in your own mailbox (assistant.py)

def _mailable(x, newest):
    """Each sender gets one mail. Never one that may be forged, and none to an address that nobody reads, unless they ask for a mail there."""
    way = _way(x)[0]
    return _place(x, newest) in OPEN and way != "auto" and bool(x["to"]) and not x["forged"] and not x.get("asked") and not x.get("draft") \
        and (way == "mail" or not NOBODY.search(x["sender"].partition("@")[0]))


def to_mail(box, which=OPEN):
    """For the mailbox with this address: (senders to write to, those with a draft that was not sent yet, how many take an automatic request
    first, how many may still be written to today, {other address of yours: how many wait there})."""
    all_, box, now = biz._load(_file(), {}), same_email(box), time.time()
    newest = _newest(all_)
    rows, drafts, waiting, others = [], [], 0, {}
    today = sum(1 for x in all_.values() if x.get("asked", 0) > now - 86400 and (x.get("draft") or x.get("done")))
    for k, x in all_.items():
        place = _place(x, newest)
        if place not in which or not x["to"]:
            continue
        mine, ok = same_email(x["to"]) == box, _mailable(x, newest)
        if not mine:
            if ok:
                others[x["to"]] = others.get(x["to"], 0) + 1
        elif ok:
            rows.append((k, x, place))
        elif x.get("draft"):
            drafts.append((k, x))
        elif _way(x)[0] == "auto":
            waiting += 1
    rows.sort(key=lambda r: (r[2] != "stuck", -r[1]["n"]))
    return rows, drafts, waiting, max(0, A_DAY - today), others


def mail_of(x):
    """(to, subject, text) of the mail to write. The last two are empty when the assistant has to find the words."""
    if _way(x)[0] == "mail":  # the sender said what the mail must be: a program reads it
        to, _, q = x["mail"][7:].partition("?")
        q = {k: v[0] for k, v in parse_qs(q).items()}
        return unquote(to), q.get("subject", "unsubscribe"), q.get("body", "unsubscribe")
    w = x.get("wrote") or {}
    return x["sender"], w.get("subject", ""), w.get("text", "")


def mailed(rows):
    """{id: (draft, sent or could_not, why)}: what your assistant did in your mailbox. All or nothing is saved."""
    with files._lock:
        all_ = biz._load(_file(), {})
        newest, now = _newest(all_), time.time()
        for k, (what, why) in rows.items():
            x = all_.get(k)
            if not x or not (_mailable(x, newest) or (x.get("draft") and _place(x, newest) in OPEN) or (what == "could_not" and x.get("tag") == "unwanted" and x.get("how") == "mail")):
                raise files.Bad(f"{k} is not in the list of senders to write to.")
            way, url = _way(x)
            for f in ("wrote", "draft", "nomail"):
                x.pop(f, None)
            x["asked"] = now
            if what == "draft":
                x["draft"] = now
            elif what == "sent":
                x.update(done=now, how="mail")
            else:  # the next way is offered
                x.pop("done", None)
                x.pop("how", None)
                if way == "mail":
                    x.update(tried=[*_tried(x), _key(way, url)], fail=biz.line(why, 200))
                else:
                    x["nomail"] = biz.line(why, 200)
        biz._write(_file(), json.dumps(all_, ensure_ascii=False))


# ---------- files to take along: to block senders in your mail program, or to ask for help

def _gmail(senders):
    """Filters for Gmail's own import. Nothing is deleted: the mails skip the inbox and get a label."""
    some, rows = [], []
    for s in senders:
        if some and len(" OR ".join([*some, s])) > 1200:  # Gmail does not take very long ones
            rows.append(some)
            some = []
        some.append(s)
    rows.append(some)
    does = "".join(f"<apps:property name='{k}' value={quoteattr(v)}/>" for k, v in (("label", LABEL), ("shouldArchive", "true"), ("shouldMarkAsRead", "true")))
    return ("<?xml version='1.0' encoding='UTF-8'?>\n<feed xmlns='http://www.w3.org/2005/Atom' xmlns:apps='http://schemas.google.com/apps/2006'>\n<title>Mail Filters</title>\n"
            + "".join(f"<entry><category term='filter'></category><title>Mail Filter</title><content></content><apps:property name='from' value={quoteattr(' OR '.join(r))}/>{does}</entry>\n" for r in rows) + "</feed>\n")


WORD = re.compile(r"[A-Za-z]{1,2}|v\d|(?:[A-Z]?[a-z]{2,15}){1,3}")


def shape(u, own=""):
    """What kind of link it is, without the codes in it that belong to you: https://x.ee/unsubscribe/…?id=…"""
    if u.startswith("mailto:"):
        return "mailto:…@" + unquote(u[7:].partition("?")[0]).rpartition("@")[2]
    x, mine = urlsplit(u), [w for w in re.split(r"[^a-z]+", own.lower()) if len(w) > 2]

    def ok(t):
        return len(t) <= 40 and all(WORD.fullmatch(w) for w in re.split(r"[-_.]", t) if w) and not any(w in t.lower() for w in mine)
    path = "/".join(t if ok(t) else "…" for t in x.path.split("/"))
    names = [k if ok(k) else "…" for k, eq, _ in (q.partition("=") for q in x.query.split("&")) if eq]
    return f"{x.scheme}://{x.hostname}{path}" + ("?" + "&".join(f"{k}=…" for k in names) if names else "?…" if x.query else "") + ("#…" if x.fragment else "")


def _help(rows, newest):
    """What did not work, for somebody who should find out why. Without your addresses, the subjects and the codes in the links."""
    out = []
    for x in rows:
        tried = _tried(x)
        out.append({"sender": x["sender"], "mails": x["n"], "first": x["first"], "last": x["last"], "silent": _quiet(x, newest), "forged": x["forged"], "said": x.get("fail", ""), "next": _way(x)[0],
                    "ways": [{"kind": kind, "to": shape(url, x["to"]), "tried": _key(kind, url) in tried} for kind, url in _ways(x)]})
    return json.dumps({"what": "Newsletters that Incognito could not unsubscribe from", "made": date.today().isoformat(), "items": out}, ensure_ascii=False, indent=1)


def export(ids, kind):
    all_ = biz._load(_file(), {})
    if not ids or not set(ids) <= set(all_):
        raise files.Bad("That subscription is not in the list any more.")
    rows = [all_[k] for k in ids]
    senders = sorted({x["sender"] for x in rows})
    if kind == "gmail":
        return {"name": "Gmail filters.xml", "text": _gmail(senders)}
    if kind == "list":
        return {"name": "Senders to block.txt", "text": "\n".join(senders) + "\n"}
    return {"name": "Newsletters that did not work.json", "text": _help(rows, _newest(all_))}


def leave(ids):
    """Sends the one-click request for each. Never for one that is not tagged Unwanted. {id: "" or why it did not work}"""
    all_ = biz._load(_file(), {})
    if not ids or not all(k in all_ and all_[k].get("tag") == "unwanted" for k in ids):
        raise files.Bad("Tag it Unwanted first.")
    todo = [k for k in dict.fromkeys(ids) if _way(all_[k])[0] == "auto" and (not all_[k].get("done") or _again(all_[k]))]
    if not todo:
        return {}

    def ask(k):
        try:
            return k, inc.call("/unsubscribe", {"url": all_[k]["post"]}, 60)["why"]
        except (files.Bad, inc.Off) as e:
            return k, e
    with ThreadPoolExecutor(5) as pool:
        got = dict(pool.map(ask, todo))
    said = {k: v for k, v in got.items() if isinstance(v, str)}
    if said:
        def one(k, x):
            if said[k]:
                x["tried"] = [*_tried(x), _key("auto", all_[k]["post"])]
                x["fail"] = biz.line(said[k], 200)
            else:
                x.pop("fail", None)
                x.update(done=time.time(), how="auto")
        with files._lock:
            now = biz._load(_file(), {})
            for k in said:
                if k in now:
                    one(k, now[k])
            biz._write(_file(), json.dumps(now, ensure_ascii=False))
    for v in got.values():
        if not isinstance(v, str):  # the helper is not there: this says nothing about the sender
            raise files.Bad(str(v))
    return said


def clear():
    with files._lock:
        _file().unlink(missing_ok=True)
