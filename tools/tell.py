"""For the steps in .github/workflows: shows the end of some files on the page of the run, where everybody can read it, also without an account.

    python tools/tell.py <title> <file> ...    the end of each file
    python tools/tell.py mac                   what a Mac of GitHub says about things Incognito asks of it. These Macs are new for each run and nobody's"""
import subprocess
import sys
from pathlib import Path

ASK = {"Network": "netstat -rn -f inet | head -12; ifconfig en0; arp -an | head -6", "Wi-Fi": "system_profiler -json SPAirPortDataType | head -c 2500",
       "Packet filter": "sudo pfctl -s info | head -5; sudo pfctl -sr; echo; sudo pfctl -a com.apple/250.Incognito -sr -v",
       "Services": "sw_vers; uptime; for s in page check lan name wall switch; do echo \"$s: $(sudo launchctl print system/global.muru.incognito.$s | grep -E 'state =|last exit|runs =' | tr -s '\\t\\n' ' ')\"; done; "
                   "id -un; launchctl print gui/$(id -u) | grep muru; ls -leO '/Library/Application Support/Incognito' ; sudo ls -le '/Library/Application Support/Incognito/keys'; "
                   "ps -axo user,rss,command | grep '[i]ncognito' | cut -c1-150",
       "Notifications": "perl -e 'alarm 20; exec @ARGV' /Applications/Incognito.app/Contents/MacOS/Incognito notify Test Words; echo \"ended with $?\"",
       "Name": "sudo lsof -nP -iTCP:80 -iTCP:8091 -iTCP:8092 -iTCP:8095 -sTCP:LISTEN; time curl -sS -o /dev/null -w '%{http_code} %{remote_ip}' http://incognito.local/"}


def say(kind, title, text):
    for i in range(0, max(len(text), 1), 3000):  # GitHub cuts longer ones
        part = text[i:i + 3000].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::{kind} title={title}::{part}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["mac"]:
        for name, line in ASK.items():
            try:
                p = subprocess.run(["/bin/bash", "-c", line], capture_output=True, text=True, errors="replace", timeout=90)
                say("notice", name, (p.stdout + p.stderr)[-5900:])
            except subprocess.SubprocessError as e:
                say("notice", name, str(e))
    for f in map(Path, sys.argv[2:]):
        try:
            say("error", f"{sys.argv[1]}: {f.name}", f.read_text(encoding="utf-8", errors="replace")[-5900:])
        except OSError as e:
            print(e)
