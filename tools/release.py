"""Makes the files of a release in the folder dist. GitHub runs it (.github/workflows/release.yml); you can too, to compare or to try:

    python tools/release.py            the files for this version
    python tools/release.py v0.9.0     the same, and stops if the program has another version number

Incognito-Setup.exe is only made on Windows. Only files that Git knows go in, never your own data folder."""
import gzip
import hashlib
import io
import os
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
SETUP, LINUX, SUMS = "Incognito-Setup.exe", "incognito-linux.tar.gz", "SHA256SUMS.txt"


def files():
    """{name: what is in it}"""
    names = subprocess.run(["git", "ls-files", "-z", "--", *PARTS], cwd=HERE, capture_output=True, check=True).stdout.decode().split("\0")
    got = {n: (HERE / n).read_bytes() for n in sorted(filter(None, names))}
    if missing := [p for p in PARTS if not any(n == p or n.startswith(p + "/") for n in got)]:
        raise SystemExit(f"Git does not know these: {', '.join(missing)}. Add them first.")
    if bad := [n for n in got if n.endswith((".sh", ".service", ".path")) and b"\r" in got[n]]:
        raise SystemExit(f"Linux cannot read these line endings: {', '.join(bad)}")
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


def main(tag="", dist=HERE / "dist"):
    if tag and tag != "v" + VERSION:
        raise SystemExit(f"The release is {tag}, but app/version.py says {VERSION}.")
    got, dist = files(), Path(dist)
    dist.mkdir(exist_ok=True)
    (dist / LINUX).write_bytes(tarred(got))
    if os.name == "nt":
        setup(got, dist / SETUP)
    made = [dist / n for n in (SETUP, LINUX) if (dist / n).is_file()]
    (dist / SUMS).write_bytes("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in made).encode())
    for f in made:
        print(f"{f.name}: {f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(*sys.argv[1:2])
