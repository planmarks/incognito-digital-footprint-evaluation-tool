"""The Privacy Score of one person: 100 when the checks found nothing, less for each thing that they did.

A rule of thumb, not a measurement. Every kind of finding can take only so much, so that one long list does not decide it all. What you
marked False or Removed takes nothing, what is only likely about you takes half, and what you have dealt with in the report takes a quarter.
"""
from . import dossier, leaks, todo
from . import incognito as inc

# kind: (name, the most it can take, the checks it comes from)
PARTS = {"passwords": ("Leaked passwords", 25, ("passwords",)), "stealers": ("Infected computers", 25, ("stealers",)), "breaches": ("Emails in leaks", 20, ("breaches",)),
         "mentions": ("Pages about you", 14, ("mentions",)), "brokers": ("Data brokers", 10, ()), "accounts": ("Accounts others can find", 8, ("usernames", "accounts")),
         "google": ("Public Google accounts", 6, ("google",))}


def _n(n, one, many):
    return f"{n} {one if n == 1 else many}"


def score(d, t):
    """{value, done, checks, parts: [{key, name, max, lost, text, done}]}. value is None before the first check."""
    marks, ticked, can, res = d["marks"], d.get("done") or {}, inc.parts(), d["results"]
    by = {}
    for f in dossier.findings(d, t):
        if f["mark"] not in ("not", "gone"):
            by.setdefault(f["kind"], []).append(f)
    did = lambda key: 0.25 if ticked.get(key) else 1  # noqa: E731
    dealt = lambda f: 0.25 if todo.dealt(ticked, f) else 1  # noqa: E731
    sure = lambda f: 1 if f["mark"] == "me" else 0.5  # noqa: E731
    grave = lambda f: any(x.search(" ".join(f["data"])) for x in (dossier.SECRET, dossier.MONEY, dossier.ID))  # noqa: E731
    pw = [x for w, x in leaks.leaked(res, marks, t).items() if marks.get("password/" + w) != "not"]
    leak, pages, accounts, google = by.get("leak", []), by.get("page", []), by.get("account", []), by.get("google", [])
    firms = [b["status"] for b in inc.brokers()]
    found, asked = firms.count("found"), firms.count("asked")
    lost = {
        "passwords": (sum(12 if x["sure"] else 5 for x in pw), _n(len(pw), "password", "passwords") + " to change"),
        "stealers": (sum(20 * dealt(f) for f in by.get("stealer", [])), _n(len(by.get("stealer", [])), "computer", "computers") + " whose passwords a virus copied"),
        "breaches": (sum((5 if grave(f) else 1.5) * dealt(f) for f in leak), _n(len(leak), "leak", "leaks") + f", {sum(map(grave, leak))} with passwords, cards or ID data"),
        "mentions": (sum((5 if f["shows"] else 0.5) * sure(f) * did(f["key"]) for f in pages), _n(len(pages), "page", "pages") + f", {sum(1 for f in pages if f['shows'])} with private details"),
        "brokers": (found * 2 + asked, f"{found} with your data, {asked} asked to remove it"),
        "accounts": (sum(0.2 * sure(f) for f in accounts), _n(len(accounts), "account", "accounts")),
        "google": (sum(5 * did(f["key"] + "/calendar") if f["calendar"] else 1 for f in google), _n(len(google), "account", "accounts") + (", with a calendar anyone can see" if any(f["calendar"] for f in google) else "")),
    }
    out = []
    for k, (name, most, checks) in PARTS.items():
        if checks and not any(c in can for c in checks):
            continue  # the vault is only yours, and Hudson Rock can be switched off
        done = any(c in res for c in checks) if checks else any(firms)
        n, text = lost[k]
        out.append({"key": k, "name": name, "max": most, "lost": round(min(most, n), 1) if done else 0, "text": text if done else "", "done": done})
    done = sum(x["done"] for x in out)
    less = sum(x["lost"] for x in out)
    return {"value": max(0, min(100 if not less else 99, round(100 - less))) if any(x["done"] and x["key"] != "brokers" for x in out) else None, "done": done, "checks": len(out), "parts": out}
