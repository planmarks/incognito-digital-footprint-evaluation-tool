"""What to do next, in the dossier's report: a few steps, each about everything it concerns, and not one for each finding.

A step: {key, title, text, rows: [[name, [what it is about], address]], n, done}. dossier.js puts the buttons to it by its key. Steps about
leaks can be ticked off, because nobody else can see that a password was changed. The others go away by themselves.
"""
import time

from . import dossier, files, letters
from . import incognito as inc

# where the mail of the big providers is read. Any other address: you know best where
MAIL = {host: (name, url) for name, url, hosts in (
    ("Gmail", "https://mail.google.com/", "gmail.com googlemail.com"), ("Outlook", "https://outlook.live.com/mail/", "outlook.com hotmail.com live.com msn.com"),
    ("Yahoo", "https://login.yahoo.com/", "yahoo.com ymail.com"), ("iCloud", "https://www.icloud.com/mail", "icloud.com me.com mac.com"), ("AOL", "https://login.aol.com/", "aol.com"),
    ("Proton", "https://account.proton.me/mail", "proton.me protonmail.com pm.me"), ("GMX", "https://www.gmx.com/", "gmx.com"), ("GMX", "https://www.gmx.net/", "gmx.de gmx.net"), ("WEB.DE", "https://web.de/", "web.de"),
    ("Tuta", "https://app.tuta.com/", "tutanota.com tuta.com"), ("Fastmail", "https://app.fastmail.com/", "fastmail.com"), ("Zoho", "https://mail.zoho.com/", "zoho.com"),
    ("Yandex", "https://mail.yandex.com/", "yandex.ru yandex.com ya.ru"), ("Mail.ru", "https://e.mail.ru/", "mail.ru bk.ru list.ru inbox.ru"), ("Rambler", "https://mail.rambler.ru/", "rambler.ru"),
    ("Inbox.lv", "https://www.inbox.lv/", "inbox.lv"), ("Mail.ee", "https://www.mail.ee/", "mail.ee"), ("Online.ee", "https://www.online.ee/", "hot.ee online.ee")) for host in hosts.split()}
TICK = {"emails": ("leak",), "passwords": ("password", "leak", "stealer")}  # steps you tick off, and the findings they are about


def _in(step, f):
    return f["kind"] in TICK[step] and (step == "emails" or f["kind"] != "leak" or bool(dossier.SECRET.search(" ".join(f["data"]))))


def _ticked(ticked, step, f):
    """When you ticked this off: the step, or in the report before 2026-12-28 the finding itself."""
    return ticked.get(f"{step}/{f['key']}") or ticked.get(f["key"]) or 0


def dealt(ticked, f):
    """For the score: is everything ticked off that this finding asks for?"""
    steps = [s for s in TICK if _in(s, f)]
    return bool(ticked.get(f["key"]) or steps and all(_ticked(ticked, s, f) for s in steps))


def done(d, step, yes):
    """Tick a step off, or take that back. It is kept for each finding, so that a new leak opens the step again."""
    fs = [f for f in dossier.findings(d, inc.targets()) if f["mark"] == "me" and _in(step, f)]
    if not fs:
        raise files.Bad("That task is not in the report any more.")
    ticked = d.setdefault("done", {})
    for f in fs:
        if yes:
            ticked.setdefault(f"{step}/{f['key']}", time.time())
        else:
            ticked.pop(f"{step}/{f['key']}", None)
            if old := ticked.pop(f["key"], None):  # that tick was for both steps: the other one keeps it
                ticked.update({f"{s}/{f['key']}": old for s in TICK if s != step and _in(s, f)})


def _n(n, one, many):
    return f"{n:,} {one if n == 1 else many}"


