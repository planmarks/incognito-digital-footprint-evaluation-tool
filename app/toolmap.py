"""The overlap map: the Sherlock sites that Maigret does not also cover.

Sherlock and Maigret each sweep their own fixed site list, and neither can be told to skip a single site. So that a scan
that runs both does not check the same platform twice, the installer runs this once: it reads each program's own site list
and writes the Sherlock sites whose website Maigret does not have to osint/sherlock_only.json. A scan that runs both then
limits Sherlock with --site to exactly those, and Maigret keeps its broad sweep. If the file is missing, Sherlock runs in full.

Only the standard library is used, so the main program's Python can run it without the programs' own environments.
"""
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit


def _sites(data):
    """A program's site list as {name: entry}; some files wrap it under "sites", some carry a "$schema" string too."""
    if isinstance(data, dict) and isinstance(data.get("sites"), dict):
        data = data["sites"]
    return {k: v for k, v in (data or {}).items() if isinstance(v, dict) and (v.get("urlMain") or v.get("url"))}


def _domain(entry):
    """The website's host, without www, e.g. github.com."""
    url = str(entry.get("urlMain") or entry.get("url") or "")
    try:
        host = urlsplit(url if "//" in url else "//" + url).hostname or ""
    except ValueError:
        host = ""
    return host.lower().removeprefix("www.")


def sherlock_only(sherlock_data, maigret_data):
    """The names of the Sherlock sites whose website no Maigret site shares. Sorted, so the file is stable."""
    maigret_hosts = {d for d in (_domain(v) for v in _sites(maigret_data).values()) if d}
    return sorted(name for name, v in _sites(sherlock_data).items() if _domain(v) and _domain(v) not in maigret_hosts)


def _data_file(osint, tool, tail):
    hits = sorted((Path(osint) / tool).glob("**/" + tail))
    return hits[0] if hits else None


def main(osint):
    osint = Path(osint)
    sf = _data_file(osint, "sherlock", "sherlock_project/resources/data.json")
    mf = _data_file(osint, "maigret", "maigret/resources/data.json")
    if not sf or not mf:
        print("toolmap: Sherlock or Maigret site list not found; both will run in full.")
        return 1
    sdata, mdata = json.loads(sf.read_text(encoding="utf-8")), json.loads(mf.read_text(encoding="utf-8"))
    only = sherlock_only(sdata, mdata)
    (osint / "sherlock_only.json").write_text(json.dumps({"sites": only}), encoding="utf-8")
    print(f"toolmap: of {len(_sites(sdata))} Sherlock sites, {len(only)} are not in Maigret; a scan that runs both checks each site once.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "/opt/incognito/osint"))
