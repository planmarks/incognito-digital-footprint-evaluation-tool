#!/bin/bash
# The part of the macOS installer that works without a window: a Python of Incognito's own, then system/macos.py. The app Incognito Setup
# starts it with the rights of the system, and shows what it writes. Without the app, in Terminal:
#   sudo INCOGNITO_ANSWERS='{"password": "ten or more characters"}' bash system/install-mac.sh install "$(id -u)"
#   sudo bash system/install-mac.sh uninstall "$(id -u)"                          keeps your details
#   sudo INCOGNITO_ANSWERS='{"delete": true}' bash system/install-mac.sh uninstall "$(id -u)"
# The app gives two words more: the file with your answers, which is deleted once it is read, and a word that marks its own lines in LOG.
main() {
set -uo pipefail
umask 022
local WHAT="${1:-}" PERSON="${2:-}" FILE="${3:-}" TOKEN="${4:-}" LOG="/Library/Logs/Incognito-Setup.log"
local HERE SAID CODE=1
HERE="$(cd "$(dirname "$0")/.." && pwd -P)"
[ "$(id -u)" = 0 ] || { echo "It did not work: this needs the rights of the system. Start it with sudo."; exit 1; }
if [ -n "$TOKEN" ]; then rm -f "$LOG"; exec > "$LOG" 2>&1 < /dev/null; echo "Begun $TOKEN"; fi
SAID="${INCOGNITO_ANSWERS:-}"
unset INCOGNITO_ANSWERS
if [ -n "$FILE" ]; then SAID="$(head -c 5000 "$FILE")"; rm -f "$FILE"; fi
if [[ ! "$WHAT" =~ ^(install|uninstall)$ || ! "$PERSON" =~ ^[0-9]+$ ]]; then echo "It did not work: say install or uninstall, and the number of your user."
else
  cd /
  work "$WHAT" "$PERSON" "$SAID" "$HERE"
  CODE=$?
fi
if [ -n "$TOKEN" ]; then echo "Ended $CODE $TOKEN"; fi
exit "$CODE"
}

work() {  # in a folder that only the system can open
local WHAT="$1" PERSON="$2" SAID="$3" HERE="$4" D=/opt/incognito T PY UV= CODE
if [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 13 ]; then echo "It did not work: Incognito needs macOS 13 or newer."; return 1; fi
T="$(mktemp -d /private/var/tmp/incognito.XXXXXX)" || return 1
/usr/bin/caffeinate -i -w $$ &
# nothing of your own surroundings: settings there could change where the parts come from
local CLEAN=(/usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME="$T" TMPDIR="$T" LANG=en_US.UTF-8 SSL_CERT_FILE=/etc/ssl/cert.pem
  UV_LINK_MODE=copy UV_NO_CONFIG=1 UV_CACHE_DIR="$T/cache" UV_PYTHON_INSTALL_DIR="$D/python")
if [ "$WHAT" = install ]; then
  echo "1. Getting Python"
  if [ -e "$D" ] && { [ -L "$D" ] || [ "$(stat -f %u "$D")" != 0 ]; }; then echo "It did not work: the folder $D was not made by this installer. Move it away and try again."; rm -rf "$T"; return 1; fi
  mkdir -p "$D" && fetch "$T" || { rm -rf "$T"; return 1; }
  UV="$T/uv"
  PY="$("${CLEAN[@]}" "$UV" python find --managed-python --no-project 3.12 2>/dev/null)"
else
  PY="$D/python3"
  if [ ! -x "$PY" ]; then  # half an installation: what is left is removed with a Python that is fetched for it
    mkdir -p "$D" && fetch "$T" || { rm -rf "$T"; return 1; }
    PY="$("${CLEAN[@]}" "$T/uv" python find --managed-python --no-project 3.12 2>/dev/null)"
  fi
fi
if [ ! -x "$PY" ]; then echo "It did not work: there is no Python for Incognito."; rm -rf "$T"; return 1; fi
"${CLEAN[@]}" INCOGNITO_UV="$UV" INCOGNITO_ANSWERS="$SAID" "$PY" -I -u -X utf8 "$HERE/system/macos.py" "$WHAT" "$PERSON"
CODE=$?
rm -rf "$T"
return "$CODE"
}

fetch() {  # exactly this version of uv, from its own project page. It brings Python and installs the parts
local T="$1" KIND SUM
case "$(uname -m)" in
  arm64) KIND=aarch64-apple-darwin SUM=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
  *) KIND=x86_64-apple-darwin SUM=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45 ;;
esac
curl -fsSL --proto '=https' --retry 2 --connect-timeout 20 -o "$T/uv.tar.gz" "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-$KIND.tar.gz" ||
  { echo "It did not work: the first part could not be downloaded. Is there an internet connection?"; return 1; }
echo "$SUM  $T/uv.tar.gz" | shasum -a 256 -c - >/dev/null 2>&1 || { echo "It did not work: the download of uv is not the expected file. Try again later."; return 1; }
tar -xzf "$T/uv.tar.gz" -C "$T" --strip-components 1 "uv-$KIND/uv" || { echo "It did not work: the download of uv could not be opened."; return 1; }
"${CLEAN[@]}" "$T/uv" python install --quiet --no-bin 3.12 || { echo "It did not work: Python could not be downloaded. Is there an internet connection?"; return 1; }
}
main "$@"
