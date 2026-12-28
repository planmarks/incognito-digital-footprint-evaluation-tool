#!/bin/bash
# Installs or updates Incognito on Ubuntu, Debian and Linux Mint. Safe to run again.
#   sudo bash install.sh                   installs or updates
#   sudo bash install.sh --from-local-ai   also copies your Incognito data from Local AI's My Space, once
# It can stand next to Local AI on the same computer: it has its own users, folders, keys and ports (8091, 8092, 8095, and 80 for the name incognito.local if it is free).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

[ "$(id -u)" = 0 ] || { echo "Run: sudo bash install.sh"; exit 1; }
PERSON="${SUDO_USER:-}"
[ -n "$PERSON" ] && [ "$PERSON" != root ] || { echo "Run this with sudo from your normal account."; exit 1; }
BRING=
for a in "$@"; do
  case "$a" in
    --from-local-ai) BRING=1 ;;
    *) echo "Unknown option: $a"; exit 1 ;;
  esac
done
if ! command -v apt-get >/dev/null || [ ! -d /run/systemd/system ]; then
  echo "This installer needs Ubuntu, Debian or Linux Mint with systemd."; exit 1
fi

echo "1. Installing system packages"
apt-get update -q
apt-get install -y -q python3 python3-venv curl git fonts-crosextra-carlito
apt-get install -y -q ieee-data || echo "   Note: ieee-data did not install, so the home network check cannot name the makers of network cards."
apt-get install -y -q libnotify-bin || echo "   Note: libnotify-bin did not install, so there are no desktop notifications."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Python 3.10 or newer is needed."; exit 1; }

echo "2. Creating the users"
# the page: your details and results, no internet
id incognito >/dev/null 2>&1 || useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin incognito
# the online helper: internet, no files. Its own folder keeps GHunt's Google sign-in.
id incognito-check >/dev/null 2>&1 || useradd --system --user-group --home-dir /var/lib/incognito-check --shell /usr/sbin/nologin incognito-check
# the home network check: the home network, no internet and no files
id incognito-lan >/dev/null 2>&1 || useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin incognito-lan

echo "3. Installing the program"
D=/opt/incognito
install -d -m 0755 "$D"
rm -rf "${D:?}/app" "${D:?}/private"
cp -r app private requirements.txt LICENSE "$D/"
install -m 0755 uninstall.sh "$D/uninstall.sh"
[ -x "$D/venv/bin/pip" ] || python3 -m venv "$D/venv"
"$D/venv/bin/pip" install -q --disable-pip-version-check -r "$D/requirements.txt"
# free OSINT programs, each in its own folder so their parts do not clash
osint() {  # folder, then what pip installs
  local t=$1; shift
  [ -x "$D/osint/$t/bin/pip" ] || python3 -m venv "$D/osint/$t"
  "$D/osint/$t/bin/pip" install -q --disable-pip-version-check --no-warn-conflicts "$@"
}
osint sherlock sherlock-project==0.16.2 || echo "   Note: Sherlock could not be installed. Incognito works without it; run this again later."
osint maigret maigret==0.6.7 || echo "   Note: Maigret could not be installed. Incognito works without it; run this again later."
# GHunt without its own list of parts, then our list: the same, but with a newer Pillow that does not need building
{ osint ghunt --no-deps ghunt==2.3.4 && osint ghunt -r system/ghunt-requirements.txt; } ||
  echo "   Note: GHunt could not be installed. Incognito works without it; run this again later."
osint user-scanner user-scanner==1.5.2.8 || echo "   Note: user-scanner could not be installed. Incognito works without it; run this again later."
osint holehe holehe==1.61 || echo "   Note: Holehe could not be installed. Incognito works without it; run this again later."
# work out which Sherlock sites Maigret already covers, so a scan that runs both does not check the same site twice
(cd "$D" && "$D/venv/bin/python" -m app.toolmap "$D/osint") || echo "   Note: could not work out the Sherlock/Maigret overlap; both will run in full."
# exactly this version of theHarvester (4.11.1), from its own project page; it is not on PyPI. It needs Python 3.12 or newer
osint theHarvester "https://github.com/laramies/theHarvester/archive/fd832dee7936458a4f6e2029bf37ba6797228676.tar.gz" ||
  echo "   Note: theHarvester could not be installed. The company check works without it; run this again later."
# SpiderFoot (its master branch of 05/11/2023) does not run on new Pythons, so it gets a Python 3.11 of its own
spiderfoot() {
  local V=0f815a203afebf05c98b605dba5cf0475a0ee5fd-1 F="$D/osint/spiderfoot" T UV
  [ "$(cat "$F/version" 2>/dev/null)" != "$V" ] || return 0
  T="$(mktemp -d)" && rm -rf "$F" && mkdir -p "$F/app" &&
    git init -q "$T/sf" && git -C "$T/sf" fetch -q --depth 1 https://github.com/smicallef/spiderfoot "${V%-1}" && git -C "$T/sf" archive "${V%-1}" | tar -x -C "$F/app" &&
    python3 -m venv "$T/uv" && "$T/uv/bin/pip" install -q --disable-pip-version-check --no-cache-dir uv==0.14.0 || { rm -rf "$T"; return 1; }
  UV="$T/uv/bin/uv --no-config --no-cache --quiet"
  UV_PYTHON_INSTALL_DIR="$F/python" $UV python install --no-bin 3.11 && UV_PYTHON_INSTALL_DIR="$F/python" $UV venv --managed-python --python 3.11 "$F/venv" &&
    $UV pip install --python "$F/venv/bin/python" -r system/spiderfoot-requirements.txt &&
    (cd "$F/app" && HOME="$T" SPIDERFOOT_DATA="$T" SPIDERFOOT_CACHE="$T/cache" SPIDERFOOT_LOGS="$T/logs" "$F/venv/bin/python" sf.py -V >/dev/null) || { rm -rf "$T"; return 1; }
  rm -rf "$T"
  echo "$V" > "$F/version"
}
spiderfoot || { rm -rf "$D/osint/spiderfoot"; echo "   Note: SpiderFoot could not be installed. The company check works without it; run this again later."; }
"$D/venv/bin/python" -m compileall -q "$D/app" "$D/private"
chown -R root:root "$D"
chmod -R u=rwX,go=rX "$D"

