# Incognito on a Mac

> **Not released yet.** The installer for Macs is still being tested, so **Incognito-Setup.dmg** is not on the download page. Until then you can [try Incognito without installing it](../README.md#try-it-without-installing-windows-macos-linux).

You need macOS 13 (Ventura) or newer, an internet connection and about 10 minutes. It works on Macs with an Intel and with an Apple processor. You don't need to install anything else first.

**On this page:** [Install](#install) · [Open](#open-it) · [Shut down](#shut-it-down) · [Update](#update) · [Remove](#remove) · [If something goes wrong](#if-something-goes-wrong)

---

## Install

### 1. Download it

Open the [download page](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/releases) and click **Incognito-Setup.dmg** under the newest version.

### 2. Open it

Open your *Downloads* folder and double-click **Incognito-Setup.dmg**. A window opens. Double-click **Incognito Setup** in it.

### 3. Allow it, once

macOS now says that it did not open Incognito Setup. It says so about every app whose maker does not pay Apple for a signature, and we have not signed it yet.

1. Press **Done**. (Not *Move to Trash*.)
2. Open the Apple menu → **System Settings** → **Privacy & Security**, and scroll down.
3. Next to "Incognito Setup" press **Open Anyway**. The button is there for about an hour after you tried to open the app.
4. Confirm it with **Open Anyway** and the password of your Mac.

### 4. Press Next

<img src="mac-1-welcome.png" width="560" alt="The first page of the installer, with the buttons Cancel and Next">

### 5. Choose a password

<img src="mac-2-password.png" width="560" alt="Two fields for the same password, and the button Install">

You type this password each time you open Incognito. It needs 10 or more characters. A short sentence works well.

If you tried Incognito in another folder before, click **I tried Incognito before, in another folder** and choose that folder. Your details and your old password are then taken over.

### 6. Type the password of your Mac

macOS asks for the name and password of an administrator. That is the password of your Mac, not the new one. Incognito never sees it. It is needed to set up the walls that keep your details on this computer.

### 7. Wait a few minutes

<img src="mac-3-installing.png" width="560" alt="The steps of the installation, with a tick at those that are done">

You can use the Mac meanwhile. Leave the window open. macOS may say that Incognito added background items: that is right.

### 8. Press Open Incognito

<img src="mac-4-ready.png" width="560" alt="Incognito is ready, with the button Open Incognito">

Type your Incognito password. Then write your name and email in **Settings**, open **Scan** and press **Quick Scan**.

You can eject the Incognito disk and delete the downloaded file now. If you took over details from another folder, that folder still holds a copy of them.

---

## Open it

Open **Incognito** in your *Applications* folder, or press Command and Space, type **Incognito** and press Return. It opens in your browser.

Or type **http://incognito.local** in your browser. The address then changes to `localhost:8091`: that is the same page. This works only on the Mac where Incognito is installed, and while it runs.

Incognito starts together with your Mac and runs quietly in the background, so closing the browser does not stop a scan.

---

## Shut it down

Press the power button at the top right in Incognito:

<img src="windows-6-shut-down.png" width="640" alt="The bar at the top of Incognito, with the power button marked at the right">

Then the page, the scans and the home network check stop. Your details stay. A scan that is running is cut off.

To turn it on again, open **Incognito** in your *Applications* folder. It also comes back when you restart the Mac.

> The lock next to the power button only signs you out. Scans and notifications go on.

---

## Update

Download the newest **Incognito-Setup.dmg**, open it like the first time, and press **Update**. Your password, details and results stay.

---

## Remove

Open **Incognito Setup** in *Applications → Utilities* and press **Remove…**

<img src="mac-5-remove.png" width="560" alt="Remove Incognito, with a box to also delete your details">

Your details stay on the Mac unless you tick the box. Deleting them cannot be undone.

> Don't just drag Incognito to the Trash. That removes only the icon, and the services go on.

---

## If something goes wrong

| Problem | What to do |
|---|---|
| There is no *Open Anyway* | Double-click **Incognito Setup** once more, press **Done**, and look again right after that. On a Mac that a company or school manages, it may be switched off |
| The installer says something could not be downloaded | Check the internet connection and press **Try again** |
| It says another version is still open | Close the Terminal window of the version you tried before, then press the button again |
| "The walls do not work on this Mac" | Another program changes the network, often a VPN or a firewall. Turn it off for a moment and press **Try again**. Incognito stays off until your details are safe |
| The page does not open | Open **Incognito** in *Applications* instead of a bookmark: that turns it on if it is off. If that does not help, restart the Mac |
| "The helper for Claude is not running" | Sign out of your Mac and in again |
| No notifications | *System Settings → Notifications → Incognito*: turn them on |
| The installer says that a scan tool could not be installed | Open **Incognito Setup** in *Applications → Utilities* and press **Update** |
| The home network check does not name your Wi-Fi | That is normal. macOS hides the name from programs like this one. The protection of your Wi-Fi is checked, but not whether another network has the same name |
| You forgot your password | Open *Terminal*, run the line below, then open **Incognito Setup** in *Applications → Utilities* and choose a new one. Your results stay. Or press **Reset Incognito** on the sign-in page: that deletes everything and sets a new password |

```bash
sudo rm "/Library/Application Support/Incognito/data/auth.json"
```

The password vault has its own password. If you forget that one, nobody can open the vault, not even we. **Reset vault** in Settings deletes what is in it, so you can start again with a new vault password.

If you ask for help about an installation that stopped, the text in `/Library/Logs/Incognito-Setup.log` helps. Look through it first: it can have the name of your Mac in it.
