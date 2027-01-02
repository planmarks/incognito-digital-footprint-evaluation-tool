"""The helper that starts your own Claude for Incognito. It runs in your desktop session, because your Claude is signed in there.

It asks this computer's Incognito every few seconds if you pressed one of the Claude buttons. Then it starts the Claude Code that you
installed, unchanged and with your own sign-in, which this program never reads. Claude gets no files, no commands and no web here: only
the few tools of Incognito that belong to the job (app/mcp.py). Only Python's own parts are used.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PORT = os.environ.get("INCOGNITO_PORT") or "8091"
PAGE = f"http://127.0.0.1:{PORT}"
EVERY = 3  # seconds
MOST = 900  # seconds for one round
CHECK = 600  # seconds between looks at the sign-in, once it is fine
WIN, MAC = os.name == "nt", sys.platform == "darwin"
if WIN:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app import win
KEY = Path(os.environ.get("INCOGNITO_NOTIFY_KEY_FILE") or (Path(os.environ.get("ProgramData", "C:/ProgramData"), "Incognito/keys/notify.key") if WIN else "/Library/Application Support/Incognito/keys/notify.key" if MAC else "/etc/incognito-notify/incognito.key"))
QUIET = {"creationflags": 0x08000000} if WIN else {"start_new_session": True}  # no black window; or a group of its own, to stop all of it
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open  # never through a proxy


def ask(path, body, key):
    """The page's answer, or None when it is off."""
    q = urllib.request.Request(PAGE + path, json.dumps(body).encode(), {"x-notify-key": key, "Content-Type": "application/json"})
    try:
        with _open(q, timeout=30) as r:
            d = json.loads(r.read(1_000_000))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def env():
    """Claude's surroundings: yours, without Incognito's own keys, and with the folders where programs of yours usually are."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("INCOGNITO_")}
    home = Path.home()
    more = [home / ".local/bin", home / ".npm-global/bin", home / "bin", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"] if not WIN else [home / ".local/bin", Path(e.get("APPDATA", home)) / "npm"]
    e["PATH"] = os.pathsep.join([e.get("PATH", ""), *map(str, more)])
    # your general notes and memories for Claude have no place in these jobs
    return {**e, "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1"}


def find():
    """Where Claude Code is, or None."""
    p = shutil.which("claude", path=env()["PATH"])
    if p and p.lower().endswith((".cmd", ".ps1", ".bat")):  # installed with npm on Windows: the program itself, so nothing goes through a command line
        real = Path(p).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        return str(real) if real.is_file() else None
    return p


def look():
    """{found, signed_in, version}. It asks Claude Code itself; the sign-in is not read here."""
    exe = find()
    if not exe:
        return {"found": False, "signed_in": False, "version": ""}

    def run(*args):
        try:
            return subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, env=env(), stdin=subprocess.DEVNULL, **QUIET)
        except (OSError, subprocess.SubprocessError):
            return None
    v, a = run("--version"), run("auth", "status")
    return {"found": bool(v and v.returncode == 0), "signed_in": bool(a and a.returncode == 0), "version": (v.stdout.strip() if v else "")[:40]}


def command(exe, job, folder):
    """Claude Code for one round: it answers once and ends, keeps no copy of the talk, and has only the tools of this job."""
    link = {"mcpServers": {"incognito": {"command": re.sub(r"pythonw(?=\.exe$)", "python", sys.executable), "args": ["-I", str(Path(__file__).resolve().with_name("mcp.py"))],
                                         "env": {"INCOGNITO_KEY": job["key"], "INCOGNITO_PORT": PORT}}}}
    f = Path(folder) / "tools.json"  # in a folder that only you can open, and gone after the round
    f.write_text(json.dumps(link), encoding="utf-8")
    return [exe, "-p", "--output-format", "json", "--no-session-persistence", "--model", "sonnet", "--max-turns", "40", "--permission-mode", "dontAsk",
            "--setting-sources", "", "--tools", "", "--strict-mcp-config", "--mcp-config", str(f), "--allowedTools", ",".join("mcp__incognito__" + t for t in job["tools"]),
            "--system-prompt", job["system"]]


def end(p):
    """Stops this Claude and what it started."""
    if WIN:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, **QUIET)
    else:
        import signal
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if p.poll() is None:
        p.kill()


def outcome(code, out, err):
    """(did it end well, what it said if not)"""
    try:
        d = json.loads(out)
        d = next((x for x in reversed(d) if x.get("type") == "result"), {}) if isinstance(d, list) else d
        if d.get("is_error") or code or str(d.get("subtype", "success")) != "success":
            return False, str(d.get("result") or d.get("subtype") or "")[:300]
        return True, ""
    except (ValueError, AttributeError):
        return False, (err.strip() or out.strip())[-300:]


def work(exe, job, said, key, every=EVERY):
    """One round. Meanwhile it asks the page whether you pressed Stop."""
    with tempfile.TemporaryDirectory(prefix="incognito-claude-", ignore_cleanup_errors=True) as folder:
        try:
            p = subprocess.Popen(command(exe, job, folder), cwd=folder, env=env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **QUIET)
        except OSError as e:
            return False, f"It could not be started ({type(e).__name__})."
        got = {}
        t = threading.Thread(target=lambda: got.update(all=p.communicate(job["prompt"].encode())), daemon=True)
        t.start()
        until, silent = time.monotonic() + MOST, 0
        while t.is_alive():
            t.join(every)
            if not t.is_alive():
                break
            r = ask("/api/claude/next", {**said, "running": job["id"]}, key)
            silent = silent + 1 if r is None else 0
            if (r and r["stop"]) or silent > 5 or time.monotonic() > until:
                end(p)
                t.join(10)
                return False, "It took too long." if time.monotonic() > until else "Stopped."
        out, err = (x.decode("utf-8", "replace") for x in got.get("all", (b"", b"")))
        return outcome(p.returncode, out, err)


def main():
    key = os.environ.get("INCOGNITO_NOTIFY_KEY", "")
    if not key:
        try:
            key = KEY.read_text().strip()
        except OSError:
            print("No key for this account; nothing to do.")
            return 0  # another account on this computer
    said, seen = {"found": False, "signed_in": False, "version": ""}, 0.0
    while True:
        r = ask("/api/claude/next", said, key)
        if r and r["on"] and (r["look"] or time.monotonic() - seen > (CHECK if said["signed_in"] else 30) or not seen):
            said, seen = look(), time.monotonic()
            if not r["job"]:
                continue
        if r and r["job"]:
            ok, why = work(find() or "claude", r["job"], said, key)
            ask("/api/claude/done", {"id": r["job"]["id"], "ok": ok, "said": why}, key)
            continue
        if r is None and WIN and win.shut_down():
            return 0  # you turned Incognito off. Opening it in the Start menu starts this again
        time.sleep(EVERY)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
