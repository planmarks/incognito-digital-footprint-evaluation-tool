# Incognito

![Incognito: see what the internet knows about you, then take it down](docs/banner.png)

**See where your personal information is exposed online — and take it down.**

Incognito scans the open web for traces of you: leaked passwords, data breaches, accounts tied to your usernames, pages that mention you by name, data brokers selling your details, forgotten sign-ups in your old mailboxes, and weak spots in your home network. It then helps you clean them up with ready-made removal letters and request forms.

Everything runs **on your own computer**. Your name, emails, passwords and results never go to us or to any server we control. [What each check sends, and to whom](#what-is-sent-and-to-whom) is listed below.

> ⚠️ Incognito looks for *your own* information so you can protect it. Please use it only on yourself, your family (with their consent), or people you are authorised to help.

![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey) ![Privacy](https://img.shields.io/badge/data-stays%20local-brightgreen) [![License](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

![The dashboard: leaked passwords, leaked emails, accounts, pages and data brokers, with a Privacy Score at the side](docs/dashboard.png)

<sub>All pictures show sample data of an invented person.</sub>

---

## Why use it

- **Find your digital footprint** — one tool that checks leaks, accounts, public mentions, brokers and more, instead of a dozen separate websites.
- **Know where to start** — a Privacy Score shows what hurts most, and the Dossier turns it into a to-do list with plain-language advice.
- **Actually remove things** — it writes the GDPR letters and search-removal requests for you, marks what you have already sent, and tracks the deadlines.
- **Private by design** — the part of the app that holds your data never goes online. Lookups run in a separate helper, and the full install walls the two off from each other.
- **Free and open** — it uses free services and open-source tools; no subscription.

## What it checks

| Check | What it looks for |
|---|---|
| 🔑 Leaked passwords | Whether your passwords appear in known breaches (only a fingerprint is sent, never the password), or belong to an email or website that leaked together with passwords |
| 📧 Leaked emails | Whether your email addresses show up in data breaches |
| 💻 Infected computers | Whether a password-stealing virus ever captured your logins |
| 👤 Accounts | Profiles tied to your usernames across hundreds of sites |
| 🔎 Pages about you | News, blogs and pages that mention you by name |
| 🗂️ Data brokers | 30 or more companies that sell personal data, depending on your country. One letter asks what they have and tells them to delete it. Companies that copy the business register get an objection instead: hide my profile, ID code and private contacts |
| 📨 Old mailboxes | Sites you once signed up for, found in a copy of your email |
| 📰 Newsletters | Every sender you can unsubscribe from, in one place, and a way to block those that will not let you go |
| 🏠 Home network | Devices, open ports and Wi-Fi safety on your own network (full install) |

You review each result and mark it **Correct**, **False** or **Removed**. What you confirm builds a personal **dossier** — a map of everything tied to you and a printable, prioritised to-do list.

| | |
|---|---|
| ![Review: passwords found in leaks, with buttons to mark each one](docs/results.png)<br>**Review** what each check found | ![Map: emails, usernames, accounts and leaks connected to one person](docs/map.png)<br>**Map** how it all connects |
| ![Vault: every password has a score and a reason](docs/vault.png)<br>**Score** the passwords in your vault | ![Recommendations: short questions and answers](docs/recommendations.png)<br>**Recommendations** that fit your results |

---

## Getting started

New to GitHub? No problem. The installation asks you to choose a password, runs Incognito in the background, also after a restart, and walls its parts off from each other.

### Windows 10 and 11

**1.** Open the **[download page](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/releases)** and click **Incognito-Setup.exe** under the newest version.

**2.** Open the file. If Windows says that it protected your PC, click *More info* → *Run anyway*. When it asks to allow changes, choose *Yes*.

**3.** Follow the window: choose a password, wait a few minutes, press **Open Incognito**.

<img src="docs/windows-1-welcome.png" width="410" alt="The Windows installer: Welcome"> <img src="docs/windows-4-ready.png" width="410" alt="The Windows installer: Incognito is ready">

**📖 [The guide for Windows](docs/windows-guide.md)** shows each step with pictures, and how to open, shut down, update and remove it.

- **Open it:** *Incognito* in the Start menu, or **[http://incognito.local](http://incognito.local)** in your browser.
- **Shut it down:** the power button at the top of Incognito, or *Shut down Incognito* in the Start menu.
- **Update it:** download and open the newest *Incognito-Setup.exe*.
- **Remove it:** Windows' *Settings → Apps → Installed apps*.

It uses the firewall that is built into Windows. If another program takes its place, often an antivirus with a firewall of its own, turn off the firewall in that program; its virus protection can stay on. The installer warns you, checks whether the walls hold, and leaves Incognito off if they don't. While it runs, Incognito tries once an hour whether the page can reach the internet, and tells you if it suddenly can.

### macOS 13 or newer

> **Not released yet.** The installer for Macs is still being tested, so **Incognito-Setup.dmg** is not on the download page. Until then you can [try Incognito without installing it](#try-it-without-installing-windows-macos-linux).

For Macs with an Intel and with an Apple processor.

**1.** Open the **[download page](https://github.com/planmarks/incognito-digital-footprint-evaluation-tool/releases)** and click **Incognito-Setup.dmg** under the newest version.

**2.** Open the file and double-click *Incognito Setup*. macOS says that it was not opened, because we have not signed it yet: press *Done*.

**3.** Open *System Settings → Privacy & Security*, scroll down, press *Open Anyway*, and follow the window.

<img src="docs/mac-1-welcome.png" width="410" alt="The Mac installer: Welcome"> <img src="docs/mac-4-ready.png" width="410" alt="The Mac installer: Incognito is ready">

**📖 [The guide for Macs](docs/mac-guide.md)** shows each step, and how to open, shut down, update and remove it.

- **Open it:** *Incognito* in Applications, or **[http://incognito.local](http://incognito.local)** in your browser.
- **Shut it down:** the power button at the top of Incognito.
- **Update it:** download and open the newest *Incognito-Setup.dmg*.
- **Remove it:** *Incognito Setup* in *Applications → Utilities*.

It uses the sandbox and the packet filter that are built into macOS. The installer checks whether the walls hold, and leaves Incognito off if they don't.

### Ubuntu, Debian or Linux Mint

Open the terminal, paste this line and press Enter:

```bash
sudo apt install -y curl && curl -fsSL https://raw.githubusercontent.com/planmarks/incognito-digital-footprint-evaluation-tool/main/get.sh | bash
```

It asks for the password of your computer, and then for a new password for Incognito. Both stay invisible while you type. After some minutes, open **[http://incognito.local](http://incognito.local)** or [http://localhost:8091](http://localhost:8091).

- **Update it:** paste the same line again.
- **Remove it:** `sudo bash /opt/incognito/uninstall.sh`. It asks whether your details go too.

<details>
<summary>From the code, or with your data from Local AI</summary>

Inside the project folder, this installs or updates Incognito:

```bash
sudo bash install.sh
```

Already use **Local AI**? Copy your existing Incognito data across once with:

```bash
sudo bash install.sh --from-local-ai
```

</details>

### Try it without installing (Windows, macOS, Linux)

To look around first. You'll need **[Python 3.10 or newer](https://www.python.org/downloads/)** installed.

**1. Get the code.** Click the green **Code** button at the top of this page → **Download ZIP**, then unzip it. (Or, if you have Git: `git clone https://github.com/planmarks/incognito-digital-footprint-evaluation-tool.git`.)

**2. Open a terminal** in the unzipped folder:
- **Windows** — open the folder, type `cmd` in the address bar, and press Enter.
- **macOS / Linux** — right-click the folder and choose "Open Terminal here", or `cd` into it.

**3. Set it up and start it.** Copy these lines into the terminal one at a time, and wait for each to finish.

On **Windows**:

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python start.py
```

On **macOS / Linux**:

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python start.py
```

**4. Open [http://localhost:8091](http://localhost:8091)** in your browser and choose a password. That's it.

Your data is saved in a `data` folder here (Git ignores it). This mode is great for trying Incognito, but the deep-scan tools, the home-network check and the walls between the parts of the app aren't included — for the full experience, install it as shown above.

#### GHunt sign-in (optional)

GHunt shows what a Google account makes public. It needs a Google sign-in of its own; use a spare account, not your main one.

Open **Settings → Scans → Google accounts (GHunt)** and press **Sign in to Google**. The window shows the steps: sign in on Google's page, copy one code from your browser, and paste it. No terminal is needed. **Sign out** there deletes the key from this computer.

---

## Using it

When you first open Incognito, a short **guided setup** helps you fill in the basics (name, emails, usernames) and starts your first scan while showing you around.

- **Quick Scan** — passwords, leaks, infected computers and a fast username check. About two minutes.
- **Deep Scan** — every check with every tool, to its full extent. Can take hours.
- **Stop** ends a running scan at any time; whatever was found is kept.

Many sites answer "yes, this account exists" to any username. So Sherlock and Maigret ask the sites that found an account once more, for a made-up name that nobody has, and Incognito opens each account that is left. If the page says that there is no account, or the site gives the same answer for every name, it is left out. A site that refuses, asks if you are a robot or does not answer stays in the results. What you marked is never left out, and under each username you can see the list of what was. Some sites, such as Scribd and Reddit, show a robot check to every program, so no tool can tell there: open those yourself.

A scan keeps running even if you close the browser. A long Deep Scan (many usernames, or Maigret set to all 10,000+ sites in Settings) is meant to run overnight: it saves each username and email as it finishes, so Stopping it — or a crash or power cut — keeps what is done and picks up the rest on the next scan. With all 10,000+ sites, the 500 most popular ones are searched first for every username, and then all the others. If the internet goes away, the scan waits (up to 12 hours), looks every few seconds if it is back, and goes on where it was; to see that, it looks up a made-up name at example.com and wikipedia.org and opens a connection to Wikipedia or GitHub. If a program fails for one username, that username gets a second try at the end. Maigret leaves out sites that gave no answer at all in three searches in a row, and tries them again after two weeks. While a scan runs, Incognito keeps the computer from going to sleep on its own; closing the lid of a laptop still can. If that does not work on your computer, the installer and **Settings → System** say so: then turn off automatic sleep before an overnight scan.

If a paid search service runs out of credits or refuses to search, the next one you have a key for takes over, then DuckDuckGo. The results say so.

The pages are simple:

| Page | What's there |
|---|---|
| **Dashboard** | The headline numbers, your network, and statistics |
| **Scan** | Run scans, watch them live, and review every result |
| **Extra tools** | Home network, business domains, data brokers, search removal, removal letters |
| **Dossier** | Your map, the platforms you're on, the pages that mention you, a printable report, and recommendations |
| **Settings** | What to look for, the password vault with a score for each password, family members, scan options, your AI assistant, and logs |

**Privacy Score** — on wide screens the sidebar shows a score from 0 to 100 for the person whose results you are looking at. Click it to see what lowers it most and go straight there. It is a rule of thumb, not a measurement.

**Password scores** — each password in the vault gets a score with a short reason: leaked, used more than once, too short, or too common. The scores are worked out on the page and never saved.

**Fix Security** — when a password has leaked, this button lists what to do: change it, turn on two-step sign-in, and use a security key. The key it suggests is 2FAK, which is made by us (Muru Global). Any FIDO2 key does the job.

**Pages** — a tab in the Dossier with every page that mentions you and what was found on it: names, phone numbers, emails, your date of birth and more. Show only the pages with one kind of detail, or with one certain phone number or email, and save the list for a spreadsheet. Mark a page that is yours **Acceptable** when it may stay, or **Unwanted** when it has to go. Your AI assistant asks only the websites of unwanted pages to remove them.

**Recommendations** — a tab in the Dossier with short answers and steps on passwords, leaks, scams, phones and family. Questions that fit your own results come first.

**AI assistant** — if you already use an AI assistant that supports MCP, it can do some of the slow work. See [Connecting your AI assistant](#connecting-your-ai-assistant).

**Logs** — when something does not work, look in Settings. **System** shows scans, programs and problems, and which tools are installed. **Requests** shows every request the online helper made and how the website answered (status, size and time, never the content). Tools such as Sherlock make their own requests, so they appear in System as one line each; for Maigret it also says how many sites answered, refused or timed out. During a long scan, System notes every 5 minutes how far it is and how much memory is in use, and afterwards why it ended. Lines are kept for 14 days, on your computer only.

You can export both logs to send to somebody who helps you. Names, emails, phone numbers, usernames and other details from Settings are replaced before anything is saved, and passwords and keys are never noted. An export does name websites where something was found, so read it before you send it.

### Claude buttons inside Incognito

Optional, and off until you switch it on in **Scan → Advanced**. Four cards then get a button that starts your own Claude:

| Button | Claude | You still |
|---|---|---|
| **Find usernames with Claude** | Reads the saved mails about your accounts and lists the usernames in them | Mark each one Correct or False |
| **Judge these pages with Claude** | Suggests which found pages are about you, and why | Accept or refuse each suggestion |
| **Prepare letters with Claude** | Picks the right removal letter and fills it in | Read it and send it yourself |
| **Write mails with Claude** | Writes to newsletters where unsubscribing did not work, in their language | Read each mail and send it from your own mail app |

You need [Claude Code](https://code.claude.com/docs/en/setup) on the same computer; the Claude app alone is not enough. Install it, type `claude` in a terminal once, and sign in with your own account. Incognito starts that program unchanged and never sees your sign-in. Use counts towards your Claude plan. For these jobs Claude gets no files, no commands and no web, only the few tools of Incognito that the job needs.

### Connecting your AI assistant

This is off until you turn it on, and Incognito works fully without it. In **Settings → Assistant**, tick what it may help with and press **Connect**. Then copy the text shown into your assistant's MCP settings (in Claude Desktop: *Settings → Developer → Edit Config*) and restart it. The assistant must run on the same computer as Incognito.

| It can | You still |
|---|---|
| **Pages about you**: search with extra words, read the pages found, and suggest which are about you and why | Accept or refuse each suggestion |
| **Removal letters**: pick the right letter and fill it in | Read it and send it yourself |
| **Newsletters**: open a sender's page and unsubscribe there when the automatic request did not work. It needs a browser of its own | Tag the sender Unwanted first, and try the pages it could not manage |
| **Mails to newsletters**: write to unwanted senders from your own mailbox and ask them to stop, also where unsubscribing did not work | Connect your mailbox in the assistant first. Read and send the drafts, or tell it to send |
| **Data brokers**: look you up in their own search, put your letters in your mailbox as drafts, and read what they answered. It needs a browser of its own and your mailbox | Confirm where you are listed, send the drafts, and decide what each answer means |
| **Removal mails**: write removal requests in your own mailbox to websites with pages about you, platforms with old accounts, data brokers without a known address and the Internet Archive, and remind those who did not answer | Mark the pages Unwanted and the accounts Old first. Read and send the drafts, or tell it to send |

Then ask it, for example: *"Use Incognito to go through the pages about me, then prepare the removal letters."*

For the mails, connect the mailbox in your assistant, not in Incognito. In Claude that is the Gmail connector. Then ask: *"Use Incognito to write to the unwanted newsletters from my Gmail. Leave drafts."* Say *"send them"* instead if you do not want to read each one first. Claude asks before it sends, unless you changed that in the settings of the connector. Each sender gets one mail, from the address that gets the newsletter, and at most 100 are written in a day, because many similar mails at once can get a mailbox blocked. Senders that may be forged and "no-reply" addresses are left out.

For the data brokers, use the same connector and ask for one part at a time:

- *"Use Incognito to look me up at the data brokers."* It types only your name into the public search of each company.
- *"Use Incognito to write to the data brokers from my Gmail. Leave drafts."* The letters carry your name and the address of that mailbox. Say *"name all my emails"* if the companies should look for your other addresses too.
- *"Use Incognito to look for answers to my removal requests in my Gmail."* Good to repeat every week or two.

Inforegister, Teatmik and Creditinfo show the state's business register again. Your name and role in a company are public there by law, so they get an objection that asks them to hide the rest. It is stronger with your own reasons, so tell your assistant how it harms you. When only the public part is left, mark the company as **Public by law**.

For websites, platforms and the remaining data brokers, tick **Removal mails** and ask: *"Use Incognito to write my removal requests from my Gmail. Show me the list first, then leave drafts."* Say *"then send them"* if you do not want to press Send yourself.

- It writes only about pages you marked **Correct** and **Unwanted**, and accounts you marked **Correct** and **Old**. Pages you marked **Acceptable** stay as they are. Your own websites and the state's registers are left out.
- Several pages on one website go into one letter.
- It finds the privacy address on the website itself. If that address does not belong to the website, it may only leave a draft, and Incognito warns you.
- A mail that was sent is marked as sent, and the month to answer is counted. For a draft, press **I sent it**, or ask your assistant again later: it looks in your sent mails.

Some companies have only a form, and face search engines leave you out only against a photo of you: those stay with you. A company that asks who you are should not need a copy of your ID if you can answer from the address it knows.

What it does shows on the open Incognito page within seconds. When it is done, the bell tells you what is waiting for you.

It cannot mark a page, change a setting, or see the password vault or your family's results. What it reads goes to the company that runs it, unless its AI model runs on your own computer. Your emails, phone numbers, usernames and address are replaced by words such as `[email 1]`, with three exceptions: a web address can contain them, for newsletters it needs to know which of your emails they write to, and the letters to data brokers and websites have the email address of your mailbox in them, and for an old account the address you used there.

Web pages can contain text written to trick an AI. That is why it only suggests and prepares, except for what it does for newsletters and in your mailbox when you ask for it. Incognito cannot see or limit what an assistant does in your mailbox, so read what it asks you before you allow it. If it finds a contact address that does not belong to the website, Incognito says so and leaves it out of the letter.

### Your privacy

| Part of the app | Internet? | Sees your data? |
|---|---|---|
| The page (`incognito`) | ❌ No | Yes — stored only on your computer |
| Online helper (`incognito-check`) | ✅ Yes | Only what the check at hand needs. It saves no results; for the logs it remembers its newest requests until it restarts. It keeps GHunt's Google sign-in, if you set that up |
| Home-network check (`incognito-lan`) | ❌ Local network only | No |
| The name incognito.local (`incognito-name`; on Windows the page does it) | ❌ No | No. It only leads your browser to the page |

The full install enforces these walls. With `start.py` the parts are separate programs, but nothing stops them from reaching further.

#### What is sent, and to whom

| Check | What is sent | To |
|---|---|---|
| Leaked passwords | The first 5 characters of the password's SHA-1 fingerprint, never the password | Have I Been Pwned |
| Leaked emails | Your email address | XposedOrNot, or Have I Been Pwned if you add your own key |
| Infected computers | Your email address | Hudson Rock (can be switched off) |
| Where your emails show | Your email address, or a fingerprint of it | Gravatar and GitHub. A Deep Scan also asks about 250 websites through user-scanner and Holehe (each can be switched off) |
| Google accounts | Your email address | Google, through GHunt, if you set it up |
| Accounts | Your username, and a made-up one to test the site | The websites that are checked |
| Pages about you | Your name, emails, phone numbers and usernames, as search words | DuckDuckGo, Bing News and Apple Podcasts, or a paid search service if you add your own key. Pages that are found are then opened to look for you in them |
| Old copies of removed pages | The address of the page | Internet Archive |
| Home network | Maker and model of the devices you enter. For the view from outside, your public IP address | NVD, CISA, ipify and Shodan |
| Company domains | The domain | Public sources, through theHarvester and SpiderFoot |
| Your AI assistant, if you connect one | Your name, the words about you, the pages found and their text, and the letters it prepares. For newsletters also the senders, their links, the subject of their last mail and the email address each one writes to. For data brokers also your status at each, your open requests, the letters, and the answers it reads in your mailbox. For removal mails also the pages you marked Correct and the accounts you marked Old | The company that runs your assistant |
| The Claude buttons, if you switch them on | The same as for an assistant, and also the saved mails about your accounts. Your emails, phone numbers, usernames and address in them are replaced, and so are other email addresses. Passwords that were recognised are hidden, but other private things in a mail can stay | Anthropic, the company that makes Claude |
| Newsletters | The unsubscribe request, when you press the button | The sender of the newsletter |
| Data brokers, letters, mailboxes | Nothing. You send the letters yourself, and mailbox files are read on your computer | — |

As with any visit to a website, those services also see your IP address.

Passwords live in an optional **vault**, encrypted with its own password (scrypt + AES-GCM). If you forget that password, nobody — including us — can open it: **Reset vault** deletes what is in it and lets you start with a new one.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Restart it | **Windows:** *Shut down Incognito* in the Start menu, then *Incognito*<br>**macOS:** the power button at the top of Incognito, then *Incognito* in Applications<br>**Linux:** `sudo systemctl restart incognito incognito-check incognito-lan` |
| Incognito says the helper for Claude is not running | **Windows:** *Shut down Incognito* in the Start menu, then *Incognito*<br>**macOS:** sign out of your Mac and in again<br>**Linux:** `systemctl --user restart incognito-claude` |
| `incognito.local` does not open | Type it with `http://` in front; without it, some browsers search the web for it. Only the full install has this name, and only on the same computer. The address then changes to `localhost:8091`, which is the same page: browsers trust that name more. If another program uses port 80, use [http://localhost:8091](http://localhost:8091) |
| Another program needs port 80 (Linux) | `sudo systemctl disable --now incognito-name`. Then use [http://localhost:8091](http://localhost:8091) |
| See errors | **Settings → System**. If the page does not open:<br>**Windows**, in *Terminal (Admin)*: `Get-Content C:\ProgramData\Incognito\data\service.log -Tail 50`<br>**macOS**, in *Terminal*: `sudo tail -n 50 "/Library/Application Support/Incognito/data/service.log"`<br>**Linux:** `journalctl -u incognito -n 50` |
| Forgot your password | **Keep your data:** delete one file, then run the installer again and choose a new one.<br>**Windows**, in *Terminal (Admin)*: `Remove-Item C:\ProgramData\Incognito\data\auth.json`<br>**macOS**, in *Terminal*: `sudo rm "/Library/Application Support/Incognito/data/auth.json"`<br>**Linux:** `sudo rm /var/lib/incognito/auth.json`<br>**Start over:** *Reset Incognito* on the sign-in page deletes everything it saved, also the password vault, and sets a new password. Still signed in? *Settings → About me → Wipe all data* does the same and keeps your password |
| The home network check says nothing about your Wi-Fi (Windows) | Turn on *Settings → Privacy & security → Location*. Windows hides Wi-Fi names from programs without it |
| The home network check does not name your Wi-Fi (macOS) | That is normal: macOS hides the name from programs like this one. Its protection is checked all the same |
| Something is missing or won't open | Run the installer again |

---

## Credits

Made with care by **[Muru Global](https://muru.global)**.

- 🌐 Website — [muru.global](https://muru.global)
- 📸 Follow yaboi on Instagram — [@papathought](https://instagram.com/papathought)
- 🔑 2FAK security key — [store.muru.global/2fak](https://store.muru.global/2fak)

The extra data brokers for Estonia, Latvia, Lithuania, Finland, Sweden, Germany and the United Kingdom come from **[f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers)** (MIT licence, included in `private/brokers.json`). Only its list is used, none of its code runs here.

The interface font is **Inter** by Rasmus Andersson, used under the SIL Open Font License and loaded from your own computer, never the internet.

---

## License

Copyright © 2026 MURU GLOBAL OÜ

Incognito is free software under the **[GNU Affero General Public License, version 3](LICENSE)** (AGPL-3.0). You may use, study, change and share it. If you share a changed version, or let others use one over a network, you must offer them its source code under the same license. It comes without any warranty.

The license covers the code. It does not give you the right to use the names and logos of Incognito, Muru Global and 2FAK for your own version. The broker list and the font named under [Credits](#credits) keep their own licenses, and so do the scan tools that the installer downloads.

---

## For developers

Incognito is the stand-alone version of the Incognito tab in **Local AI**, and the two are developed side by side — files share the same names and layout so a fix can be carried from one to the other by hand. Settings are prefixed `INCOGNITO_` here and `LOCALAI_` there.

Run the tests with:

```bash
pip install -r requirements.txt pytest
python -m pytest tests
```

**Make a release:** set the number in `app/version.py`, change `docs/release-notes.md`, commit, and push a tag with the same number, such as `v0.9.0`. GitHub then tests it, makes the files, installs them on clean computers and writes a draft. Publish it on the *Releases* page once all of that is green. *Actions → Release → Run workflow* does the same without a release.
