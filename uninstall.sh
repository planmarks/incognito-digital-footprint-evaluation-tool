#!/bin/bash
# Removes Incognito from Ubuntu, Debian and Linux Mint, and asks whether your details go too.
#   sudo bash /opt/incognito/uninstall.sh                    asks
#   sudo bash /opt/incognito/uninstall.sh --keep-details     keeps them, for when you install Incognito again
#   sudo bash /opt/incognito/uninstall.sh --delete-details   deletes them
# Local AI on the same computer is not touched, and neither are the system packages that other programs may use.
main() {
set -uo pipefail
cd /
[ "$(id -u)" = 0 ] || { echo "Run: sudo bash /opt/incognito/uninstall.sh"; exit 1; }
local WHAT="${1:-}" SAID U P
local S=/var/lib/incognito
case "$WHAT" in
  --keep-details|--delete-details) ;;
  "")
    echo "This removes Incognito from this computer."
    read -r -p "Remove it? Type yes: " SAID || SAID=
    [ "$SAID" = yes ] || { echo "Nothing was changed."; exit 1; }
    WHAT=--keep-details
    if [ -e "$S" ]; then
      echo "Your details, results and password vault are still in $S. Deleting them cannot be undone."
      read -r -p "Delete them too? Type delete, or press Enter to keep them: " SAID || SAID=
      [ "$SAID" != delete ] || WHAT=--delete-details
    fi ;;
  *) echo "Unknown option: $WHAT"; exit 1 ;;
esac

echo "1. Turning Incognito off"
local ALL="incognito.service incognito-check.service incognito-lan.service incognito-name.service incognito-awake.path incognito-awake.service"
for U in $ALL; do systemctl disable -q --now "$U" 2>/dev/null; done
for U in $ALL; do
  if systemctl is-active -q "$U"; then echo "$U does not stop. Restart the computer and try again."; exit 1; fi
done
systemctl --global disable -q incognito-notify incognito-claude 2>/dev/null
P="${SUDO_USER:-}"
if [ -n "$P" ] && [ "$P" != root ]; then systemctl --user -M "$P@" stop incognito-notify incognito-claude 2>/dev/null; fi

echo "2. Removing the program"
for U in $ALL; do rm -f "/etc/systemd/system/$U"; done
rm -f /etc/systemd/user/incognito-notify.service /etc/systemd/user/incognito-claude.service
systemctl daemon-reload
if [ -n "$P" ] && [ "$P" != root ]; then systemctl --user -M "$P@" daemon-reload 2>/dev/null; fi
rm -rf /opt/incognito /etc/incognito /etc/incognito-notify /run/incognito-awake
# only the line that the installer wrote. In place, so the file keeps its rights
if grep -qxF "127.0.0.91 incognito.local # Incognito" /etc/hosts; then
  SAID="$(grep -vxF "127.0.0.91 incognito.local # Incognito" /etc/hosts)"; printf '%s\n' "$SAID" > /etc/hosts
fi
# the online helper's folder holds GHunt's Google sign-in, which nobody needs any more
rm -rf /var/lib/incognito-check
for U in incognito-check incognito-lan; do id "$U" >/dev/null 2>&1 && userdel "$U"; done

if [ "$WHAT" = --delete-details ]; then
  echo "3. Deleting your details"
  rm -rf "$S"
  if [ -n "$P" ] && [ "$P" != root ]; then runuser -u "$P" -- sh -c 'cd && rm -rf .local/state/incognito-notify' 2>/dev/null; fi  # which notifications you saw
  id incognito >/dev/null 2>&1 && userdel incognito
fi
# the user of the page stays while your details do: another program could otherwise get its number, and with it your files
for U in /opt/incognito /etc/incognito /var/lib/incognito-check $([ "$WHAT" = --delete-details ] && echo "$S"); do
  [ ! -e "$U" ] || { echo "It did not work: $U could not be deleted."; exit 1; }
done
echo
if [ "$WHAT" = --keep-details ] && [ -e "$S" ]; then echo "Incognito is removed. Your details are still in $S, for when you install it again."; else echo "Incognito is removed."; fi
exit 0
}
main "$@"  # read to the end first: the script deletes itself
