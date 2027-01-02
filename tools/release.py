"""Makes the files of a release in the folder dist. GitHub runs it (.github/workflows/release.yml); you can too, to compare or to try:

    python tools/release.py            the files for this version
    python tools/release.py v0.9.0     the same, and stops if the program has another version number

Incognito-Setup.exe is only made on Windows, and Incognito-Setup.dmg only on a Mac. Only files that Git knows go in, never your own data folder."""
import gzip
import hashlib
import io
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from app.version import VERSION  # noqa: E402

PARTS = ("app", "private", "system", "install.sh", "uninstall.sh", "install-windows.cmd", "requirements.txt", "start.py", "LICENSE", "README.md")
SETUP, MAC, LINUX, SUMS = "Incognito-Setup.exe", "Incognito-Setup.dmg", "incognito-linux.tar.gz", "SHA256SUMS.txt"
OLDEST = "13.0"  # of macOS
BLOCKED = """If your Mac does not open Incognito Setup

macOS says so about every app whose maker does not pay Apple for a signature. Incognito is free, and not signed yet.

1. Double-click Incognito Setup once. macOS says that it was not opened. Press Done.
2. Open System Settings, then Privacy & Security, and scroll down.
3. Next to \u201cIncognito Setup was blocked\u201d press Open Anyway, and confirm it.

The guide with pictures: https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/blob/main/docs/mac-guide.md
"""


def files():
    """{name: what is in it}"""
    names = subprocess.run(["git", "ls-files", "-z", "--", *PARTS], cwd=HERE, capture_output=True, check=True).stdout.decode().split("\0")
    got = {n: (HERE / n).read_bytes() for n in sorted(filter(None, names))}
    if missing := [p for p in PARTS if not any(n == p or n.startswith(p + "/") for n in got)]:
        raise SystemExit(f"Git does not know these: {', '.join(missing)}. Add them first.")
    if bad := [n for n in got if n.endswith((".sh", ".service", ".path")) and b"\r" in got[n]]:
        raise SystemExit(f"Linux and macOS cannot read these line endings: {', '.join(bad)}")
    return got


def packed(got):
    """For Windows: a .zip. Without dates, so the same files give the same .zip."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in got.items():
            z.writestr(zipfile.ZipInfo(n), b, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def tarred(got):
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as g, tarfile.open(fileobj=g, mode="w", format=tarfile.PAX_FORMAT) as t:
        for n, b in got.items():
            i = tarfile.TarInfo("incognito/" + n)
            i.size, i.mode = len(b), 0o755 if n.endswith(".sh") else 0o644
            t.addfile(i, io.BytesIO(b))
    return out.getvalue()


def setup(got, out):
    """Incognito-Setup.exe, with the .zip inside."""
    net = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319"
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "incognito.zip").write_bytes(packed(got))
        (t / "about.cs").write_text(f"""using System.Reflection;
[assembly: AssemblyTitle("Incognito Setup")]
[assembly: AssemblyProduct("Incognito")]
[assembly: AssemblyCompany("MURU GLOBAL OÜ")]
[assembly: AssemblyCopyright("© 2026 MURU GLOBAL OÜ. AGPL-3.0")]
[assembly: AssemblyVersion("{VERSION}.0")]
[assembly: AssemblyInformationalVersion("{VERSION}")]
""", encoding="utf-8-sig")
        p = subprocess.run([net / "csc.exe", "/nologo", "/target:winexe", "/optimize+", "/warnaserror+", "/codepage:65001", f"/out:{out}", f"/win32icon:{HERE / 'system/incognito.ico'}",
                            f"/win32manifest:{HERE / 'tools/setup.manifest'}", f"/resource:{t / 'incognito.zip'},incognito.zip", "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
                            "/r:System.Windows.Forms.dll", HERE / "tools/setup.cs", t / "about.cs"], capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise SystemExit(p.stdout + p.stderr)


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise SystemExit(f"{cmd[0]}: {p.stdout}{p.stderr}")


def bundle(app, name, called, program, hidden):
    """An app of macOS: a folder with the program, its icon, and what macOS has to know about it."""
    (app / "Contents/MacOS").mkdir(parents=True)
    (app / "Contents/Resources").mkdir(exist_ok=True)
    shutil.copy(program, app / "Contents/MacOS" / name)
    shutil.copyfile(HERE / "system/incognito.icns", app / "Contents/Resources/incognito.icns")
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": name, "CFBundleDisplayName": name, "CFBundleIdentifier": called, "CFBundleExecutable": name, "CFBundleIconFile": "incognito", "CFBundlePackageType": "APPL",
        "CFBundleInfoDictionaryVersion": "6.0", "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION, "LSMinimumSystemVersion": OLDEST, "LSUIElement": hidden,
        "LSApplicationCategoryType": "public.app-category.utilities", "NSHighResolutionCapable": True, "NSHumanReadableCopyright": "© 2026 MURU GLOBAL OÜ. AGPL-3.0"}))


def setup_mac(got, out):
    """Incognito-Setup.dmg: the installer, with the program and the app for Applications inside. For Intel and Apple processors."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for kind in ("arm64", "x86_64"):
            run("swiftc", "-O", "-swift-version", "5", "-target", f"{kind}-apple-macos{OLDEST}", "-o", t / kind, HERE / "tools/mac.swift")
        run("lipo", "-create", "-output", t / "both", t / "arm64", t / "x86_64")
        app = t / "disk/Incognito Setup.app"
        inner = app / "Contents/Resources/Incognito.app"
        for n, b in got.items():
            f = app / "Contents/Resources/incognito" / n
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
        bundle(inner, "Incognito", "global.muru.incognito", t / "both", True)
        bundle(app, "Incognito Setup", "global.muru.incognito.setup", t / "both", False)
        for a in (inner, app):  # "-" is a signature without a name. Macs with an Apple processor start nothing without one
            run("codesign", "--force", "--sign", "-", a)
        (t / "disk/If your Mac does not open it.txt").write_text(BLOCKED, encoding="utf-8")
        run("hdiutil", "create", "-volname", "Incognito", "-srcfolder", t / "disk", "-format", "UDZO", "-fs", "APFS", "-ov", out)  # the older HFS+ changes names with letters such as ä, and breaks the signature


def main(tag="", dist=HERE / "dist"):
    if tag and tag != "v" + VERSION:
        raise SystemExit(f"The release is {tag}, but app/version.py says {VERSION}.")
    got, dist = files(), Path(dist)
    dist.mkdir(exist_ok=True)
    (dist / LINUX).write_bytes(tarred(got))
    if os.name == "nt":
        setup(got, dist / SETUP)
    if sys.platform == "darwin":
        setup_mac(got, dist / MAC)
    made = [dist / n for n in (SETUP, MAC, LINUX) if (dist / n).is_file()]
    (dist / SUMS).write_bytes("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in made).encode())
    for f in made:
        print(f"{f.name}: {f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(*sys.argv[1:2])
