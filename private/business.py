"""Your own details: name, emails, usernames, profiles and companies. They sit in one hidden file and are what Incognito checks.

(The name of this file is from Local AI, where companies and invoices are here too. It is kept so fixes fit both projects.)"""
import json
from pathlib import Path

from . import files


def line(v, size=200):
    return " ".join(str(v or "").split())[:size]


def _write(p: Path, text):
    tmp = files._temp(p.parent)
    try:
        with files.open_new(tmp) as f:
            f.write(text.encode())
            f.flush()
            files.os.fsync(f.fileno())
        files.os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)


def _load(p: Path, empty):
    if p.is_symlink():
        raise files.Bad("Links to other places are not used.")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty
    except (OSError, ValueError):
        d = None
    if type(d) is not type(empty):
        raise files.Bad(f"The saved details in {p.parent.name} cannot be read, so nothing was changed.")
    return d


# profiles you can link in Settings. 
SOCIAL = {"facebook": "Facebook", "instagram": "Instagram", "x": "X (Twitter)", "linkedin": "LinkedIn", "tiktok": "TikTok",
          "youtube": "YouTube", "threads": "Threads", "bluesky": "Bluesky", "mastodon": "Mastodon", "reddit": "Reddit",
          "pinterest": "Pinterest", "snapchat": "Snapchat", "telegram": "Telegram", "discord": "Discord", "twitch": "Twitch",
          "github": "GitHub", "gitlab": "GitLab", "stackoverflow": "Stack Overflow", "medium": "Medium", "behance": "Behance",
          "dribbble": "Dribbble", "upwork": "Upwork", "fiverr": "Fiverr", "xing": "XING"}
LISTS = {"other_emails": 20, "other_phones": 20, "usernames": 40, "other_links": 30}  # most entries in each list
LISTS["known"] = 20  # where you worked, projects and schools: words that tell you from others with your name


def _file():
    return files.ROOT / "me" / ".settings.json"


def me():
    d = _load(_file(), {})
    social = d.get("social") if isinstance(d.get("social"), dict) else {}
    out = {**{k: d.get(k, "") for k in ("name", "email", "phone", "address")}, **{k: d.get(k, []) for k in LISTS},
           "social": {k: social.get(k, "") for k in SOCIAL}, "companies": d.get("companies", [])}
    if "known" not in d:  # copied from Local AI, where they come from the CV
        out["known"] = list(dict.fromkeys(filter(None, [x.get("title") if x.get("kind") == "project" else x.get("org") for x in d.get("experience", [])] + [x.get("school") for x in d.get("education", [])])))
    return {**out, "experience": [{"org": x} for x in out["known"]], "education": []}


def save_me(d):
    """Fields that are left out keep their saved value."""
    with files._lock:
        d = {**me(), **d}
        out = {k: line(d.get(k), 300) for k in ("name", "email", "phone", "address")}
        for k, most in LISTS.items():
            out[k] = list(dict.fromkeys(x for x in (line(v, 300) for v in d.get(k) or []) if x))[:most]
        out["social"] = {k: line(d["social"].get(k), 300) for k in SOCIAL if line(d["social"].get(k), 300)}
        cos = []
        for x in d["companies"]:
            if not line(x.get("name")):
                continue
            c = {k: line(x.get(k), 300) for k in ("name", "website", "email")}  # always kept, even when empty
            c.update({k: v for k in ("registration", "vat", "phone", "address", "industry") if (v := line(x.get(k), 300))})  # the rest only when filled in
            cos.append(c)
        out["companies"] = cos[:20]
        _file().parent.mkdir(parents=True, exist_ok=True)
        _write(_file(), json.dumps(out, ensure_ascii=False, indent=1))


def _top():
    return files.ROOT


def companies():
    return {"companies": me()["companies"]}
