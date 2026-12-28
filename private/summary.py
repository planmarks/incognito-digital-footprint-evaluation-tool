"""The numbers in the dossier's report: what you gave, what was found, and what became of it. Only what you marked as correct counts.

The page and the PDF show the same groups: [{key, title, rows: [[name, value]]}]. A value is a number, a text, or a list of names.
"""
import re

from . import dossier, leaks, letters, newsletters, platforms, score, todo
from . import incognito as inc

# what a leak held, in the words of the services that know the leaks -> the row it goes into
HELD = [("Username(s)", re.compile(r"\b(user|nick|screen) ?names?\b", re.I)), ("Phone number(s)", re.compile(r"\bphone", re.I)), ("Date of birth", re.compile(r"\bbirth", re.I)),
        ("Password(s)", leaks.HELD), ("Name(s)", re.compile(r"^((full|first|last|real) )?names?$", re.I)), ("Geolocation(s)", re.compile(r"geo|location|physical address|home address", re.I)),
        ("Profile photo(s)", re.compile(r"photo|avatar|picture", re.I))]


def requests(brokers, asks):
    """(waiting for an answer, done). A question that was answered is not a removal, and search engines are counted elsewhere."""
    mine = [b for b in asks if not b.get("engine")]
    done = [b for b in mine if b["status"] == "done" and any(x["kind"] in ("erase", "both") for x in b.get("letters", []))]
    return [b for b in (*brokers, *mine) if b["status"] == "asked"], [*(b for b in brokers if b["status"] == "removed"), *done]


def _known(fs):
    """{address of a finding, in each of its spellings: the finding}"""
    return {k: f for f in fs for k in (f["key"], *f.get("also", []))}


def _said(good, t):
    """Names and phone numbers that your own profiles show and that are not in the settings."""
    digits = lambda v: re.sub(r"\D", "", v)[-7:]  # with or without the country  # noqa: E731
    names, phones = {}, {}
    for f in good:
        if f["kind"] == "google" and f["title"] != f["key"].split("/", 1)[1]:
            names.setdefault(f["title"].lower(), f["title"])
        for k, v in (f.get("info") or {}).items():
            v = str(v).strip()
            if re.fullmatch(r"(full|real)_?name", k, re.I) and v:
                names.setdefault(v.lower(), v)
            elif re.search(r"phone|mobile", k, re.I) and len(digits(v)) == 7:
                phones.setdefault(digits(v), v)
    mine, have = {n.lower() for n in [t["name"], *t["names"]]}, {digits(p) for p in t["phones"]}
    return [v for k, v in names.items() if k not in mine], [v for k, v in phones.items() if k not in have]