def make(d, good, waits, subs):
    """good: what you marked as correct, waits: requests without an answer yet (summary.requests), subs: newsletters.counts"""
    out, ticked = [], d.get("done") or {}

    def step(key, title, text, rows=(), n=0, at=0):
        out.append({"key": key, "title": title, "text": text, "rows": [[name, list(dict.fromkeys(about)), url] for name, about, url in rows if about], "n": n, "done": at})

    def open_(key):
        """(what is left of this step, when the last of it was ticked off). A step that is ticked off still says what it was about."""
        fs = [f for f in good if _in(key, f)]
        left = [f for f in fs if not _ticked(ticked, key, f)]
        return left or fs, 0 if left or not fs else max(_ticked(ticked, key, f) for f in fs)

    fs, at = open_("emails")
    emails = list(dict.fromkeys(b[6:] for f in fs for b in f["by"] if b.startswith("email:")))
    if emails:
        by = {}
        for e in emails:
            by.setdefault(MAIL.get(e.rsplit("@", 1)[-1].lower(), ("Other mailboxes", "")), []).append(e)
        one = len(emails) == 1
        step("emails", f"Change the password of {'your mailbox' if one else 'your mailboxes'}", f"{'This email is' if one else f'These {len(emails)} emails are'} in {_n(len(fs), 'leak', 'leaks')}. "
             "Whoever gets into a mailbox can reset your other passwords from there. Use a new password that you have nowhere else.",
             [(name, about, url) for (name, url), about in sorted(by.items(), key=lambda x: not x[0][1])], len(fs), at)

    fs, at = open_("passwords")
    if fs:
        of = lambda kind: [f["title"] for f in fs if f["kind"] == kind]  # noqa: E731
        step("passwords", "Change your leaked passwords", "Change them here, and everywhere else you used the same password. With a security key, a stolen password alone is not enough to get in."
             + (" Passwords that a virus copied: change them on another, clean device." if of("stealer") else ""),
             [("From your vault", of("password"), ""), ("Leaks with passwords", of("leak"), ""), ("Infected computers", of("stealer"), "")], len(fs), at)

    have = [b for b in letters.brokers() if b["status"] == "found"]
    if have:
        step("brokers", f"Ask {_n(len(have), 'data broker', 'data brokers')} to delete your data", "You found your details there. They have one month to answer a request.", [("Have your data", [b["name"] for b in have], "")], len(have))

    if left := subs["open"] + subs["unwanted"] + subs["stuck"]:
        parts = [(subs["open"], "not looked at"), (subs["unwanted"], "to unsubscribe from"), (subs["stuck"], "that could not be unsubscribed")]
        step("newsletters", "Go through your newsletters", f"{_n(subs['total'], 'newsletter was', 'newsletters were')} found in your mailboxes. Still open: " + ", ".join(f"{n:,} {what}" for n, what in parts if n) + ".", n=left)

    if waits:
        late, no, due = sum(1 for b in waits if b["late"] and not b.get("refused")), sum(1 for b in waits if b.get("refused")), [b["due"] for b in waits if b["due"] and not b["late"] and not b.get("refused")]
        step("requests", "Follow your removal requests", f"{_n(len(waits), 'request is', 'requests are')} open."
             + (f" {_n(late, 'has', 'have')} not been answered in time: send the next letter." if late else "") + (f" {_n(no, 'was', 'were')} refused: you can complain." if no else "")
             + (f" The next answer is due on {dossier._day(min(due))}." if due else ""), n=len(waits))

    asked = {x.strip() for b in letters.asks() if b["status"] == "asked" and not b.get("engine") and not b.get("copy") and not b.get("leak") for x in (*b["found"].split("\n"), *b["about"].split("\n"))}
    go = {"Old accounts": [], "Unwanted pages": [], "Old pages": []}
    for f in good:
        old, want = d["state"].get(f["key"]) == "old", d["wish"].get(f["key"])
        if (old and want != "ok" or want == "unwanted") and not {f["key"], f["url"]} & asked:
            go["Old accounts" if f["kind"] == "account" else "Unwanted pages" if want else "Old pages"].append(f["title"])
    go = {k: x for k, x in go.items() if x}
    if go:
        what = [_n(len(x), k.lower()[:-1], k.lower()) for k, x in go.items()]
        said = " or ".join(w for w in ("Old", "Unwanted") if any(k.startswith(w) for k in go))
        step("old", f"Have {', '.join(what[:-1])}{' and ' if what[1:] else ''}{what[-1]} deleted", f"You marked them {said}. Your details stay there, and can leak, until they are gone.", [(k, x, "") for k, x in go.items()], sum(map(len, go.values())))
    return out