echo "4. Your data and the password"
S=/var/lib/incognito
install -d -o incognito -g incognito -m 0700 "$S"
if [ "$BRING" ]; then
  systemctl stop incognito 2>/dev/null || true
  # root reads Local AI's folder and only copies; Local AI keeps everything it has
  (cd "$D" && INCOGNITO_DATA="$S" PYTHONDONTWRITEBYTECODE=1 "$D/venv/bin/python" -m private.bring /srv/ai-workspace/knowledge) || echo "   Nothing was copied from Local AI."
  chown -R -h incognito:incognito "$S"
  chmod -R u=rwX,go= "$S"
fi
if [ ! -f "$S/auth.json" ]; then
  until (cd "$D" && runuser -u incognito -- env INCOGNITO_DATA="$S" "$D/venv/bin/python" -m app.auth Incognito); do echo "Try again."; done
fi

echo "5. Starting the services"
key() {  # a secret that only the two programs that share it can read
  if [ ! -s "$1" ]; then (umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d " \n" > "$1"); fi
}
install -d -o root -g root -m 0700 /etc/incognito
key /etc/incognito/check.key
key /etc/incognito/lan.key
chmod 0600 /etc/incognito/check.key /etc/incognito/lan.key
install -d -o root -g root -m 0755 /etc/incognito-notify
key /etc/incognito-notify/incognito.key
chown "$PERSON:" /etc/incognito-notify/incognito.key
chmod 0400 /etc/incognito-notify/incognito.key
cp system/incognito.service system/incognito-check.service system/incognito-lan.service system/incognito-name.service system/incognito-awake.service system/incognito-awake.path /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q incognito incognito-check incognito-lan incognito-awake.path
systemctl restart incognito incognito-check incognito-lan incognito-awake.path
install -d -m 0755 /etc/systemd/user
install -m 0644 system/incognito-notify.service system/incognito-claude.service /etc/systemd/user/
systemctl --global enable -q incognito-notify incognito-claude
systemctl --user -M "$PERSON@" daemon-reload 2>/dev/null && systemctl --user -M "$PERSON@" restart incognito-notify incognito-claude 2>/dev/null \
  || echo "Desktop notifications and the helper for Claude start the next time you sign in."

for s in incognito:8091 incognito-check:8092 incognito-lan:8095; do
  OK=
  for _ in $(seq 20); do
    curl -s -o /dev/null "http://127.0.0.1:${s#*:}/" && OK=1 && break
    sleep 1
  done
  [ "$OK" ] || { echo "${s%:*} did not start. Send this output:"; journalctl -u "${s%:*}" -n 30 --no-pager; exit 1; }
done

# http://incognito.local on this computer, which hands over to the page. A program that has port 80 already keeps it
if ! grep -qE '^[^#]*[[:space:]]incognito\.local([[:space:]#]|$)' /etc/hosts; then
  { [ -z "$(tail -c1 /etc/hosts)" ] || echo >> /etc/hosts; echo "127.0.0.91 incognito.local # Incognito" >> /etc/hosts; } || true
fi
systemctl enable -q incognito-name || true
systemctl restart incognito-name || true
ADDRESS=http://localhost:8091
for _ in $(seq 10); do
  [ "$(curl -s -m 3 --noproxy '*' -o /dev/null -w '%{redirect_url}' http://incognito.local/)" = "$ADDRESS/" ] && ADDRESS="http://incognito.local or $ADDRESS" && break
  sleep 0.5
done
if [ "$ADDRESS" = http://localhost:8091 ]; then
  systemctl disable -q --now incognito-name || true
  echo "   Note: http://incognito.local does not work here, most likely because another program uses port 80. Incognito opens at $ADDRESS"
fi

# a scan can take hours: can it keep the computer awake? Tried once, the way the page does it
runuser -u incognito -- touch "$S/awake"
for _ in $(seq 10); do [ -e /run/incognito-awake/on ] && break; sleep 1; done
[ -e /run/incognito-awake/on ] || echo "   Note: Incognito cannot keep this computer awake during a long scan. Turn off automatic suspend before one, and send this: $(journalctl -u incognito-awake -n 3 --no-pager -o cat 2>&1)"
rm -f "$S/awake"

echo "6. Checking that your details are closed off"
for u in incognito-check incognito-lan; do
  if systemd-run -q --wait --pipe -p User=$u ls "$S" >/dev/null 2>&1; then
    echo "PROBLEM: $u can see your details. Stopping Incognito."; systemctl disable -q --now incognito; exit 1
  fi
done
net() { systemd-run -q --wait --pipe -p User=incognito "$@" curl -s -m 8 -o /dev/null http://1.1.1.1/ >/dev/null 2>&1; }
if ! net; then
  echo "   Note: there is no internet now, so the internet block could not be checked. Run this again later."
elif net -p IPAddressDeny=any -p IPAddressAllow=127.0.0.1; then
  echo "PROBLEM: the internet block does not work on this computer. Stopping Incognito."; systemctl disable -q --now incognito; exit 1
else
  echo "   Good: the page cannot reach the internet, and the helpers cannot see your details."
fi

echo
echo "Done. Open $ADDRESS on this computer."
