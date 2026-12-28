"""Incognito's dossier: every finding of one person in one list, what is connected to what, and a report of what to do.

Everything here is worked out from what the last checks saved. Nothing goes online.
"""
import base64
import io
import re
import time
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit

from . import business as biz
from . import files, household, leaks, letters, log, pdf, platforms
from . import incognito as inc



# ---------- more about the person: used here and never sent to a search engine, except the place of birth, domains and number plates

FIELDS = {"born": "", "birthplace": "", "nationality": "", "national_id": "", "domains": [], "macs": [], "plates": [], "photo": ""}


def details():
    return {**FIELDS, **(inc.load().get("details") or {})}


def _photo(v):
    if not v:
        return ""
    from PIL import Image
    try:
        raw = base64.b64decode(v.removeprefix("data:image/jpeg;base64,"), validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as im:
            if max(im.size) > 1000:
                raise ValueError
            im.load()
    except Exception:
        raise files.Bad("That picture could not be read. Choose a JPG, PNG or WebP photo.")
    return v


def save_details(v):
    out = dict(FIELDS)
    if v.get("born"):
        try:
            if not date(1900, 1, 1) <= date.fromisoformat(v["born"]) <= date.today():
                raise ValueError
        except ValueError:
            raise files.Bad("Check the date of birth.")
        out["born"] = v["born"]
    out["birthplace"], out["nationality"] = biz.line(v.get("birthplace"), 60).replace('"', ""), biz.line(v.get("nationality"), 60)
    out["national_id"] = biz.line(v.get("national_id"), 30)
    if out["national_id"] and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ./-]{3,29}", out["national_id"]):
        raise files.Bad("Check the national ID number.")
    for x in v.get("domains") or []:
        h = re.sub(r"^https?://", "", x.strip().lower()).split("/")[0].removeprefix("www.")
        if h and not re.fullmatch(r"([a-z0-9äöõüšž-]{1,63}\.)+[a-z][a-z0-9-]{1,62}", h):
            raise files.Bad(f"{biz.line(x, 60)} is not a domain. Write it like example.ee.")
        out["domains"] = list(dict.fromkeys([*out["domains"], *([h] if h else [])]))[:20]
    for x in v.get("macs") or []:
        m = re.sub(r"[^0-9A-Fa-f]", "", x).upper()
        if x.strip() and (len(m) != 12 or not re.fullmatch(r"[0-9A-Fa-f:. -]+", x.strip())):
            raise files.Bad(f"{biz.line(x, 60)} is not a MAC address. Write it like 0A:1B:2C:3D:4E:5F.")
        if m:
            out["macs"] = list(dict.fromkeys([*out["macs"], ":".join(m[i:i + 2] for i in range(0, 12, 2))]))[:40]
    for x in v.get("plates") or []:
        p = " ".join(x.upper().split())
        if p and (not re.fullmatch(r"[A-Z0-9ÄÖÕÜ][A-Z0-9ÄÖÕÜ -]{2,11}", p) or not re.search(r"\d", p) or len(re.sub(r"[ -]", "", p)) < 4):
            raise files.Bad(f"{biz.line(x, 30)} is not a number plate. Write it like 123 ABC.")
        p = re.sub(r"^(\d{2,3})[ -]?([A-Z]{3})$", r"\1 \2", p)  # as on Estonian plates
        out["plates"] = list(dict.fromkeys([*out["plates"], *([p] if p else [])]))[:10]
    out["photo"] = _photo(v.get("photo") or "")
    with files._lock:
        d = inc.load()
        d["details"] = out
        inc._save(d)
    return out


# ---------- findings: one flat list. key is what a mark and a task are kept under.

