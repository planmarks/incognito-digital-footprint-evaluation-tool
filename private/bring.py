"""Copies your Incognito data from Local AI's My Space, once:  python -m private.bring /srv/ai-workspace/knowledge

Only reads there. Copied are your details, results, marks, letters, family, mailbox lists, the password vault (still locked with
its own password) and the names, websites and emails of your companies. Nothing is copied if there are details here already."""
import json
import re
import shutil
import sys
from pathlib import Path

from . import business as biz
from . import files

NAMES = re.compile(r"\.incognito[a-z0-9-]*\.json|\.settings\.json|\.password-vault")


def bring(source):
    me, to = Path(source) / "me", files.ROOT / "me"
    if not me.is_dir():
        raise files.Bad(f"There is no folder {me}.")
    if to.is_dir() and any(NAMES.fullmatch(f.name) for f in to.iterdir()):
        raise files.Bad("Incognito has details of its own already, so nothing was copied.")
    found = [f for f in sorted(me.iterdir()) if NAMES.fullmatch(f.name) and f.is_file() and not f.is_symlink()]
    firms = []
    for f in sorted(Path(source).glob("business/*/.company.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and not f.is_symlink():
            firms.append({k: str(d.get(k) or "") for k in ("name", "website", "email")})
    to.mkdir(parents=True, exist_ok=True)
    for f in found:
        shutil.copyfile(f, to / f.name)
    if firms:
        biz.save_me({"companies": firms})
    return len(found), len(firms)


if __name__ == "__main__":
    try:
        n, firms = bring(sys.argv[1] if len(sys.argv) > 1 else "/srv/ai-workspace/knowledge")
    except files.Bad as e:
        sys.exit(str(e))
    print(f"Copied {n} files and {firms} companies.")
