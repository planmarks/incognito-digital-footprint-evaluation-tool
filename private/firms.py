"""What your assistant does about data brokers and your letters, over MCP (assistant.py has the tools): it looks you up in their own search, writes
your letters in your own mailbox, and reads what they answered there. Incognito has no way into that mailbox.

What it says is kept next to the company as a suggestion, and you decide: only decide() and your own buttons change a status. What it says about a
mail that it sent is the exception, because the month to answer has to be counted from that day. Kept with each company:
    advice  {value: listed, absent or unsure, url, why, time}     draft   {kind, time, box, to}: written in your mailbox, not sent yet
    nomail  why a mail to them did not work                       answer  {value, why, time}: what they answered
    box     the mailbox the first letter came from                read    until when their answers were looked through
"""
import time
from urllib.parse import urlsplit

from . import business as biz
from . import files, letters
from . import incognito as inc
from .mailbox import same_email

ANSWERS = ("removed", "nothing", "partly", "limited", "needs_more", "more_time", "refused", "bounced")
DECIDE = {"listed": ("found",), "absent": ("none",), "unsure": (), "removed": ("removed",), "nothing": ("none",), "partly": ("removed", "refused"), "limited": ("public", "refused"), "needs_more": (),
          "more_time": ("more",), "refused": ("refused", "public"), "bounced": ("undo",)}


def host(url):
    try:
        return (urlsplit(str(url or "")).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def same(a, b):
    """Do two addresses belong to one website? shop.example.ee and example.ee do."""
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


# ---------- looking you up

def to_look(again=False):
    return [b for b in letters.brokers() if b["way"] == "look" and not b["status"] and (again or not b.get("advice"))]


def looked(rows):
    """{id: (listed, absent or unsure, address of the page, why)}. All or nothing is saved."""
    with files._lock:
        d, open_ = inc.load(), {b["id"]: b for b in to_look(True)}
        for i, (value, url, why) in rows.items():
            b = open_.get(i)
            if not b:
                raise files.Bad(f"{i} is not in the list of companies to look at.")
            if value == "listed" and not (url.startswith(("https://", "http://")) and same(host(url), host(b["site"]))):
                raise files.Bad(f"{i}: give the address of the page about the person, on {host(b['site'])} itself.")
            letters._firm(d, i)["advice"] = {"value": value, "url": url[:500] if value == "listed" else "", "why": biz.line(why, 300), "time": time.time()}
        inc._save(d)


# ---------- letters in your mailbox

def step(b):
    """The letter that a company should get now, or ''."""
    if b["status"] == "asked":
        return "remind" if b["late"] and b["next"] == "remind" else ""
    return b["first"] if b["status"] == "found" or (not b["status"] and b["way"] == "write") else ""


def to_send(box):
    """From the mailbox with this address: ([(company, kind)], those with a draft, those that have only a form, how many got their first letter from
    another mailbox)."""
    rows, drafts, forms, others = [], [], [], 0
    for b in letters.brokers():
        kind = step(b)
        if b.get("draft"):
            drafts.append(b)
        elif kind and kind == "remind" and b.get("box") and same_email(b["box"]) != same_email(box):
            others += 1  # a reminder from an address they do not know helps nobody
        elif kind and b["to"] and not b.get("nomail"):
            rows.append((b, kind))
        elif kind:
            forms.append(b)
    rows.sort(key=lambda r: (r[1] != "remind", r[0]["status"] != "found", r[0]["name"].lower()))
    return rows, drafts, forms, others


def mine(box):
    """Is this one of your own addresses?"""
    return same_email(box) in {same_email(e) for e in inc.targets()["emails"]}


def text(b, kind, box, every=False, harm=""):
    """The letter as it goes out: with your name and this address, and your other addresses only if you want that. harm: your own reasons, for an objection."""
    t = inc.targets()
    own = [e for e in t["emails"] if every or same_email(e) == same_email(box)]
    return letters.letter(kind, b["id"], show=[t["name"], *own], found=b.get("found", ""), harm=harm)


def mailed(rows, box):
    """{id: (draft, sent or could_not, why)}"""
    with files._lock:
        to_do, drafts, _, _ = to_send(box)
        kinds = {b["id"]: (b, k) for b, k in to_do} | {b["id"]: (b, b["draft"]["kind"]) for b in drafts}
        for i in rows:
            if i not in kinds:
                raise files.Bad(f"{i} is not in the list of companies to write to.")
        for i, (what, why) in rows.items():
            b, kind = kinds[i]
            if what == "sent":
                letters.sent(i, kind, b["to"])
            d = inc.load()
            x = letters._firm(d, i)
            x.pop("draft", None)
            if what == "draft":
                x["draft"] = {"kind": kind, "time": time.time(), "box": box}
            elif what == "sent":
                x["box"] = box
            else:
                x["nomail"] = biz.line(why, 200) or "It did not say why"
            inc._save(d)


def was_sent(i):
    """You sent the draft that waited in your mailbox."""
    with files._lock:
        b = next((b for b in letters.firms() if b["id"] == i and b.get("draft")), None)
        if not b:
            raise files.Bad("There is no draft for this company any more.")
        x = b["draft"]
        letters.sent(i, x["kind"], x.get("to") or b["to"], harm=x.get("harm", ""))
        d = inc.load()
        b = letters._firm(d, i)
        b["box"] = x["box"]
        if x.get("found") and x["kind"] != "remind":
            b["found"] = x["found"]
        inc._save(d)


# ---------- their answers

def waiting(again=False):
    """Every open request, except those with an answer that you have not decided about yet."""
    return sorted((b for b in letters.firms() if b["status"] == "asked" and not b.get("engine") and (again or not b.get("answer"))), key=lambda b: (not b["late"], letters._asked(b)["time"]))


def answered(rows):
    """{id: (one of ANSWERS, what they wrote)}"""
    with files._lock:
        d, open_ = inc.load(), {b["id"] for b in waiting(True)}
        for i, (value, why) in rows.items():
            if i not in open_:
                raise files.Bad(f"{i} is not in the list of requests that wait for an answer.")
            if value == "limited" and i not in inc.REGISTERS:
                raise files.Bad(f"{i} does not show the business register. Say partly if they keep some of the data.")
            letters._firm(d, i)["answer"] = {"value": value, "why": biz.line(why, 300), "time": time.time()}
        inc._save(d)


def decide(i, what):
    """What you say to a suggestion: one of DECIDE for it, or drop to put it away."""
    with files._lock:
        d = inc.load()
        b = letters._firm(d, i)
        said = b.get("answer") or b.get("advice")
        if not said or what not in (*DECIDE[said["value"]], "drop") or (what == "public" and i not in inc.REGISTERS):
            raise files.Bad("That suggestion is not there any more.")
        if b.get("answer"):
            b["read"] = said["time"]  # an older mail is not brought up again
        own, url, mail = i in d["asks"], said.get("url", ""), said["value"] == "bounced"
        b.pop("answer", None)
        if what != "drop" or "url" not in said:
            b.pop("advice", None)
        else:
            b["advice"] = {**said, "value": "unsure", "url": "", "why": "You put its suggestion away", "off": True}  # so that it does not look there again
        if what == "found" and url:
            b["found"] = url  # it goes into the letter
        if what == "refused":
            b["refused"] = time.time()
        if mail and what == "undo":
            b["nomail"] = said["why"]
        inc._save(d)
        if what in ("found", "none", "removed", "public"):
            letters.settle(i, "done") if own else inc.set_broker(i, what, b.get("note", ""))
        elif what == "more":
            letters.more_time(i)
        elif what == "undo":
            letters.undo(i)