def make(d, t, g, r, s, total, given, brokers, asks):
    """g: dossier.graph, r: dossier.report, s: score.score, total: incognito.summary, given: incognito.given"""
    res, marks, good = d["results"], d["marks"], r["findings"]
    of = lambda kind: [f for f in good if f["kind"] == kind]  # noqa: E731
    out, person = [], inc._person.get()

    def group(key, title, rows):
        out.append({"key": key, "title": title, "rows": rows})
    born = ".".join(reversed(r["born"].split("-"))) if r["born"] else "Not given"
    group("given", "Provided data", [["Email(s)", len(t["emails"])], ["Username(s)", len(t["usernames"])], ["Phone number(s)", len(t["phones"])], ["Date of birth", born],
                                     *([["Password(s)", given["passwords"]]] if "passwords" in given else []), ["Name(s)", len(list(filter(None, [t["name"], *t["names"]])))],
                                     ["Domain(s)", len(t["domains"])], *([["Business(es)", given["companies"]]] if "companies" in given else [])])
    box, sub = res.get("mailbox") or {}, newsletters.counts()
    group("mail", "Mailboxes", [["Uploaded mailboxes", len(box.get("boxes") or []) or int(bool(box.get("mails")))],
                                ["Unique accounts found", len({x["host"] for x in box.get("items", []) if (x["sure"] or marks.get("account/https://" + x["host"]) == "me") and marks.get("account/https://" + x["host"]) != "not"})],
                                ["Newsletters found", sub["total"]], ["Kept newsletters", sub["keep"]], ["Unwanted", sub["unwanted"]], ["Closed", sub["closed"]], ["Unsubscribed", sub["done"]], ["Couldn’t unsubscribe", sub["stuck"]]])
    held = {name: [] for name, _ in HELD}
    for f in of("leak"):
        for name, words in HELD:
            if any(words.search(x) for x in f["data"]):
                held[name].append(f["title"])
    leaked = list(dict.fromkeys(b[6:] for f in of("leak") for b in f["by"] if b.startswith("email:")))
    group("leaks", "Leaks", [["Email(s)", leaked], *([k, len(v) if k == "Password(s)" else v] for k, v in held.items())])
    # on the map: does an account hang from one detail only, or does it tie things together?
    accounts, leak_ids, near = {n["id"] for n in g["nodes"] if n["kind"] in ("account", "sender") and n["mark"] == "me"}, {f["key"] for f in of("leak")}, {}
    for e in g["edges"]:
        for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
            if a in accounts:
                near.setdefault(a, set()).add(b)
    kinds = {n["id"]: n["kind"] for n in g["nodes"]}
    tied = {a for a in accounts if sum(1 for b in near.get(a, ()) if kinds.get(b) not in ("leak", "page")) > 1}
    spilt = {a for a in accounts if near.get(a, set()) & leak_ids}
    group("ties", "Connections", [["Stand-alone accounts", len(accounts - tied - spilt)], ["Connected accounts", len(tied)], ["Connected to leaks", len(spilt)]])

    names, phones = _said(good, t)
    group("found", "Discovered", [["Email(s)", len(of("address"))], ["Username(s)", len(of("username"))], ["Phone number(s)", len(phones)], ["Name(s)", len(names)], ["Infected computer(s)", len(of("stealer"))],
                                  ["Leaked email(s)", len(leaked)], ["Leaked password(s)", len(of("password"))], ["Other page(s) found", sum(1 for f in of("page") if not platforms.profile(f["url"]))],
                                  ["Public Google account(s)", len(of("google"))]])
    st = [b["status"] for b in brokers]
    group("brokers", "Data brokers", [[inc.STATUS[k], st.count(k)] for k in ("", "found", "asked", "public", "none", "removed") if k not in ("asked", "removed") or k in st])
    group("exposed", "What others can find out", [list(x) for x in r["exposed"]])
    group("score", "Privacy Score" + ("" if s["value"] is None else f": {s['value']}/100"), [[x["name"], f"-{x['lost']:g}" if x["lost"] else 0] for x in sorted(s["parts"], key=lambda x: -x["lost"]) if x["done"]])

    on = dossier.on_platforms(good)
    group("where", "Where accounts are", [[k["name"], len(k["platforms"])] for k in on["types"]])
    known, shows = _known(good), {}
    for x in (res.get("accounts") or {}).get("items") or []:
        for a in x.get("accounts", []):
            if a.get("found") is True and "account/" + a["url"] in known:
                name = platforms.which(dossier._site(dossier._host(a["url"])), a["site"])[0]
                if name not in shows.setdefault(x["email"], []):
                    shows[x["email"]].append(name)
    group("emails", "Platforms advertising emails", [list(x) for x in shows.items()])
    group("social", "Social media accounts", [[x["name"], len(x["finds"])] for k in on["types"] if k["name"] == "Social media" for x in k["platforms"]])
    unset = total["accounts_sure"] - total["accounts_active"] - total["accounts_old"]
    group("pulse", "Account pulse", [["Active", total["accounts_active"]], ["Inactive", total["accounts_old"]], *([["Not set yet", unset]] if unset else [])])
    waits, gone = requests(brokers, asks)
    group("requests", "Removal requests", [["Active removal requests", len(waits)], ["Successful removals", len(gone)]])
    return out


def of(d, t=None, g=None):
    """All of it from what is saved, for the PDF: (report, groups, what to do)."""
    t = t or inc.targets()
    r, brokers, asks = dossier.report(d, t), letters.brokers(), letters.asks()
    return (r, make(d, t, g or dossier.graph(d, t), r, score.score(d, t), inc.summary(d["results"], marks=d["marks"], state=d["state"]), inc.given(t), brokers, asks),
            todo.make(d, r["findings"], requests(brokers, asks)[0], newsletters.counts()))
