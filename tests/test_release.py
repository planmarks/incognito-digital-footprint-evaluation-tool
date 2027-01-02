"""The files of a release, and that what installs Incognito on Linux can also be removed again."""
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from app.version import VERSION

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import release  # noqa: E402

GOT = {"app/version.py": b"x = 1\n", "install.sh": b"#!/bin/bash\n", "private/p\u00e4ev.txt": b"\xff\x00"}


def text(name):
    return (HERE / name).read_text(encoding="utf-8")


def test_the_version_is_the_one_of_the_tag(tmp_path):
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
    with pytest.raises(SystemExit, match="app/version.py says"):
        release.main("v0.0.1", tmp_path)


def test_what_is_in_the_downloads():
    with tarfile.open(fileobj=io.BytesIO(release.tarred(GOT))) as t:
        assert {m.name: t.extractfile(m).read() for m in t} == {"incognito/" + n: b for n, b in GOT.items()}
        assert t.getmember("incognito/install.sh").mode == 0o755 and t.getmember("incognito/app/version.py").mode == 0o644
    with zipfile.ZipFile(io.BytesIO(release.packed(GOT))) as z:
        assert {n: z.read(n) for n in z.namelist()} == GOT
    assert release.tarred(GOT) == release.tarred(GOT) and release.packed(GOT) == release.packed(GOT)


def test_all_that_the_installers_need_is_in_it():
    need = {n for n in ("LICENSE", "uninstall.sh", "requirements.txt", "app", "private", "system", "install.sh", "install-windows.cmd")}
    assert {"install-mac.sh", "macos.py", "setup.html", "scantools.py", "incognito.icns"} <= {p.name for p in (HERE / "system").iterdir()}
    assert need <= set(release.PARTS) and all((HERE / p).exists() for p in release.PARTS)
    assert not {"data", "tests", "marketing"} & set(release.PARTS)


@pytest.mark.skipif(os.name != "nt", reason="needs Windows")
def test_the_one_file_for_windows(tmp_path):
    exe = tmp_path / "Incognito-Setup.exe"
    release.setup(GOT, exe)
    assert subprocess.run([exe, "unpack", tmp_path / "a b"], timeout=60).returncode == 0
    assert {p.relative_to(tmp_path / "a b").as_posix(): p.read_bytes() for p in (tmp_path / "a b").rglob("*") if p.is_file()} == GOT
    assert b'level="asInvoker"' in exe.read_bytes()


def test_linux_removes_what_it_installs():
    install, gone = text("install.sh"), text("uninstall.sh")
    units = set(re.findall(r"system/(incognito[\w-]*\.(?:service|path))", install))
    assert len(units) == 8 and all(u in gone for u in units)
    assert units == {p.name for p in (HERE / "system").glob("incognito*") if p.suffix in (".service", ".path")}
    for folder in ("/opt/incognito", "/etc/incognito", "/etc/incognito-notify", "/var/lib/incognito", "/var/lib/incognito-check"):
        assert folder in install and re.search(re.escape(folder) + r"(?![\w-])", gone)
    users = set(re.findall(r"\|\| useradd .* (\S+)$", install, re.M))
    assert users == {"incognito", "incognito-check", "incognito-lan"} and "userdel incognito\n" in gone and "for U in incognito-check incognito-lan;" in gone
    line = re.search(r'echo "([^"]+)" >> /etc/hosts', install)[1]
    assert gone.count(line) == 2


@pytest.mark.skipif(sys.platform != "darwin", reason="needs a Mac")
def test_the_one_file_for_macs(tmp_path):
    dmg, disk = tmp_path / "Incognito-Setup.dmg", tmp_path / "disk"
    release.setup_mac({**GOT, "system/setup.html": (HERE / "system/setup.html").read_bytes()}, dmg)
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", disk, dmg], check=True, capture_output=True)
    try:
        app = disk / "Incognito Setup.app"
        assert (app / "Contents/Resources/incognito/install.sh").read_bytes() == GOT["install.sh"]
        for a in (app, app / "Contents/Resources/Incognito.app"):
            p = subprocess.run(["codesign", "--verify", "--strict", "--verbose=2", a], capture_output=True, text=True)
            assert p.returncode == 0, p.stderr
            kinds = subprocess.run(["lipo", "-archs", a / "Contents/MacOS" / a.stem], check=True, capture_output=True, text=True).stdout
            assert set(kinds.split()) == {"arm64", "x86_64"}
    finally:
        subprocess.run(["hdiutil", "detach", "-force", disk], capture_output=True)


def test_everybody_gives_the_same_line_for_linux():
    line = re.search(r"^#   (sudo apt .+)$", text("get.sh"), re.M)[1]
    assert line in text("README.md") and line in text("docs/release-notes.md")
    for f in ("get.sh", "uninstall.sh"):  # half a download does nothing, and the script may delete itself
        assert re.search(r'^main\(\) \{\n(?s:.+)^\}\nmain "\$@"', text(f), re.M)
    assert release.LINUX in text("get.sh") and release.SUMS in text("get.sh")
    assert all(n in text("docs/release-notes.md") for n in (release.SETUP, release.MAC, release.SUMS))


def test_github_runs_only_exact_versions():
    uses = re.findall(r"uses: (\S+)", text(".github/workflows/release.yml"))
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses)


@pytest.mark.skipif(os.name != "nt", reason="needs Windows")
def test_the_fingerprints(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "files", lambda: GOT)
    release.main("v" + VERSION, tmp_path / "dist")
    lines = dict(reversed(x.split("  ")) for x in (tmp_path / "dist" / release.SUMS).read_text().splitlines())
    assert lines == {n: hashlib.sha256((tmp_path / "dist" / n).read_bytes()).hexdigest() for n in (release.SETUP, release.LINUX)}