@lru_cache(30_000)
def _host(url):
    try:
        return (urlsplit(url).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


@lru_cache(30_000)
def _site(host):
    """'m.shop.example.ee' -> 'example.ee', to see that a leak and an account are the same company."""
    p = host.lower().split(".")
    return ".".join(p[-3:] if len(p) > 2 and p[-2] in ("co", "com", "org", "net", "gov", "ac") and len(p[-1]) == 2 else p[-2:])


def _key(kind, x):
    return f"{kind}/{x}"


def new(d, t):
    """Usernames and email addresses that are not in the settings but are tied to your accounts: in the mails of an account, or on a
    public profile. You decide which are yours: {key, kind, title, sub, by, links: [[account, its name, why]], mark}."""
    from .mailbox import EMAIL, same_email
    res, marks, out = d["results"], d["marks"], {}
    users, emails = {u.lower(): u for u in t["usernames"]}, {same_email(e): e for e in t["emails"]}

    def add(kind, k, title, by, account, name, why):
        x = out.setdefault(f"{kind}/{k}", {"key": f"{kind}/{k}", "kind": kind, "title": title, "by": [], "links": [], "mark": marks.get(f"{kind}/{k}", "")})
        x["by"] += [b for b in by if b not in x["by"]]
        if [account, name, why] not in x["links"]:
            x["links"].append([account, name, why])
    for x in (res.get("mailbox") or {}).get("items", []):
        key, name = "account/https://" + x["host"], x["name"] or x["host"]
        if marks.get(key) == "not":
            continue
        by = _mail_by(x, users, emails)
        for u in x.get("users", []):
            if u.lower() not in users and "@" not in u:
                add("username", u.lower(), u, by, key, name, "its mail names this username")
        for e in x.get("sent", []):
            if same_email(e) not in emails:
                add("address", same_email(e), e, by, key, name, "its mail went to this address, or names it")
    for x in (res.get("usernames") or {}).get("items", []):
        for s in x.get("sites", []):
            if s.get("found") is True and marks.get("account/" + s["url"]) not in ("not", "gone"):
                for m in EMAIL.finditer(" ".join(str(v) for v in (s.get("info") or {}).values())):
                    e, host = m[0].lower().strip(".-"), _site(_host(s["url"]))
                    if same_email(e) not in emails and _site(e.split("@")[1]) != host:
                        add("address", same_email(e), e, ["user:" + x["username"]], "account/" + s["url"], s["site"], "its public profile shows this address")
    at = {}
    for x in out.values():
        for k, _, _ in x["links"]:
            at.setdefault(k, []).append(x["title"])
    for x in out.values():  # what it was found together with: your own details, and other new ones at the same accounts
        x["with"] = list(dict.fromkeys([b.split(":", 1)[1] for b in x["by"]] + [o for k, _, _ in x["links"] for o in at[k] if o != x["title"]]))[:4]
        x["by"] = x["by"] or ["name:" + t["name"]] * bool(t["name"])
        whys = {}
        for _, name, why in x["links"]:
            whys.setdefault(why, []).append(name)
        x["sub"] = "; ".join(", ".join(n[:5]) + (f" and {len(n) - 5} more" if len(n) > 5 else "") + ": " + why for why, n in whys.items())
    return sorted(out.values(), key=lambda x: (x["kind"], -len(x["links"]), x["title"].lower()))


def _mail_by(x, users, emails):
    """Which of your details the mails of one website name: the email they went to and the username in them."""
    from .mailbox import same_email
    by = ["email:" + e for e in x["emails"]] + ["email:" + emails[same_email(e)] for e in x.get("sent", []) if same_email(e) in emails]
    return list(dict.fromkeys(by + ["user:" + users[u.lower()] for u in x.get("users", []) if u.lower() in users]))


def findings(d, t):
    """Everything the last checks found: {key, kind, title, sub, url, by, mark, ...}. by: which of your details led to it."""
    res, marks, out = d["results"], d["marks"], {}

    def items(p):
        return (res.get(p) or {}).get("items") or []

    def add(kind, k, by, **more):
        key = _key(kind, k)
        x = out.setdefault(key, {"key": key, "kind": kind, "sub": "", "url": "", "by": [], "mark": marks.get(k if kind == "page" else key, ""), **more})
        x["by"] += [b for b in by if b not in x["by"]]
        return x
    for where, x in leaks.leaked(res, marks, t).items():
        add("password", where, ["email:" + e for e in x["emails"]] + ["user:" + u for u in x["users"]], title=where, sub=x["say"], sites=x["sites"],
            links=[["leak/" + n, n, "this leak held the password"] for n in x["leaks"]] + [["leak/" + n, n, "this leak held a password, maybe this one"] for n in x["maybe"]])
    for x in items("breaches"):
        for b in x.get("breaches", []):
            add("leak", b["name"], ["email:" + x["email"]], title=b["name"], sub=", ".join(b.get("data") or []), date=str(b.get("date") or ""),
                data=b.get("data") or [], host=str(b.get("domain") or "").lower())
    for x in items("stealers"):
        for c in x["computers"]:
            add("stealer", "|".join((x["email"], *inc.stealer_key(c))), ["email:" + x["email"]], title=c["computer"] or "Unknown computer", date=c["date"], system=c["system"],
                sub=", ".join(s for s in (f"virus {c['virus']}" if c["virus"] else "", c["system"], f"passwords of about {c['sites'] + c['work']} sites" if c["sites"] + c["work"] else "") if s))
    for x in items("google"):
        if x.get("found"):
            add("google", x["email"], ["email:" + x["email"]], title=x.get("name") or x["email"], sub="Public Google account", url=x.get("maps") or "",
                calendar=bool(x.get("calendar")), reviews=x.get("maps_reviews") or 0, photos=x.get("maps_photos") or 0)
    for x in items("accounts"):
        for a in x.get("accounts", []):
            if a.get("found") is True:
                add("account", a["url"], ["email:" + x["email"]], title=a["site"], url=a["url"], host=_host(a["url"]), info={})
    for x in items("usernames"):
        for s in x.get("sites", []):
            if s.get("found") is True or (s.get("found") is None and marks.get(_key("account", s["url"])) in ("me", "gone")):  # no clear answer, but you looked
                add("account", s["url"], ["user:" + x["username"]], title=s["site"], url=s["url"], host=_host(s["url"]), info=s.get("info") or {}, tags=s.get("tags") or [],
                    sub="; ".join(f"{k}: {v}" for k, v in (s.get("info") or {}).items()))
    from .mailbox import same_email
    users, emails, told = {u.lower(): u for u in t["usernames"]}, {same_email(e): e for e in t["emails"]}, {}
    for x in new(d, t):  # in the dossier once you said it is correct
        if x["mark"] == "me":
            add(x["kind"], x["key"].split("/", 1)[1], x["by"], title=x["title"], sub=x["sub"], links=x["links"])
            for account, _, _ in x["links"]:
                told.setdefault(account, []).append(x["title"])
    for x in items("mailbox"):
        u, by = "https://" + x["host"], _mail_by(x, users, emails)
        if not by:  # the mails went to an address you did not give: do not say it was one of yours
            by = ["name:" + t["name"]] if t["name"] else ["email:" + e for e in t["emails"][:1]]
        if x["sure"] or marks.get("account/" + u):
            f = add("account", u, by, title=x["name"] or x["host"], url=u, host=x["host"], info={}, sub=f"Wrote to you from {x['first'][:4]} to {x['last'][:4]}" + (f"; with {', '.join(told['account/' + u])}" if told.get("account/" + u) else ""))
            f["last"], f["named"], f["mail"] = x["last"], [n.lower() for n in x.get("users", [])], True  # a company that emailed you: its own kind on the map
    ids = _ids(t)
    for x in items("mentions"):
        q = x["query"].lower()
        for y in x.get("results", []):
            m = marks.get(y["url"])
            if m not in ("me", "gone") and (y.get("on") != "yes" or y.get("gone")):
                continue  # not opened, or it does not name you
            also = {a.lower() for a in y.get("also") or []}
            by = [i["id"] for i in ids if i["kind"] != "name" and any(f'"{w}"' in q or w in also for w in (map(str.lower, inc.plate_forms(i["title"])) if i["kind"] == "plate" else [i["title"].lower()]))]
            who = next((i["id"] for i in ids if i["kind"] == "name" and f'"{i["title"].lower()}' in q), "")
            by += [who or "name:" + t["name"]] if who or not by else []
            add("page", y["url"], by, title=y.get("page_title") or y.get("title") or y["url"], sub=y.get("quote") or "", url=y["url"],
                host=_host(y["url"]), date=y.get("date") or "", shows=y.get("shows") or [])
    kept = ["name:" + t["name"]] if t["name"] else (["user:" + u for u in t["usernames"][:1]] or ["email:" + e for e in t["emails"][:1]])
    seen = {inc.spelling(k) for k in out if k.startswith("account/")}
    for key, mk in marks.items():  # an account you marked correct stays, even if a later scan no longer turns it up
        if mk == "me" and key.startswith("account/"):
            url = key.split("/", 1)[1]
            add("account", url, [] if inc.spelling(key) in seen else list(kept), title=_host(url) or url, url=url, host=_host(url), info={})
            seen.add(inc.spelling(key))
    return _once(out, marks, {**d.get("state", {}), **d.get("wish", {})})


def _once(out, marks, told):
    """An account or page that was found under several spellings of its address counts once. It goes by the spelling that you marked, and
    keeps the others in "also". told: the keys you said more about, such as Old or Unwanted."""
    groups, order, now = {}, {k: i for i, k in enumerate(marks)}, {}
    for f in out.values():
        groups.setdefault(inc.spelling(f["key"]) if f["kind"] in ("account", "page") else f["key"], []).append(f)
    rows = []
    for fs in groups.values():
        x = fs[0]
        if len(fs) > 1:
            at = lambda f: order.get(f["key"].removeprefix("page/"), -1)  # noqa: E731
            say = max(fs, key=at)["mark"]  # your newest word counts
            pick = min((f for f in fs if f["mark"] == say), key=lambda f: (f["key"] not in told, at(f)))
            x = {**x, "key": pick["key"], "url": pick["url"], "mark": say, "also": [f["key"] for f in fs if f is not pick]}
            for f in fs:
                now[f["key"]] = pick["key"]
                x["by"] = x["by"] + [b for b in f["by"] if b not in x["by"]]
                for k in ("sub", "date", "last", "mail"):
                    if f.get(k) and not x.get(k):
                        x[k] = f[k]
                for k in ("shows", "tags", "named"):
                    if f.get(k):
                        x[k] = list(dict.fromkeys([*(x.get(k) or []), *f[k]]))
                if f.get("info"):
                    x["info"] = {**f["info"], **(x.get("info") or {})}
        rows.append(x)
    for x in rows:
        if x.get("links"):
            x["links"] = [[now.get(k, k), *more] for k, *more in x["links"]]
    return rows


def on_platforms(fs):
    """The platforms your accounts are on, by type. Also profiles that only turned up as pages that mention you, but not posts and articles.
    False and removed ones do not count, and a profile that was found both ways is there once."""
    rows, same = [], {}
    for f in fs:
        who = platforms.profile(f["url"]) if f["kind"] in ("account", "page") else None
        if who or f["kind"] in ("account", "google"):
            same.setdefault(who or f["key"], []).append(f)
    for found in same.values():
        found.sort(key=lambda f: (f["mark"] != "me", f["mark"] == "", f["kind"] == "page"))  # what you said about one of them counts for all
        by = [b for f in found for b in f["by"]]
        rows.append({**found[0], "by": list(dict.fromkeys(by))})
    return platforms.breakdown([f for f in rows if f["mark"] not in ("not", "gone")], _site)


# what a page can show about you, in the order of the menu. private: how incognito._look calls it, as that says only which kind it was
HOLDS = {"Name": "", "Date of birth": "date of birth", "Home address": "home address", "Phone number": "phone number", "Email": "email", "Username": "", "Website": "", "Number plate": "",
         "National ID number": "national ID number", "Device address (MAC)": "device address (MAC)", "Other words": ""}


@lru_cache(20_000)
def _named(text, words):
    """Which of these names or details are in a short text."""
    from app.pages import named
    return [w for w in words if named(text, [w])]


def _holds(rows, t, s, born):
    """Which of your details are on a page: [[what it is, the detail itself]]. rows: what the checks noted about it. The detail is "" where only
    the kind is known."""
    names, at = tuple(inc.names(t, s)), {w.lower(): ("Other words", w) for w in inc.words(t, s)}
    at.update({x.lower(): (kind, x) for kind, xs in (("Website", t.get("domains", [])), ("Username", t["usernames"]), ("Email", t["emails"]), ("Phone number", t["phones"])) for x in xs})
    at.update({w.lower(): ("Number plate", p) for p in t.get("plates", []) for w in inc.plate_forms(p)})
    own, out = {"date of birth": born, "home address": t["address"]}, []
    for y in rows:
        text = "\n".join(y.get(k) or "" for k in ("title", "page_title", "quote"))
        out += [("Name", n) for n in (y["names"] if "names" in y else _named(text, names)) if n in names]
        out += [at[a.lower()] for a in y.get("also") or [] if a.lower() in at]
        out += [at[w] for w in _named(text.lower(), tuple(w for w, (kind, _) in at.items() if kind != "Other words"))]
        out += [(kind, own.get(said, "")) for kind, said in HOLDS.items() if said in (y.get("shows") or []) and said not in ("", "email", "phone number")]  # those two are in "also", with the detail
    if t["name"] and any(y.get("on") == "yes" for y in rows) and not any(kind in ("Name", "Email", "Phone number", "Username", "Website", "Number plate") for kind, _ in out):
        out.append(("Name", t["name"]))  # it names you, in a part of the page that was not kept
    order = list(HOLDS)
    return [list(x) for x in sorted(dict.fromkeys(out), key=lambda x: (order.index(x[0]), names.index(x[1]) if x[0] == "Name" and x[1] in names else 0))]


def on_pages(d, fs, t):
    """The pages that mention you, by the type of website, in the form of on_platforms. False and removed ones do not count."""
    rows, at, s, born = {}, {}, d["settings"]["pages"], "/".join(reversed(((d.get("details") or {}).get("born") or "").split("-")))
    for y in inc._rows(d["results"].get("mentions")):
        rows.setdefault(y["url"], []).append(y)
    registers = {_site(_host(b["site"])) for b in letters.brokers()} | {"rik.ee"}
    for f in fs:
        if f["kind"] != "page" or f["mark"] in ("not", "gone"):
            continue
        site, mine = _site(f["host"]) or f["url"], [y for k in (f["key"], *f.get("also", [])) for y in rows.get(k.removeprefix("page/"), [])]
        name, kind = platforms.which(site, site)
        if kind == platforms.OTHER:
            kind = "Registers and data brokers" if site in registers else "Podcasts" if any(y.get("where") == "podcast" for y in mine) else kind
        at.setdefault(name, {"name": name, "type": kind, "finds": []})["finds"].append(
            {**{k: f[k] for k in ("key", "url", "mark", "title", "sub", "date")}, "with": [b.split(":", 1)[1] for b in f["by"]], "page": True, "holds": _holds(mine, t, s, born)})
    return platforms.by_type(at)


def _ids(t):
    """Your details, the points everything else hangs from."""
    rows = [("name", n) for n in dict.fromkeys([t["name"], *t.get("names", [])]) if n]
    rows += [("email", e) for e in t["emails"]] + [("user", u) for u in t["usernames"]] + [("phone", p) for p in t["phones"]]
    rows += [("domain", x) for x in t.get("domains", [])] + [("plate", x) for x in t.get("plates", [])]
    return [{"id": f"{k}:{v}", "kind": k, "title": v} for k, v in rows]


def _same(accounts):
    """[(found by username, found by email, sure)] on one website. sure: a mail of the website names that username."""
    sites = {}
    for f in accounts:
        if f["host"]:
            sites.setdefault(_site(f["host"]), []).append(f)
    out = []
    for fs in sites.values():
        for a in fs:
            who = {b[5:].lower() for b in a["by"] if b.startswith("user:")}
            for b in fs:
                if who and "named" not in a and a is not b and ("named" in b or not any(x.startswith("user:") for x in b["by"])):
                    if b.get("named") and not who & set(b["named"]):
                        continue  # its mails name another username
                    out.append((a, b, bool(who & set(b.get("named", [])))))
    return out


CAN_GO = ("account", "google", "page")  # a leak or a leaked password cannot be taken back


def mark(keys, value):
    """correct ("me"), a false hit ("not"), it was correct and has been removed ("gone") or not said yet ("")."""
    if value not in ("", "me", "not", "gone"):
        raise files.Bad("Choose correct, false or removed.")
    if value == "gone" and any(k.split("/", 1)[0] not in CAN_GO for k in keys):
        raise files.Bad("What has leaked cannot be removed again.")
    with files._lock:
        d = inc.load()
        pages = {x["url"] for x in inc._rows(d["results"].get("mentions"))}
        what = {}
        for f in findings(d, inc.targets()):
            what.update({k: {**f, "url": k.split("/", 1)[1]} for k in f.get("also", [])}, **{f["key"]: f})
        known = set(what) | {_key("page", u) for u in pages} | {x["key"] for x in d["removed"].values()} | {k for x in (d["results"].get("mailbox") or {}).get("items", []) for k in ["account/https://" + x["host"]]} | {x["key"] for x in new(d, inc.targets())}
        if not keys or not set(keys) <= known:
            raise files.Bad("That finding is not in the list any more.")
        users = inc.targets()["usernames"]
        for key in keys:
            k = key.removeprefix("page/")  # pages were marked before the others, by their address alone
            for o in inc.others(d, k, users):
                inc.forget(d, o)  # the newest word counts
            for o in [o for o in d["marks"] if o != k and d["marks"][o] != value and key.startswith(("account/", "page/")) and inc.spelling(o) == inc.spelling(key)]:
                inc.forget(d, o)  # the same address, written in another way
            d["marks"].pop(k, None)
            d["back"].pop(k, None)
            if value != "me":
                d["state"].pop(key, None)  # these only make sense while it is marked correct
                d["wish"].pop(key, None)
            was = d["removed"].pop(k, None)
            letters.marked(d, key, (what.get(key) or was or {}).get("url") or (k if key != k else ""), value == "gone")
            if value:
                d["marks"][k] = value
            if value == "gone":
                f = what.get(key) or {}
                d["removed"][k] = was or {"key": key, "kind": key.split("/", 1)[0], "title": f.get("title") or k.removeprefix("account/"),
                                          "url": f.get("url") or (k if key != k else ""), "by": f.get("by") or [], "time": time.time()}
            if value == "not":
                d["added"] = [a for a in d["added"] if a["url"] != k]
        inc._save(d)


def life(keys, value):
    """An account or a page you marked correct: whether it is still reachable ("active"), is gone, locked or out of date ("old") or neither ("")."""
    if value not in ("", "active", "old"):
        raise files.Bad("Choose active or old.")
    if any(not k.startswith(("account/", "page/")) for k in keys):
        raise files.Bad("Only an account or a page can be active or old.")
    with files._lock:
        d = inc.load()
        for key in keys:
            if value and d["marks"].get(key.removeprefix("page/")) == "me":  # only what you said is correct
                d["state"][key] = value
            else:
                d["state"].pop(key, None)
        inc._save(d)


def wish(keys, value):
    """A page you marked correct: whether it may stay ("ok"), has to go ("unwanted") or neither (""). Your assistant writes only about unwanted ones."""
    if value not in ("", "ok", "unwanted"):
        raise files.Bad("Choose acceptable or unwanted.")
    if any(not k.startswith("page/") for k in keys):
        raise files.Bad("Only a page can be acceptable or unwanted.")
    with files._lock:
        d = inc.load()
        for key in keys:
            if value and d["marks"].get(key.removeprefix("page/")) == "me":  # only what you said is correct
                d["wish"][key] = value
            else:
                d["wish"].pop(key, None)
        inc._save(d)


def absent(urls, yes):
    """The big sites that only you can look at: you are not there, so they leave the list, or they come back."""
    with files._lock:
        d = inc.load()
        there = {s["url"] for x in (d["results"].get("usernames") or {}).get("items", []) for s in x.get("by_hand", [])}
        if not set(urls) <= there:
            raise files.Bad("That site is not in the list any more.")
        d["absent"] = {u: t for u, t in d["absent"].items() if u in there and u not in urls}  # nothing stays about a username you removed
        if yes:
            d["absent"].update({u: time.time() for u in urls})
        inc._save(d)
        return list(d["absent"])


def done(key, yes):
    """Something to do, ticked off or not: a step of the report, or a task of the home network."""
    from . import todo
    with files._lock:
        d = inc.load()
        if key in todo.TICK:
            todo.done(d, key, yes)
        elif key in {a["key"] for a in _home(d)}:
            d.setdefault("done", {}).pop(key, None)
            if yes:
                d["done"][key] = time.time()
        else:
            raise files.Bad("That task is not in the report any more.")
        inc._save(d)


def _home(d):
    """The tasks of the home network, for its own card. The home belongs to everyone, so they are only among your own results."""
    ticked = d.get("done") or {}
    return [] if inc._person.get() else sorted(({**a, "done": ticked.get(a["key"], 0)} for a in household.tasks()), key=lambda a: (bool(a["done"]), a["level"]))


# ---------- what is connected to what

def graph(d, t=None):
    """{nodes, edges, more}: the person, their details, the findings, and why two things are connected. A leaked password is there under
    the name it has in the vault, if that ties it to something. hot: what it is used with."""
    t = t or inc.targets()
    all_ = [f for f in findings(d, t) if f["mark"] not in ("not", "gone") and (f["kind"] != "password" or f["by"] or f["links"])]
    order = {"password": 0, "username": 0, "address": 0, "stealer": 0, "google": 0, "leak": 1, "account": 2, "page": 3}
    accounts = {f["key"]: f for f in all_ if f["kind"] == "account"}
    pairs = _same(accounts.values())
    named = {k for f in all_ for k, _, _ in f.get("links", [])} | {f["key"] for p in pairs for f in p[:2]}  # what ties your details together goes first
    all_.sort(key=lambda f: (f["mark"] != "me" and f["key"] not in named, order[f["kind"]]))
    rows, more = all_, 0  # draw everything: nothing you kept is hidden from the map
    ids = {i["id"]: i for i in _ids(t)}
    for f in rows:  # details that were changed since the check still show where a finding came from
        for b in f["by"]:
            ids.setdefault(b, {"id": b, "kind": b.split(":", 1)[0], "title": b.split(":", 1)[1]})
    edges = {}

    def link(a, b, why):
        if a != b and (b, a) not in edges:
            edges.setdefault((a, b), why)
    for i in ids:
        link("me", i, "")
    for f in rows:
        for b in f["by"]:
            link(b, f["key"], "")
    # an email and a username that are the same word are likely known to the same people
    for a in ids.values():
        for b in ids.values():
            if a["kind"] == "email" and b["kind"] == "user" and a["title"].split("@")[0].lower() == b["title"].lower():
                link(a["id"], b["id"], "same name before the @")
            if a["kind"] == "email" and b["kind"] == "domain" and a["title"].split("@")[-1] == b["title"]:
                link(a["id"], b["id"], "address at this domain")
    here = {f["key"] for f in rows}
    for f in rows:
        for account, _, why in f.get("links", []):
            if account in here:
                link(f["key"], account, why)
    for f in rows:
        if f["kind"] == "password":
            for a in accounts.values():
                if a["host"] and _site(a["host"]) in f["sites"]:
                    link(f["key"], a["key"], "the leaked password is for this website")
    # a profile found by username and an account found by email on the same website: then both details lead to the profile
    for a, b, sure in pairs:
        if a["key"] in here and b["key"] in here:
            say = f"{b['title']} also knows this address, and its mail names the username" if sure else f"has an account at {_site(a['host'])} too, maybe this one"
            link(b["key"], a["key"], "same account" if sure else "same website, maybe the same account")
            for e in b["by"]:
                if e.startswith("email:") and e not in a["by"]:
                    link(e, a["key"], say)
            for f in rows:
                if f["kind"] == "address" and any(k == b["key"] for k, _, _ in f["links"]):
                    link(f["key"], a["key"], say)
    # the same company in a leak, an account and a page
    sites = {}
    for f in rows:
        if f.get("host"):
            sites.setdefault(_site(f["host"]), []).append(f)
    for host, fs in sites.items():
        for a in fs:
            for b in fs:
                if (a["kind"], b["kind"]) in (("leak", "account"), ("leak", "page")):
                    link(a["key"], b["key"], f"same site, {host}")
    # what a public profile says: another of your details, or the address of another account
    accounts = [f for f in rows if f["kind"] == "account"]
    at = [(g, u) for g in accounts if "/" in (u := re.sub(r"^https?://(www\.)?", "", g["url"].lower()).rstrip("/"))]
    for f in accounts:
        said = " ".join(str(v) for v in f["info"].values()).lower()
        if not said:
            continue
        for i in ids.values():
            if i["id"] not in f["by"] and len(i["title"]) > 4 and re.search(rf"(?<!\w){re.escape(i['title'].lower())}(?!\w)", said):
                link(i["id"], f["key"], f"the profile at {f['title']} says it")
        for g, u in at if "/" in said else ():
            if g is not f and u in said:
                link(f["key"], g["key"], f"the profile at {f['title']} links to it")
    dev_nodes = _devices(d, link)  # the home network and the MAC addresses in your details
    broker_nodes = _brokers(link)  # data brokers that have your data or that you are waiting on
    st, bad = {**d.get("state", {}), **{k: {"ok": "active", "unwanted": "old"}[v] for k, v in d.get("wish", {}).items()}}, {f["key"] for f in rows if f["kind"] == "password"}
    hot = {x for e in edges for x in e if bad & set(e)} - bad
    nodes = [{"id": "me", "kind": "me", "title": t["name"] or "You", "mark": "me"}, *({**i, "mark": "me", "hot": i["id"] in hot} for i in ids.values()),
             *({"id": f["key"], "kind": "sender" if f.get("mail") else f["kind"], "state": st.get(f["key"], ""), **{k: f.get(k, "") for k in ("title", "sub", "url", "mark", "date", "host")}, "shows": f.get("shows", []), "hot": f["key"] in hot} for f in rows),
             *dev_nodes, *broker_nodes]
    return {"nodes": nodes, "edges": [{"a": a, "b": b, "why": w} for (a, b), w in edges.items()], "more": more}


def _devices(d, link):
    """The devices on the home network, and the MAC addresses in your details, each shown once by its MAC, under a home hub."""
    norm = lambda m: (m or "").strip().lower().replace("-", ":")
    devs = {}
    try:
        from . import household
        for dev in household.rows(household.load()):  # all devices this home network's scan detected
            mac = norm(dev.get("mac"))
            if mac:
                devs.setdefault(mac, {"title": dev.get("label") or mac, "mine": bool(dev.get("known"))})
    except Exception as e:  # the home network is optional, and shared: the dossier still draws without it
        log.problem("dossier devices", e)
    for m in (d.get("details") or {}).get("macs") or []:  # the MAC addresses you listed yourself, in More details
        mac = norm(m)
        if mac:
            devs.setdefault(mac, {"title": m, "mine": True})["mine"] = True
    if not devs:
        return []
    out = [{"id": "home", "kind": "home", "title": "Home network", "mark": "me", "sub": f"{len(devs)} {'device' if len(devs) == 1 else 'devices'}"}]
    link("me", "home", "")
    for mac, info in devs.items():
        out.append({"id": "device:" + mac, "kind": "device", "title": info["title"], "mark": "me", "sub": mac, "mine": info["mine"]})
        link("home", "device:" + mac, "")
    return out


def _brokers(link):
    """Data brokers that have your data ("found") or that you have written to and are waiting on ("asked"), each tied to you."""
    out = []
    for b in inc.brokers():
        if b.get("status") in ("found", "asked"):
            out.append({"id": "broker:" + b["id"], "kind": "broker", "title": b["name"], "mark": "me", "sub": inc.STATUS.get(b["status"], ""), "broker": b["status"]})
            link("me", "broker:" + b["id"], "")
    return out


# ---------- the report: only what you marked as correct

ONE_NAME = {"dates of birth": "date of birth", "phone numbers": "phone number"}  # leaks and pages have different words for the same thing
SECRET = re.compile(r"passw|credential|pin\b|security question|parool", re.I)
MONEY = re.compile(r"card|bank|payment|financ|credit", re.I)
ID = re.compile(r"government|passport|national|social security|licen[cs]e|birth", re.I)


def _day(t):
    return date.fromtimestamp(t).strftime("%d/%m/%Y")


def report(d, t=None):
    """{name, tasks, exposed, findings, unmarked, ...}. tasks: only those of the home network. What to do about the findings is in todo.py."""
    t = t or inc.targets()
    every = findings(d, t)
    good, exposed = [f for f in every if f["mark"] == "me"], {}

    def shown(what, where):
        what = ONE_NAME.get(what.lower(), what)
        rows = exposed.setdefault(what[:1].upper() + what[1:], [])
        if where not in rows:
            rows.append(where)
    for f in good:
        for x in f.get("data", []):
            shown(x, f"{f['title']} leak")
        for x in f.get("shows", []):
            shown(x, f["host"] or f["title"])
        if f["kind"] == "stealer":
            shown("saved passwords and sign-ins", f"computer {f['title']}")
    more = details()
    return {"name": t["name"], "photo": more["photo"], "born": more["born"], "nationality": more["nationality"], "time": time.time(),
            "checked": max((r.get("time", 0) for r in d["results"].values()), default=0), "tasks": _home(d),
            "removed": sorted(d["removed"].values(), key=lambda x: -x["time"]), "exposed": sorted(([k, v] for k, v in exposed.items()), key=lambda x: -len(x[1])), "findings": good,
            "unmarked": sum(1 for f in every if not f["mark"]), "false": sum(1 for f in every if f["mark"] == "not"),
            "hidden": [{k: f[k] for k in ("key", "kind", "title", "url")} for f in every if f["mark"] == "not"]}


KINDS = {"stealer": "Infected computers", "password": "Leaked passwords", "leak": "Leaks", "google": "Google accounts", "username": "Usernames found", "address": "Email addresses found", "account": "Accounts", "page": "Pages"}
ONE = {"stealer": "infected computer", "password": "leaked password", "leak": "leak", "google": "Google account", "username": "username found", "address": "email address found", "account": "account", "page": "page"}


def _short(t, n):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


PAPERS = {"details": "Details", "todo": "To do", "advice": "Recommendations"}  # what can be made as a PDF


def make(d, what="details", advice=()):
    """One part of the report as an A4 PDF for printing: what to do has a box to tick, and addresses are written out as well as linked.
    advice: the Recommendations as the page shows them, [{name, items: [{q, a, do}]}]."""
    from . import summary
    t = inc.targets()
    r, groups, steps = summary.of(d, t)
    p = pdf.Doc(format="A4")
    p.words, p.number = {"page": "Page"}, f"{PAPERS[what]}: {r['name']}"
    pdf.fonts(p)
    p.set_auto_page_break(False)
    p.set_margins(0, 0, 0)
    p.c_margin = 0
    p.set_title(p.number)
    left, width, y = 18, 174, 0.0

    def lines(text, w, style, size):
        p.set_font("main", style, size)
        return p.multi_cell(w, 5, pdf.clean(text), dry_run=True, output="LINES") or [""]

    def room(h):
        nonlocal y
        if y + h > 278:
            p.add_page()
            y = 18

    def text(s, style="", size=10, x=left, w=None, color=pdf.INK, link="", gap=0.0):
        nonlocal y
        h = size * 0.48
        for part in lines(s, w or left + width - x, style, size):
            room(h)
            p.set_font("main", style, size)
            p.set_text_color(*color)
            p.set_xy(x, y)
            p.cell(w or left + width - x, h, part, link=link)
            y += h
        y += gap

    def head(s):
        nonlocal y
        y += 5
        room(24)  # never a heading alone at the bottom
        text(s, "B", 14)
        p.set_draw_color(*pdf.LINE)
        p.line(left, y + 1, left + width, y + 1)
        y += 4

    p.add_page()
    y = 18
    side = 0
    if r["photo"]:
        p.image(io.BytesIO(base64.b64decode(r["photo"].split(",", 1)[1])), x=left + width - 28, y=18, w=28, h=28, keep_aspect_ratio=True)
        side = 34
    text("Digital footprint report: " + PAPERS[what].lower(), "", 11, color=(110, 110, 110), w=width - side)
    text(r["name"] or "No name", "B", 22, w=width - side, gap=1)
    born = "/".join(reversed(r["born"].split("-"))) if r["born"] else ""
    text("   ".join(x for x in (f"Born {born}" if born else "", r["nationality"], f"Report made {_day(r['time'])}",
                                f"Last check {_day(r['checked'])}" if r["checked"] else "") if x), "", 10, w=width - side)
    if side:
        y = max(y, 48)

    def finish():
        for part in advice:
            head(part["name"])
            for x in part["items"]:
                room(min(90, sum(len(lines(s, width - 8, "", 9.5)) for s in (x["a"], *x["do"])) * 4.6 + 8))
                text(x["q"], "B", 10.5)
                text(x["a"], "", 9.5)
                for i, s in enumerate(x["do"], 1):
                    text(f"{i}. {s}", "", 9.5, x=left + 6)
                y_gap(2.5)
        return bytes(p.output())

    def y_gap(h):
        nonlocal y
        y += h
    if what == "advice":
        return finish()
    count = {k: sum(1 for f in r["findings"] if f["kind"] == k) for k in KINDS}
    n = sum(1 for a in steps if not a["done"])
    y += 3
    text(f"{len(r['findings'])} confirmed findings: " + (", ".join(f"{n} {KINDS[k][0].lower() + KINDS[k][1:] if n > 1 else ONE[k]}" for k, n in count.items() if n) or "none") + ("" if what == "details" else f". {n} {'thing' if n == 1 else 'things'} to do."), "B", 10.5)
    text("Only findings marked as correct are in this report." + (f" {r['unmarked']} more are not looked at yet." if r["unmarked"] else ""), "", 9, color=(110, 110, 110))

    if what == "details":
        head("Details")
        for x in groups:
            if not x["rows"] or x["key"] in ("exposed", "where"):  # these two have a part of their own below
                continue
            room(min(60, len(x["rows"]) * 4.7 + 8))
            text(x["title"], "B", 11, gap=0.5)
            for name, v in x["rows"]:
                say = "; ".join(v[:40]) + (f" and {len(v) - 40} more" if len(v) > 40 else "") if isinstance(v, list) else str(v)
                room(4.6)
                top = y
                text(name, "", 9.5, w=64)
                low, y = y, top
                text(say or "–", "", 9.5, x=left + 68, color=(90, 90, 90))
                y = max(y, low)
            y += 3
    if what == "todo":
        head("What to do")
        if not steps:
            text("Nothing to do right now.", "", 10)
        for a in steps:
            rows = [f"{name}: " + ", ".join(about[:15]) + (f" and {len(about) - 15} more" if len(about) > 15 else "") for name, about, _ in a["rows"]] if not a["done"] else []
            room(min(90, sum(len(lines(s, width - 8, "", 9.5)) for s in (a["text"], *rows)) * 4.6 + 4.6 * sum(1 for x in a["rows"] if x[2]) + 9))
            p.set_draw_color(90, 90, 90)
            p.rect(left, y + 0.5, 4, 4)
            if a["done"]:
                p.line(left + 0.8, y + 2.5, left + 1.8, y + 3.7)
                p.line(left + 1.8, y + 3.7, left + 3.4, y + 1.2)
            text(a["title"] + (f"   (done {_day(a['done'])})" if a["done"] else ""), "B", 10.5, x=left + 8)
            if not a["done"]:
                text(a["text"], "", 9.5, x=left + 8, gap=0.6)
            for s, (_, _, url) in zip(rows, a["rows"], strict=False):  # nothing under a step that is done
                text(s, "", 9.5, x=left + 8, color=(90, 90, 90))
                if url:
                    text(url, "", 8.5, x=left + 8, color=(17, 85, 204), link=url)
            y += 3
        return finish()

    if r["exposed"]:
        head("What others can find out")
        for what, where in r["exposed"][:30]:
            text(what, "B", 10)
            text(", ".join(where[:12]) + (f" and {len(where) - 12} more" if len(where) > 12 else ""), "", 9.5, gap=1.5)

    on = on_platforms(r["findings"])
    if on["count"]:
        head(f"Where the accounts are ({on['count']} {'platform' if on['count'] == 1 else 'platforms'})")
        for k in on["types"]:
            text(f"{k['name']} ({len(k['platforms'])})", "B", 10)
            text(", ".join(x["name"] for x in k["platforms"][:60]) + (f" and {len(k['platforms']) - 60} more" if len(k["platforms"]) > 60 else ""), "", 9.5, gap=1.5)

    return finish()


