# 🕵️ Incognito

**See where your personal information is exposed online — and take it down.**

Incognito scans the open web for traces of you: leaked passwords, data breaches, accounts tied to your usernames, pages that mention you by name, data brokers selling your details, forgotten sign-ups in your old mailboxes, and weak spots in your home network. It then helps you clean them up with ready-made removal letters and request forms.

Everything runs **on your own computer**. Your name, emails, passwords and results never go to us or to any server we control — the one table below shows exactly what each check sends, and to whom.

> ⚠️ Incognito looks for *your own* information so you can protect it. Please use it only on yourself, your family (with their consent), or people you are authorised to help.

![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey) ![Privacy](https://img.shields.io/badge/data-stays%20local-brightgreen)

---

## Why use it

- **Find your digital footprint** — one tool that checks leaks, accounts, public mentions, brokers and more, instead of a dozen separate websites.
- **Actually remove things** — it writes the GDPR letters and search-removal requests for you and tracks the deadlines.
- **Private by design** — the part of the app that holds your data has no internet access at all. Online lookups run in a separate helper that can't see your files.
- **Free and open** — it uses free services and open-source tools; no subscription.

## What it checks

| Check | What it looks for |
|---|---|
| 🔑 Leaked passwords | Whether your passwords appear in known breaches (only a fingerprint is sent, never the password), or belong to an email or website that leaked together with passwords |
| 📧 Leaked emails | Whether your email addresses show up in data breaches |
| 💻 Infected computers | Whether a password-stealing virus ever captured your logins |
| 👤 Accounts | Profiles tied to your usernames across hundreds of sites |
| 🔎 Pages about you | News, blogs and pages that mention you by name |
| 🗂️ Data brokers | ~30 companies that sell personal data, with removal links and letters |
| 📨 Old mailboxes | Sites you once signed up for, found in a copy of your email |
| 📰 Newsletters | Every sender you can unsubscribe from, in one place, and a way to block those that will not let you go |
| 🏠 Home network | Devices, open ports and Wi-Fi safety on your own network (Linux) |

You review each result and mark it **Correct**, **False** or **Removed**. What you confirm builds a personal **dossier** — a map of everything tied to you and a printable, prioritised to-do list.

---

## Getting started

New to GitHub? No problem. There are two ways to run Incognito.

### Option A — Try it on any computer (Windows, macOS, Linux)

This is the quickest way to look around. You'll need **[Python 3.10 or newer](https://www.python.org/downloads/)** installed.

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

Your data is saved in a `data` folder here (Git ignores it). This mode is great for trying Incognito, but a few deep-scan tools and the home-network check aren't included — for the full experience, use Option B.

### Option B — Full install (Linux, all features)

On **Ubuntu, Debian or Linux Mint**, from inside the project folder:

```bash
sudo bash install.sh
```

It asks you to choose a password, sets everything up as background services, and walls the parts off from each other. Then open **[http://localhost:8091](http://localhost:8091)**. Run the same command again any time to update.

Already use **Local AI**? Copy your existing Incognito data across once with:

```bash
sudo bash install.sh --from-local-ai
```

---

## Using it

When you first open Incognito, a short **guided setup** helps you fill in the basics (name, emails, usernames) and starts your first scan while showing you around.

- **Quick Scan** — passwords, leaks, infected computers and a fast username check. About two minutes.
- **Deep Scan** — every check with every tool, to its full extent. Can take hours.
- **Stop** ends a running scan at any time; whatever was found is kept.

A scan keeps running even if you close the browser. A long Deep Scan (many usernames, or Maigret set to all 10,000+ sites in Settings) is meant to run overnight: it saves each username and email as it finishes, so Stopping it — or a crash or power cut — keeps what is done and picks up the rest on the next scan. While a scan runs, Incognito asks the system not to sleep; if your machine still suspends on its own, turn off automatic sleep before an overnight scan.

The pages are simple:

| Page | What's there |
|---|---|
| **Dashboard** | The headline numbers, your network, and statistics |
| **New Scan** | Run scans, watch them live, and review every result |
| **Extra tools** | Home network, business domains, data brokers, search removal, removal letters |
| **Dossier** | Your map, the platforms you're on, a printable report, and recommendations |
| **Settings** | What to look for, the password vault with a score for each password, family members, and scan options |

On wide screens the sidebar shows a **Privacy Score** for the person whose results you are looking at. Click it to see what lowers it.

### Your privacy

| Part of the app | Internet? | Sees your data? |
|---|---|---|
| The page (`incognito`) | ❌ No | Yes — stored only on your computer |
| Online helper (`incognito-check`) | ✅ Yes | Only the one value a single check needs |
| Home-network check (`incognito-lan`) | ❌ Local network only | No |

Passwords live in an optional **vault**, encrypted with its own password (scrypt + AES-GCM). If you forget that password, nobody — including us — can open it.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Restart it (full install) | `sudo systemctl restart incognito incognito-check incognito-lan` |
| See errors | `journalctl -u incognito -n 50` |
| Forgot your password (full install) | `sudo rm /var/lib/incognito/auth.json`, then run the installer again. Your data stays |
| A file won't open or save | Run the installer again |

---

## Credits

Made with care by **[Muru Global](https://muru.global)**.

- 🌐 Website — [muru.global](https://muru.global)
- 📸 Instagram — [@papathought](https://instagram.com/papathought)

The interface font is **Inter** by Rasmus Andersson, used under the SIL Open Font License and loaded from your own computer, never the internet.

---

## For developers

Incognito is the stand-alone version of the Incognito tab in **Local AI**, and the two are developed side by side — files share the same names and layout so a fix can be carried from one to the other by hand. Settings are prefixed `INCOGNITO_` here and `LOCALAI_` there.

Run the tests with:

```bash
pip install -r requirements.txt pytest
python -m pytest tests
```
