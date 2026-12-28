"""Files from Incognito. Lists as .csv, for a spreadsheet: what New Scan found, the platforms, the removal requests and the links. And the whole report as one .zip."""
import csv
import io
import re
import zipfile
from datetime import date

from . import dossier, letters, summary
from . import incognito as inc

MARKS = {"me": "Correct", "not": "False", "gone": "Removed", "": "Not looked at"}
LIFE, WISH = {"active": "Active", "old": "Old"}, {"ok": "Acceptable", "unwanted": "Unwanted"}
KINDS = {**dossier.ONE, "google": "public Google account"}
FORMULA = re.compile(r"^\s*[=+\-@\t\r]")  # a spreadsheet would run it, and these texts come from other people's websites


def cell(v):
    """What goes into one cell. A list is written with ; between."""
    v = "; ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v if v is not None else "")
    v = " ".join(v.split())
    return "'" + v if FORMULA.match(v) and not re.fullmatch(r"[+-]?\d[\d ]*", v) else v  # a phone number or an amount is harmless


def _day(t):
    return date.fromtimestamp(t).isoformat() if t else ""


def _with(f):
    return [b.split(":", 1)[1] for b in f["by"]]


def findings():
    """Everything that is saved about you, also what you marked False or Removed: the column says so."""
    d, t = inc.load(), inc.targets()
    rows, there = [], set()
    known = dossier.findings(d, t)
    for f in [*known, *(x for x in dossier.new(d, t) if x["mark"] != "me")]:
        there |= {f["key"], *f.get("also", [])}
        what = [f["sub"]] if f["sub"] else []
        if f.get("shows"):
            what.append("Shows your " + ", ".join(f["shows"]))
        rows.append([KINDS[f["kind"]], f["title"], MARKS[f["mark"]], LIFE.get(d["state"].get(f["key"]), ""), WISH.get(d["wish"].get(f["key"]), ""), _with(f), what, f.get("date", "") or f.get("last", ""), f.get("url", "")])
    rows += [[KINDS.get(x["kind"], x["kind"]), x["title"], MARKS["gone"], "", "", _with({"by": x.get("by") or []}), ["Not found by the last scan"], "", x["url"]] for x in d["removed"].values() if x["key"] not in there]
    rows += [["old copy", x["title"], "", "", "", [], [f"The Internet Archive has copies from {x['first'][:4]} to {x['last'][:4]}"], x["last"], x["link"]] for x in inc.old_copies(d)]
    return ["Kind", "Name", "Your mark", "Active or old", "Acceptable or unwanted", "Found with", "Details", "Date", "Link"], rows


def _asked():
    """What you asked a website to remove, and wait for."""
    return {u.strip() for b in letters.asks() if b["status"] == "asked" and not b.get("engine") and not b.get("copy") and not b.get("leak") for u in [*b["found"].split("\n"), *(re.sub(r"^(page|account)/", "", x) for x in b["about"].split("\n"))]}


def platforms():
    """The Platforms of the dossier, a line for each account. False and removed ones are not among them."""
    d, t, asked = inc.load(), inc.targets(), _asked()
    own = lambda f: f["profile"] or re.fullmatch(r"https?://[^/]+/+[^/].*", f["url"])  # noqa: E731
    return (["Type", "Platform", "Your mark", "Active or old", "What it is", "Usernames", "Emails", "Removal requested", "Link"],
            [[k["name"], x["name"], MARKS[f["mark"]], LIFE.get(d["state"].get(f["key"]), ""), "page that mentions you" if f["page"] else "account" if own(f) else "email trace", f["users"], f["emails"], "Yes" if f["url"] in asked else "", f["url"]]
             for k in dossier.on_platforms(dossier.findings(d, t))["types"] for x in k["platforms"] for f in x["finds"]])


def pages():
    """The Pages of the dossier, a line for each. False and removed ones are not among them."""
    d, t, asked = inc.load(), inc.targets(), _asked()
    return (["Type", "Website", "Page", "Your mark", "Acceptable or unwanted", "Active or old", "Data found on it", "The details", "Text", "Date", "Found with", "Removal requested", "Link"],
            [[k["name"], x["name"], f["title"], MARKS[f["mark"]], WISH.get(d["wish"].get(f["key"]), ""), LIFE.get(d["state"].get(f["key"]), ""), list(dict.fromkeys(kind for kind, _ in f["holds"])), [v for _, v in f["holds"] if v], f["sub"], f["date"], f["with"], "Yes" if f["url"] in asked else "", f["url"]]
             for k in dossier.on_pages(d, dossier.findings(d, t), t)["types"] for x in k["platforms"] for f in x["finds"]])


def requests():
    waits, done = summary.requests(letters.brokers(), letters.asks())
    rows = []
    for b in [*waits, *done]:
        sent = b["letters"]
        say = "Removed" if b in done else "They refused" if b.get("refused") else "No answer in time" if b["late"] else "Waiting for an answer"
        rows.append([b["name"], say, _day(sent[0]["time"] if sent else b.get("time")), [f"{letters.KINDS[x['kind']]} ({_day(x['time'])})" for x in sent], _day(b["due"]) if b["status"] == "asked" else "",
                     b["to"], (b.get("found") or b.get("copy") or "").split(), b.get("show") or [], b["note"], b["site"]])
    return ["Company", "Status", "First asked", "Letters", "Answer due", "Their address", "About", "Your details in it", "Your note", "Website"], rows


def links():
    d = inc.load()
    return ["Kind", "Name", "Link"], [[KINDS[f["kind"]], f["title"], f["url"]] for f in dossier.report(d)["findings"] if f["url"]]


NAMES = {"findings": ("Scan results", findings), "platforms": ("Platforms", platforms), "pages": ("Pages", pages), "requests": ("Removal requests", requests), "links": ("Links to findings", links)}


def _name(title, kind):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", f"{title} - {inc.targets()['name'] or 'me'} - {date.today().isoformat()}.{kind}")


def make(what):
    """{name, text}. The mark at the start tells a spreadsheet that the letters are UTF-8."""
    title, get = NAMES[what]
    head, rows = get()
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(head)
    w.writerows([cell(v) for v in row] for row in rows)
    return {"name": _name(title, "csv"), "text": "\ufeff" + out.getvalue(), "count": len(rows)}


def everything(advice):
    """All parts of the report, each in a file of its own, in one .zip."""
    d, out = inc.load(), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for title, what in (("Details", "details"), ("Removal requests", "requests"), ("To Do", "todo"), ("Recommendations", "advice"), ("Links to findings", "links")):
            if what in NAMES:
                x = make(what)
                z.writestr(x["name"], x["text"])
            else:
                z.writestr(_name(title, "pdf"), dossier.make(d, what, advice if what == "advice" else ()))
    return out.getvalue()
