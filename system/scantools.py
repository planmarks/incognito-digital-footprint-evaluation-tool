"""The scan programs that the installers of Windows and macOS fetch, each in a folder of its own, so their parts do not clash. uv does the work;
the installer says where it is in INCOGNITO_UV. install.sh does the same on Ubuntu, in its own words."""
import io
import os
import shutil
import subprocess
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
TOOLS = {"sherlock": [["sherlock-project==0.16.2"]], "maigret": [["maigret==0.6.7"]],
         # GHunt without its own list of parts, then our list: the same, but with a newer Pillow that does not need building
         "ghunt": [["--no-deps", "ghunt==2.3.4"], ["-r", str(SOURCE / "system/ghunt-requirements.txt")]],
         "user-scanner": [["user-scanner==1.5.2.8"]], "holehe": [["holehe==1.61"]],
         # exactly this version of theHarvester (4.11.1), from its own project page; it is not on PyPI
         "theHarvester": [["https://github.com/laramies/theHarvester/archive/fd832dee7936458a4f6e2029bf37ba6797228676.tar.gz"]]}
SPIDERFOOT = "0f815a203afebf05c98b605dba5cf0475a0ee5fd"


class Stop(Exception):
    """The installation cannot go on. The text says why."""


def run(*cmd, env=None, fine=(0,), quiet=True, seconds=1800):
    p = subprocess.run([str(c) for c in cmd], capture_output=quiet, text=True, encoding="utf-8", errors="replace", env=env, timeout=seconds, stdin=subprocess.DEVNULL if quiet else None)
    if fine and p.returncode not in fine:
        raise Stop(f"{Path(str(cmd[0])).name} {' '.join(map(str, cmd[1:3]))}: {((p.stderr or '') + (p.stdout or '')).strip()[-600:] or p.returncode}")
    return p


def uv(*args, **env):
    return run(os.environ["INCOGNITO_UV"], "--quiet", *args, env={**os.environ, **env})


def python_of(venv):
    return venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"


def tool(d, name, base):
    """One scan program. -> what went wrong"""
    home = d / "osint" / name
    try:
        if not python_of(home).is_file():
            uv("venv", "--clear", "--python", base, home)
        for parts in TOOLS[name]:
            uv("pip", "install", "--python", python_of(home), *parts)
        return ""
    except (Stop, OSError, subprocess.SubprocessError) as e:
        return str(e)


def spiderfoot(d):
    """SpiderFoot (its master branch of 05/11/2023) does not run on new Pythons, so it gets a Python 3.11 of its own."""
    home = d / "osint/spiderfoot"
    version = home / "version"
    if version.is_file() and version.read_text() == SPIDERFOOT:
        return ""
    try:
        shutil.rmtree(home, ignore_errors=True)
        (home / "app").mkdir(parents=True)
        with urllib.request.urlopen(f"https://codeload.github.com/smicallef/spiderfoot/tar.gz/{SPIDERFOOT}", timeout=120) as r, tarfile.open(fileobj=io.BytesIO(r.read(100_000_000))) as t:
            for m in t.getmembers():
                m.name = m.name.partition("/")[2]
                if m.name:
                    t.extract(m, home / "app", filter="data")
        uv("python", "install", "--no-bin", "3.11")
        uv("venv", "--clear", "--managed-python", "--python", "3.11", home / "venv")
        uv("pip", "install", "--python", python_of(home / "venv"), "-r", SOURCE / "system/spiderfoot-requirements.txt")
        temp = home / "try"
        run(python_of(home / "venv"), home / "app/sf.py", "-V", env={**os.environ, "HOME": str(temp), "SPIDERFOOT_DATA": str(temp), "SPIDERFOOT_CACHE": str(temp / "cache"), "SPIDERFOOT_LOGS": str(temp / "logs")})
        shutil.rmtree(temp, ignore_errors=True)
        version.write_text(SPIDERFOOT)
        return ""
    except (Stop, OSError, tarfile.TarError, subprocess.SubprocessError) as e:
        shutil.rmtree(home, ignore_errors=True)
        return str(e)


def install(d, base, curl):
    """All of them and the list of makers: the long part. base: the Python for them. curl: where the system's own is."""
    names = [*TOOLS, "SpiderFoot"]
    with ThreadPoolExecutor(4) as pool:
        jobs = dict(zip([pool.submit(tool, d, n, base) for n in TOOLS] + [pool.submit(spiderfoot, d)], names))
        for i, j in enumerate(as_completed(jobs), 1):
            print(f"   Tool {i} of {len(jobs)}")
            if why := j.result():
                print(f"   Note: {jobs[j]} could not be installed. Incognito works without it; run the installer again later.\n   {why[-300:]}")
    # work out which Sherlock sites Maigret already covers, so a scan that runs both does not check the same site twice
    try:
        run(python_of(d / "venv"), "-c", "import sys; sys.path.insert(0, sys.argv[1]); from app import toolmap; sys.exit(toolmap.main(sys.argv[2]))", d, d / "osint")
    except Stop:
        print("   Note: could not work out the Sherlock/Maigret overlap; both will run in full.")
    new = d / "oui.new"
    try:  # who makes which network card. The site does not answer Python, but it does answer the system's own curl
        run(curl, "-fsSL", "--max-time", "120", "-o", new, "https://standards-oui.ieee.org/oui/oui.txt")
        if new.read_bytes().count(b"(hex)") > 10_000:
            new.replace(d / "oui.txt")
    except (Stop, OSError, subprocess.SubprocessError):
        pass
    new.unlink(missing_ok=True)
    if not (d / "oui.txt").is_file():
        print("   Note: the list of makers could not be downloaded, so the home network check cannot name the makers of network cards.")
