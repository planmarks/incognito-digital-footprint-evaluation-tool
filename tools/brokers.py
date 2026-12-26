"""Makes private/brokers.json from the list of the project f-ck_data_brokers (MIT licence):  python tools/brokers.py

It takes only facts (name, website, privacy address, which countries), only for countries whose law our letters quote, and only companies that
are not in our own list. Nothing of it runs in Incognito. Look at what changed before you save it to the project."""
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
REPO = "gary23w/f-ck_data_brokers"
COMMIT = sys.argv[1] if len(sys.argv) > 1 else "7109b860ca7e5f5c6ed2a25b7d83491830804396"
COUNTRIES = {"EE", "LV", "LT", "FI", "SE", "DE", "GB"}  # the regions of our page search where the GDPR, or the UK's copy of it, is the law
KINDS = {"marketing": "Marketing data", "people-search": "People search", "work-contacts": "Work contact data", "advertising": "Advertising data", "risk": "Credit and identity data"}
ADDRESS = re.compile(r"[^@\s<>,;?&]+@[^@\s<>,;?&]+\.[A-Za-z]{2,}")


def read(name):
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{name}", timeout=60) as r:
        return r.read().decode()


def host(u):
    return (urlsplit(u if "//" in u else "//" + u).hostname or "").removeprefix("www.")


def main():
    from private.incognito import BROKERS
    data = "src/fuck_data_brokers/data/"
    more, markets, types, reg = (json.loads(read(data + f + ".json")) for f in ("more_brokers", "batch_markets", "broker_types", "brokers"))
    own, out = {host(b[4]) for b in BROKERS}, []
    rows = markets["providers"]
    for key, p in rows.items() if isinstance(rows, dict) else ((x["key"], x) for x in rows):
        where = sorted(COUNTRIES & {c for s in p["sources"] for c in s.get("markets", [])})
        r = reg["brokers"].get(key) or next((x for x in more["brokers"] if x["name"] == p["name"]), None)
        site = str((r or {}).get("website") or "")
        site = site if "//" in site else "https://" + site
        if not where or not r or key in more["left_out"] or host(site) in own or not host(site):
            continue
        to, form = r.get("email") or "", r.get("rights_url") or ""
        out.append({"id": "m-" + key.removeprefix("more-")[:36], "name": p["name"], "kind": KINDS.get(types["types"].get(key), "Work contact data" if r.get("business") else "Marketing data"), "site": site,
                    "removal": form if form.startswith("https://") else "", "to": to if ADDRESS.fullmatch(to) and not to.startswith("nomail@") else "", "countries": where})
    assert len({x["id"] for x in out}) == len(out) > 50
    head = {"from": f"https://github.com/{REPO}", "commit": COMMIT, "reviewed": markets["reviewed"], "licence": read("LICENSE").strip()}
    text = json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "companies": [\n' + ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in sorted(out, key=lambda x: x["name"].lower())) + "\n ]\n}\n"
    (HERE / "private/brokers.json").write_text(text, encoding="utf-8", newline="\n")
    print(len(out), "companies:", {c: sum(c in x["countries"] for x in out) for c in sorted(COUNTRIES)})


if __name__ == "__main__":
    main()
