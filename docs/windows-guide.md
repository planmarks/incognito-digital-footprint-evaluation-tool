# Incognito on Windows

You need Windows 10 or 11 (64-bit), an internet connection and about 10 minutes. You don't need to install anything else first.

**On this page:** [Install](#install) · [Open](#open-it) · [Shut down](#shut-it-down) · [Update](#update) · [Remove](#remove) · [If something goes wrong](#if-something-goes-wrong)

---

## Install

### 1. Download it

Open the [project page](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool), click the green **Code** button, then **Download ZIP**.

### 2. Unzip it

Open your *Downloads* folder, right-click the file you downloaded and choose **Extract All**, then **Extract**. A new folder opens.

> Don't skip this. The installer can't run from inside the ZIP file.

### 3. Start the installer

Open the folder until you see **install-windows** and double-click it. Windows asks up to two questions:

| Windows says | What to press | Why it asks |
|---|---|---|
| "Windows protected your PC" or "Do you want to open this file?" | **More info**, then **Run anyway**. Or **Run** | The installer is free and not signed by a company Windows knows |
| "Do you want to allow this app to make changes?" (it names Windows PowerShell) | **Yes** | It sets up the walls that keep your details on this computer |

If the computer asks for an administrator's password there, somebody with administrator rights has to type it.

### 4. Press Next

<img src="windows-1-welcome.png" width="560" alt="The first page of the installer, with the buttons Cancel and Next">

### 5. Choose a password

<img src="windows-2-password.png" width="560" alt="Two fields for the same password, and the button Install">

You type this password each time you open Incognito. It needs 10 or more characters. A short sentence works well.

If you tried Incognito in another folder before, click **I tried Incognito before, in another folder** and choose that folder. Your details and your old password are then taken over.

### 6. Wait a few minutes

<img src="windows-3-installing.png" width="560" alt="The steps of the installation, with a tick at those that are done">

You can use the computer meanwhile. Leave the window open.

### 7. Press Open Incognito

<img src="windows-4-ready.png" width="560" alt="Incognito is ready, with the button Open Incognito">

Type your password. Then write your name and email in **Settings** and press **New Scan**.

You can delete the ZIP and the folder now. If you took over details from another folder, that folder still holds a copy of them.

---

## Open it

Click **Start**, type **Incognito** and press Enter. It opens in your browser.

Or type **http://incognito.local** in your browser. The address then changes to `localhost:8091`: that is the same page. This works only on the computer where Incognito is installed, and while it runs.

To keep it at hand, right-click it there and choose **Pin to taskbar** or **Pin to Start**.

Incognito starts together with Windows and runs quietly in the background, so closing the browser does not stop a scan.

---

## Shut it down

Press the power button at the top right in Incognito:

<img src="windows-6-shut-down.png" width="640" alt="The bar at the top of Incognito, with the power button marked at the right">

Or click **Start**, type **Shut down Incognito** and press Enter.

Then nothing of Incognito runs any more. Your details stay. A scan that is running is cut off.

To turn it on again, open **Incognito** in the Start menu. It also comes back when you restart the computer.

> The lock next to the power button only signs you out. Scans and notifications go on.

---

## Update

Download the ZIP again, unzip it, and double-click **install-windows** in the new folder. Press **Update**. Your password, details and results stay.

---

## Remove

Open Windows' **Settings → Apps → Installed apps**, find **Incognito**, click the three dots and choose **Uninstall**. (Or start **install-windows** and press **Remove**.)

<img src="windows-5-remove.png" width="560" alt="Remove Incognito, with a box to also delete your details">

Your details stay on the computer unless you tick the box. Deleting them cannot be undone.

---

## If something goes wrong

| Problem | What to do |
|---|---|
| "Incognito is still inside the .zip file" | Unzip it first: [step 2](#2-unzip-it) |
| The installer says something could not be downloaded | Check the internet connection and press **Try again** |
| It says another version is still open | Close the black window of the version you tried before, then press the button again |
| "The walls do not work on this computer" | Another program has taken the place of the Windows firewall, often an antivirus. The message names it. Turn off the firewall in that program (its virus protection can stay on), then press **Try again**. Incognito stays off until your details are safe |
| Installed apps shows "Incognito (installation not finished)" | The installation stopped halfway. Start **install-windows** again to finish it, or uninstall it there |
| The page does not open | Open **Incognito** in the Start menu instead of a bookmark: that turns it on if it is off. If that does not help, restart the computer |
| "The helper for Claude is not running" | Choose **Shut down Incognito** in the Start menu, then open **Incognito** there again |
| The installer says that a scan tool could not be installed | Start **install-windows** again and press **Update** |
| You forgot your password | Right-click Start → *Terminal (Admin)*, run the line below, then start **install-windows** and choose a new one. Your results stay. Or press **Reset Incognito** on the sign-in page: that deletes everything and sets a new password |

```powershell
Remove-Item C:\ProgramData\Incognito\data\auth.json
```

The password vault has its own password. If you forget that one, nobody can open the vault, not even we. **Reset vault** in Settings deletes what is in it, so you can start again with a new vault password.
