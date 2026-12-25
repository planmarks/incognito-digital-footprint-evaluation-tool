"""Which passwords in the vault have leaked, and where.

Two ways to know. A password that is itself in the known lists of leaked passwords (the count from Have I Been Pwned) has leaked for
certain. And a leak that held one of your emails together with passwords gave away the password that you used there. No free service
says which password that was, so it is worked out from what you wrote next to it in the vault: websites, apps, emails, usernames.
Nothing goes online here: this only compares what the checks have found already.
"""
import re
import time

from . import platforms

HELD = re.compile(r"\bpasswords?\b(?!\s*hint)|credential", re.I)  # the kinds of data that mean the password itself
ADDRESS = re.compile(r"(?:https?://)?((?:[\w-]+\.)+[a-z]{2,24})(?::\d+)?(?:[/?#].*)?", re.I)


def _word(s):
    return re.sub(r"[\W_]", "", s.lower())


APPS: dict = {}  # "xtwitter" -> {"x.com", "twitter.com"}
for _host, (_name, _) in platforms.SITES.items():
    APPS.setdefault(_word(_name), set()).add(_host)


def read(where, users=(), names=()):
    """What a line of the vault says: "Shop, kim@x.ee, kimo" -> its emails, usernames, websites and other words.
    users: usernames in small letters. names: further words that are known to be a website. placed: it names a website or an app."""
    from .mailbox import EMAIL, same_email, site
    out = {"emails": [], "users": [], "sites": set(), "words": set(), "placed": False}
    for x in re.split(r"[,;\n]+", re.sub(r" \(\d+\)$", "", where)):
        x = x.strip()
        if not x:
            continue
        if EMAIL.fullmatch(x):
            out["emails"].append(same_email(x))
        elif x.lstrip("@").lower() in users:
            out["users"].append(x.lstrip("@").lower())
        elif m := ADDRESS.fullmatch(x):
            out["sites"].add(site(m[1]))
            out["placed"] = True
        elif w := _word(x):
            out["words"].add(w)
            out["sites"] |= APPS.get(w, set())
            out["placed"] |= w in APPS or w in names
    return out


def _here(leak, line):
    """Is this the leak of a website that the line names?"""
    first = {s.split(".")[0] for s in line["sites"]}
    return bool(leak["site"] and (leak["site"] in line["sites"] or leak["site"].split(".")[0] in line["words"]) or leak["word"] in line["words"] or not leak["site"] and leak["word"] in first)


def _older(day, changed):
    """Did the leak happen before you changed the password? Often only its year is known: then the year of the change counts as
    after it, since you change a password because of a leak that you have heard of. The same when nothing is known."""
    return changed and day <= time.strftime("%Y-%m-%d", time.localtime(changed))[:len(day)]


def _known(res, t):
    """(usernames, words that are a website): what the settings and the checks so far know."""
    users = {u.lower() for u in t["usernames"]} | {e.split("@")[0].lower() for e in t["emails"]}
    names = {_word(s["site"]) for p, k in (("usernames", "sites"), ("accounts", "accounts")) for x in (res.get(p) or {}).get("items", []) for s in x.get(k, []) if s.get("found") is True}
    return users, names | {_word(x.get("name") or "") for x in (res.get("mailbox") or {}).get("items", [])}


def _list(names, n=4):
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def leaked(res, marks, t):
    """{line of the vault: {count, sure, say, leaks, emails, users, sites}}, only the leaked ones. sure: False when a password of that
    email leaked and the line does not say which website it is for, so it may be another one."""
    from .mailbox import same_email, site
    lines = (res.get("passwords") or {}).get("items") or []
    if not lines:
        return {}
    users, names = _known(res, t)
    emails, leaks, at = {same_email(e): e for e in t["emails"]}, {}, {}
    for x in (res.get("breaches") or {}).get("items") or []:
        emails.setdefault(same_email(x["email"]), x["email"])
        for b in x.get("breaches", []):
            if marks.get("leak/" + b["name"]) != "not" and HELD.search("; ".join(b.get("data") or [])):
                day = re.match(r"\d{4}(-\d\d(-\d\d)?)?", str(b.get("date") or ""))
                leaks.setdefault(b["name"], {"name": b["name"], "word": _word(b["name"]), "site": site(str(b.get("domain") or "").strip()), "day": day[0] if day else "", "emails": []})["emails"].append(x["email"])
    for x in (res.get("usernames") or {}).get("items") or []:  # the websites where a username has an account
        at[x["username"].lower()] = {site(re.sub(r"^https?://", "", s["url"]).split("/")[0].lower()) for s in x.get("sites", []) if s.get("found") is True and marks.get("account/" + s["url"]) not in ("not", "gone")}
    out = {}
    for x in lines:
        line, sure, maybe = read(x["where"], users, names), [], []
        for k in sorted(leaks.values(), key=lambda k: k["day"], reverse=True):
            if _older(k["day"], x.get("changed")):
                continue
            here, mine = _here(k, line), [e for e in k["emails"] if same_email(e) in line["emails"]]
            if here and (mine or not line["emails"]):
                sure.append((k, mine or k["emails"]))
            elif not here and not line["placed"]:  # only an email or a username: every leak of it counts
                mine += [e for e in k["emails"] if e not in mine and any(e.split("@")[0].lower() == u or k["site"] in at.get(u, ()) for u in line["users"])]
                if mine:
                    maybe.append((k, mine))
        if not (x["count"] > 0 or sure or maybe):
            continue
        say = [f"Seen {x['count']:,} times in leaks"] if x["count"] > 0 else []
        for rows, text in ((sure, "Password of {} leaked at {}"), (maybe, "A password of {} leaked at {}, maybe this one")):
            if rows:
                say.append(text.format(_list(list(dict.fromkeys(e for _, es in rows for e in es))), _list([k["name"] + (f" ({k['day'][:4]})" if k["day"] else "") for k, _ in rows])))
        spelled = {u.lower(): u for u in t["usernames"]}
        out[x["where"]] = {"count": x["count"], "sure": x["count"] > 0 or bool(sure), "say": ". ".join(say), "leaks": [k["name"] for k, _ in sure], "maybe": [k["name"] for k, _ in maybe],
                           "emails": [emails[e] for e in line["emails"] if e in emails], "users": [spelled[u] for u in line["users"] if u in spelled], "sites": sorted(line["sites"])}
    return out


def unchecked(res, t):
    """Emails in the vault that no leak check looks for, because they are not in the settings."""
    from .mailbox import same_email
    have = {same_email(e) for e in t["emails"]} | {same_email(x["email"]) for x in (res.get("breaches") or {}).get("items") or []}
    return sorted({e for x in (res.get("passwords") or {}).get("items") or [] for e in read(x["where"])["emails"] if e not in have})
