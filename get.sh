#!/bin/bash
# Installs or updates Incognito on Ubuntu, Debian and Linux Mint with one line:
#   sudo apt install -y curl && curl -fsSL https://raw.githubusercontent.com/planmarks/incognito-digital-footprint-evaluation-tool/main/get.sh | bash
# It downloads the newest release, checks that the download is complete, and starts install.sh from it. Your details stay when you update.
main() {
set -euo pipefail
local AT=planmarks/incognito-digital-footprint-evaluation-tool F=incognito-linux.tar.gz T URL ALL
if [ "$(id -u)" = 0 ]; then echo "Run this from your normal account, without sudo in front of bash. It asks for your password itself."; exit 1; fi
if ! command -v apt-get >/dev/null || [ ! -d /run/systemd/system ]; then echo "This needs Ubuntu, Debian or Linux Mint with systemd."; exit 1; fi
fetch() { curl -fsSL --proto '=https' --retry 2 --connect-timeout 20 "$@"; }

echo "Looking for the newest version"
# the newest full release or, as long as there is none, the newest one for testers
URL="https://github.com/$AT/releases/latest/download"
if ! fetch -o /dev/null "$URL/SHA256SUMS.txt" 2>/dev/null; then
  ALL="$(fetch "https://api.github.com/repos/$AT/releases?per_page=10")" || { echo "GitHub does not answer. Is there an internet connection? Try again later."; exit 1; }
  URL="$(grep -oE "https://github\.com/$AT/releases/download/v[0-9][0-9A-Za-z.-]*/$F" <<< "$ALL" | head -n 1 || true)"
  [ -n "$URL" ] || { echo "There is no release yet. See https://github.com/$AT"; exit 1; }
  URL="${URL%/*}"
fi

T="$(mktemp -d)"
trap "rm -rf '$T'" EXIT
echo "Downloading Incognito"
fetch -o "$T/$F" "$URL/$F" && fetch -o "$T/SHA256SUMS.txt" "$URL/SHA256SUMS.txt" || { echo "The download did not work. Try again later."; exit 1; }
(cd "$T" && grep "  $F\$" SHA256SUMS.txt | sha256sum --check --status) || { echo "The download is not complete. Try again."; exit 1; }
tar -xzf "$T/$F" -C "$T"

echo "Installing it. Ubuntu asks for the password of your computer; it does not show while you type."
sudo bash "$T/incognito/install.sh" < /dev/tty
}
main "$@"  # read to the end first, so half a download does nothing
