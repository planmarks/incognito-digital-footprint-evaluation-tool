# Incognito

Shows where your details appear online and helps you get them removed: leaks, accounts, pages that mention you, data brokers,
newsletters, old accounts and your home network. Your details and results stay on your computer.

This is the stand-alone version of the Incognito tab in Local AI. The two are developed side by side (see "Two versions" below).

## Install

On Ubuntu, Debian or Linux Mint, in this folder:

```bash
sudo bash install.sh
```

It asks you to choose a password. Then open http://localhost:8091 on the same computer. Run the same command again to update.

It can stand next to Local AI on one computer: it has its own users, folders, keys and ports. If you have Local AI, this copies
your Incognito details, results, letters, family and password vault, and your companies' names, websites and emails, once:

```bash
sudo bash install.sh --from-local-ai
```

It only copies when the new Incognito has no details yet. Local AI keeps everything it has. After that the two do not share anything.

### Try it without installing

On Windows, Mac or Linux with Python 3.10 or newer:

```bash
python -m venv venv
```

Windows:

```powershell
venv\Scripts\pip install -r requirements.txt
```

```powershell
venv\Scripts\python start.py
```

Mac and Linux:

```bash
venv/bin/pip install -r requirements.txt
```

```bash
venv/bin/python start.py
```

Your data then goes to the folder `data` here, which git leaves out. This way is for trying and developing:

- The programs are not walled off from each other or from your files, as they are after an installation.
- Sherlock, Maigret, GHunt, user-scanner, theHarvester and SpiderFoot are missing, so those checks are skipped.
- The home network check works only on Linux.

## How it is built

| Program | Port | Internet | Your details |
|---|---|---|---|
| The page (`incognito`) | 8091 | No | Yes, in `/var/lib/incognito` |
| The online helper (`incognito-check`) | 8092 | Yes | Only what one check needs |
| The home network check (`incognito-lan`) | 8095 | No, only the home network | No |
| Desktop notifications (`incognito-notify`) | – | No | Titles only |

All three ports answer only on this computer. The installer checks the walls and stops Incognito if they do not hold.

**The bell** shows letters without an answer, removed things that were found again and news from the home network check.
On Ubuntu they also come as desktop notifications. Settings > Notifications can hide the titles or turn them off.

## The pages

| Page | What is there |
|---|---|
| **Dashboard** | The numbers of the last checks, your network, and the statistics |
| **New Scan** | Quick Scan, Deep Scan and Advanced, the live view, and every result to mark. Mailboxes and newsletters are at the bottom |
| **Extra tools** | Home network and devices, business presence, data brokers, removal from search results, letters to other websites |
| **Dossier** | The map, the platforms and the report |
| **Settings** | What to look for, the password vault, the family, how scans are done, and notifications |

The page follows the light or dark setting of your computer.

### Quick Scan and Deep Scan

| | Quick Scan | Deep Scan |
|---|---|---|
| Checks | Passwords, leaks, infected computers, email traces, and a short username check on about 35 sites | Everything in the table below |
| Programs | None of the slow ones | Sherlock, Maigret with all of its over 10,000 sites, user-scanner and GHunt |
| Time | At most two minutes for each person | Can take hours with many usernames |

- What a quick scan has no time for is named on the result's card, and the next scan starts with it. Accounts that an earlier deep scan found stay.
- **Stop** in the live view ends a scan. What was found until then is kept.
- user-scanner and Hudson Rock get your emails. If you switch them off in **Settings > Scans**, no scan uses them, not even a deep one. The other switches there
  are for the weekly check and for **Check again** on one card.
- **Advanced** is where you upload mailboxes.
- The blue dot on the card with the name chooses whose details are shown and scanned: you, a family member, or everyone for one scan.
- The numbers next to it say how many emails, usernames and so on there are to scan for. Click one to change them.

## What it does

**Settings** holds what to look for: your name, emails, phone numbers, usernames, profiles, and where you worked or studied. All of it is optional.

**Password vault** (in Settings) keeps your passwords, one per line, locked with a vault password of its own (at least
10 characters). The file is encrypted (scrypt and AES-GCM). It locks after 15 minutes without use and when you sign out.
After 5 wrong tries it waits a minute. If you forget the vault password, nobody can open it.

**A scan** checks where your details show up online, with free tools:

| Check | What is sent, and where |
|---|---|
| Passwords in leaks | The first 5 letters of each password's SHA-1 fingerprint, to Have I Been Pwned. Never the password. Needs the vault open. |
| Emails in leaks | Each email, to XposedOrNot (free), or to Have I Been Pwned if you add a paid key. |
| Infected computers | Each email, to Hudson Rock, a security company that collects what password-stealing viruses copied. Shows the computer, the date and the virus, never a password. It may keep the emails; switch it off in the settings if you do not want that. |
| Where your emails show | Gravatar (a fingerprint of the email) and GitHub's commit search. With user-scanner also each email to about 150 sites, which are asked if it has an account. Checks that would message you, or that pose as a browser to get past a site's protection, are left out, and so are adult sites. |
| Accounts with your usernames | Each username, to about 35 sites, plus Sherlock (about 400 sites) and Maigret (500, or all of its over 10,000). 12 big sites that block checks get links to check yourself. |
| Google accounts behind your emails | Each email, to Google, through GHunt. Only after you sign GHunt in (below). Shows what others can see: name, picture, Maps reviews, public calendar. |
| Pages that mention you | Your name (also with your words, and held to the sites you list), other names, emails, phone numbers and usernames, to DuckDuckGo; your names and emails also to Bing News. Your name and other names to Apple's podcast directory. With your own key, the searches with your name also go to Serper or Brave. Each page found is then opened like in a browser; the page is not told what is looked for. |
| Old copies of removed pages | The address of each page you marked **Removed**, to the Internet Archive, to see if it still shows an old copy. |
| Newsletters | Only when you press Unsubscribe: the unsubscribe request, to the address the sender gave in its mail. |
| Data brokers | Nothing is sent. A list of about 30 companies with search and removal links, where you note what you found, and ready letters that you send yourself. |

The page has no internet, so the online part runs in a small helper, `incognito-check` (port 8092, this computer only).
It has internet but cannot see any files, and only the page has its key. Sherlock, Maigret, GHunt, user-scanner, theHarvester
and SpiderFoot are free open-source programs; the installer puts each in its own folder under `/opt/incognito/osint`, and they run inside the same helper.
Choose which ones the weekly check uses in **Settings > Scans**.

### Live view

When a check starts, by hand or by the weekly timer, the box on **New Scan** shows it: a radar with a dot for each check (blue at work, green done, red skipped), the newest
finding, a log and a bar for each check. Each finding is shown as soon as it is confirmed, for about 2.5 seconds, faster when many wait.
Hold the mouse on it to keep it there. Red is a leak, blue a public trace. Pages known from an earlier check are counted in
the log, not shown one by one again. Passwords are never shown, only where they are used. The live view is kept in memory only
and is empty after Incognito restarts; the results themselves are saved as before.

### Correct or false, the dossier and the report
Every finding has two buttons: **Correct** and **False**. A username that found many sites can be marked all at once. False hits
stop counting and leave the dossier; click the same button again to undo. The findings are on **New Scan** under **Review results**, one card per check. Cards with something to look at are open.

Accounts, Google accounts and pages have a third button, **Removed**, for what was about you and has been taken down. It leaves the numbers, the
map and the to-do list, and stays in the report under **Removed** with the date. If a later check finds it again, it goes back to **Correct** with a
"Found again" mark, a new task and a notice in the bell. A page counts as found again only when it was opened after you marked it, not when a search
engine still lists it. Leaks and leaked passwords do not have the button, because what has leaked cannot be taken back.

Incognito does not show the leaked data itself. The free services tell which kinds of data leaked, not the data, and the stolen files are not downloaded.
To learn which of your passwords leaked, put them in the password vault and run **Passwords in leaks**.

To learn exactly what a company lost about you, press **Ask what leaked** next to the leak, on the map or in the report. The letter names the breach, asks for
a copy of your data (Article 15 of the GDPR) and asks which of it leaked and how passwords were protected. Only your name and the emails that were in that
leak are ticked. Find the company's privacy address on its website, write it in, send the letter from your own mail program and press **I sent it**.
The deadline is counted under **Extra tools > Removal letters to other websites**. Leaks that are lists from many places have no button, because there is no company to ask.

- **Dossier > Map** draws the person, their details, and the accounts, leaks and pages each one led to. Filled circles are marked correct,
  dashed ones are not looked at yet. Blue dashed lines are connections Incognito worked out itself: the same company in a leak and an
  account, a profile that names another of your details or links to another account, an email and a username with the same name.
  An account found by a username and one found by an email on the same website are tied too. It says **same account** when a mail of the website names
  the username, and **maybe** when only the website is the same.
  Click a circle for more, drag to move, hide kinds with the buttons above.
- **New details to look at** lists emails and usernames that are tied to your accounts but are not in the settings, such as an old address. They come from
  the mails under **Usernames in mailboxes** (whom a mail was sent to, or what it says) and from public profiles that Maigret read. Each says where it was found and with which
  of your details. **Correct** draws it on the map with its accounts and puts it in the report, **False** leaves it out. Both can be changed later under **Details you looked at**.
- **Dossier > Platforms** sorts the websites with your accounts by type, such as games, shops or social media. Open a type to see each website, which username or email
  led to it, and its **Correct**, **False** and **Removed** buttons. False and removed accounts are left out, and **Only correct** hides those not looked at yet. The same numbers are
  in the chart **Where your accounts are** on the Dashboard, with **Social media platforms** next to it, which counts your accounts on each one, and the report's PDF lists the confirmed ones. About 300 known websites are sorted by a built-in list, others by the
  labels Maigret gives them (from the next check of usernames on); the rest are under **Other**. A leak alone does not count as an account.
- **Dossier > Report** uses only what you marked correct. It lists what to do, the most urgent first, with a box to tick, and what others
  can find out. **Save as PDF (A4)** or **Open to print** gives the whole report on paper, with boxes to tick by hand.
- Each person has their own. It is all worked out on this computer; nothing goes online.

### More details for the search
Incognito's **Settings > More details** (or the name of the family member you have chosen) holds more fields. All are optional.

| Field | What it is used for | Sent online |
|---|---|---|
| Date of birth, national ID number, MAC addresses | Looked for on every page that is opened, so you see which page gives them away | No |
| Domains | Searched for on other websites | Yes, to the search engines |
| Car number plates | Searched for with and without the space, for example in old sale ads | Yes, to the search engines |
| Place of birth | A word about the person | Yes, with the name |
| Nationality, photo | Shown in the report and the dossier | No |

They are kept in the same private file as the results, which is not encrypted like the password vault. Leave out what you do not want there.
Pages that were read before are read again once after you change these.

The owner of a car cannot be looked up by its number: Estonia's Transport Administration gives that only to those with a justified interest. Under the field is a
link to its official vehicle check, which you use yourself.

### Letters to data brokers
Set a company to **My data is there** and press **Letter**, or **Write to all** to go through them one by one. Nothing is sent by Incognito: **Open in my
mail program** fills in a new email there, and you press Send. Without a mail program, copy the address, subject and text into your webmail.

1. Write what you found and where, such as the address of the page about you. Some companies, Inforegister among them, may not act on a general "delete everything".
2. Look under **Details of you in the letter**. Your name and emails are in it; phone numbers, usernames and address only if you tick them.
3. After sending, press **I sent it**. The month that the GDPR gives them starts then.

| When | What Incognito does |
|---|---|
| The month is over | Tells you in the bell and in the report, with a reminder letter ready |
| 14 days after the reminder | Offers a complaint to Estonia's Data Protection Inspectorate, in Estonian. Send it with their form, signed digitally, with your letters attached |
| They write that they need more time | Tick that in the letter window: the deadline becomes three months, the most the GDPR allows |

- Letters are in Estonian for Estonian companies and in English for the others. You can change the language and the text.
- The addresses were read from the companies' own privacy pages on 23/12/2026. Where none was found, use the company's form, or write in the address
  yourself and it is remembered.
- American people-search sites may say that the GDPR does not bind them. Their own removal form (**Removal**) is usually quicker. Public registers and
  credit companies may keep what the law lets them keep, but must tell you why.
- Read the letters before you send them. They are not legal advice.

### Removal letters to other websites
**Write a letter** does the same for any website or company. Pages in the report, leaks, forgotten accounts and old copies have their own button, which fills in
the address. Press **I sent it** after sending: the letter is listed here with its deadline, and the reminder and the complaint come as above. **They did it**
closes it, and so does marking the page or account **Removed**.

### Remove from search results
When a website will not delete a page, you can ask Google and Bing to stop showing it for searches of your name (Article 17 of the GDPR). The page itself stays
online. Both take requests only through their own form, so Incognito writes the text and you send it.

1. Press **Submit links** and paste any links, one on each line. The **?** shows the format: the page's whole address, beginning with `https://` or `http://`.
   Addresses of search results do not count. Pages you marked **Correct** can be added with a button, and have their own **Remove from search**.
2. Check the name, tick the reasons that are true, and add your own words. A good explanation matters: they weigh it against the public's interest.
3. **Open the form**, copy the parts into it and send it. Then press **I sent it**. The month they have to answer is counted from then.
4. Press **It is hidden** or **They refused**. After a refusal, or when the month is over, a complaint to the Data Protection Inspectorate is ready.

- Google's form asks for your email. Bing's also asks for a document that shows who you are, and wants each link in a field of its own.
- DuckDuckGo takes most of its links from Bing, so a removal there should help in both.
- At most 30 links go in one request. Bing wants all links in one request to have the same reason.
- If the page is deleted already but still in the results, use the quicker tools linked at the bottom of the panel.

### Old copies of removed pages
A page that was taken down may still be in the Internet Archive. The check looks for each page you marked **Removed**, and **Letter to the Archive** asks to
exclude the copies. The Archive looks at each request and promises nothing beforehand, so no complaint is offered after the reminder.

### Usernames in mailboxes
Your old mail knows where you once signed up. Incognito reads a copy of your mailbox and lists the websites that welcomed you, asked you to confirm your email, or
wrote about a password or a sign-in. The longest silent ones come first.

1. Gmail: open [takeout.google.com](https://takeout.google.com/), press **Deselect all**, tick only **Mail**, and create the export. The link can take hours.
   Other mail: add the account to Thunderbird, which keeps each folder as a mailbox file.
2. Unpack the `.zip`. The file ends with `.mbox`.
3. In Incognito press **New Scan > Advanced > Upload mailboxes**. Large mailboxes are fine; keep the page open until it says **Finished**. If you have several mail accounts, choose
   all files at once with Ctrl, or add more later the same way. The lists are joined, your marks and tags stay, and
   **mailboxes read so far** shows which ones are in. Single mails (`.eml`) work too; many of them can be chosen together.
4. Press **Read mails** next to a website to see what it wrote: the sender's full address, the subject and the text.
5. Mark what is still yours as **Correct**, and use **Deletion letter**, or delete the account on the site itself.
6. Under **Usernames found in these mails**, mark your own as **Correct**. Only those go to the dossier and the report, connected to their websites.
7. Delete the export. It holds all your mail.

- The file is read in the browser. Saved are the senders' names, dates and numbers, and up to 4 mails for each account: the welcome and the confirmation first, then
  password and sign-in mails. Pictures and attachments are not kept, and long mails are cut at 4000 characters.
- The saved mails are in a hidden file in **About me**, not encrypted. Passwords that are recognised are hidden, and the secret parts of links are cut before saving.
  **Clear this list** deletes them.
- Usernames are guessed from words such as "Username:", greetings and profile links, so some are wrong. To look for one on other websites, add it to your usernames in Settings.
- A list made by an older version has no mails or no email addresses in it. Read the mailbox again to get them; your marks stay.
- Spam and your own sent mail are skipped in a Gmail export. A false mail can still look real, so open the website yourself, not from the mail.
- Words are recognised in English, Estonian, Russian and Finnish, with a few in German, Swedish and French. Other senders are listed separately.

### Newsletters
When a mailbox file is read, Incognito also lists every sender that lets you unsubscribe, below it under **Newsletters**. A list read before this
was added has none, so read the mailbox once more.

1. Tag each sender **Keep** or **Unwanted**. With the search box you can tag all senders that fit at once. After several mailboxes, the list next to it shows one of your
   addresses at a time.
2. Press **Unsubscribe from all unwanted**, or the button next to one sender.
3. Go through what is left under **Unwanted**: open the page or send the mail, then press **I did it**.

| Way | What happens |
|---|---|
| Automatic | The sender takes the standard one-click request (RFC 8058), as the button in Gmail does. Incognito asks the online helper to send it, only when you press the button |
| On their page | The sender only has a link. You open it and confirm there |
| By mail | The sender wants a mail. It opens ready in your mail program, and you send it, from the address that gets the newsletter |

- The statistics show the total, and how many are **Keep**, **Unwanted** (still to leave), not decided and unsubscribed.
- "Accepted" means the sender's server took the request, not that the mails have stopped. They get 10 days. If you later read a newer mailbox file and they still wrote after that,
  they are back under **Unwanted**.
- Do not unsubscribe from senders you never dealt with: it tells them that somebody reads your address. Mark them as spam. Mails in Gmail's Spam and Trash are skipped, and nothing is sent
  automatically if your mail server marked the newest mail as not proven to be from its sender (DKIM).
- One sender address counts as one subscription, for each of your addresses. If a company sends several newsletters from one address, the link of the newest mail is used.
- Links in the text are recognised by words in English, Estonian, Russian, Finnish, German, Swedish and French. Up to 8 mails of a sender without a standard link are looked through.
- The links hold a code that belongs to you. They are in a hidden file in **About me**, not encrypted, and are only sent to the sender's own address. **Clear this list** deletes them.

### Business presence
Takes the domains from the companies in **Settings** (website or email; Gmail and the like are left out) and shows what strangers can find: forgotten or internal
addresses, public work emails, domains that look almost the same, and public code that names you. Your own website is not opened or tested. The first time you
confirm that the domain is yours. It can take 20 minutes for each. Press **It is fine** for what is meant to be public; the next check marks what is new.

It uses two programs that the installer adds, and works with either one:

| Program | Note |
|---|---|
| theHarvester 4.11.1 | Needs Python 3.12 or newer, which the laptop has. Only its public lists are used |
| SpiderFoot | Its last change was in November 2023. It needs old parts, so it gets a Python 3.11 of its own and runs only inside the helper, which sees no files |

### Home network and devices
Under **Extra tools**, when your own results are shown. Its numbers are also on the Dashboard, under **Your network**. It belongs to the whole home, and its tasks are in your own report.

**Network > Check** asks first if the network you are on is yours, and remembers the router. It takes about a minute and shows:

| What | How |
|---|---|
| Devices, their makers and names | Asks each address on the network, and reads the names devices give out themselves |
| Open doors (ports) | Tries about 50 common ones on each device. Risky ones, such as Telnet or an open database, become tasks |
| Router | If it opens doors when programs ask (UPnP), and which ones are open that way |
| Wi-Fi | Open, old (WEP, WPA1) or good protection, and another open Wi-Fi with your Wi-Fi's name |

- It never signs in, never tries a password and changes nothing. On any other network than the one you confirmed, it does nothing.
- Press **I know it** next to your own devices. A device that you do not know stays marked; **Unknown device** takes your answer back. Phones often hide their real address, so they may show up as new.
- Devices that sleep can be missing, and so are devices on a guest Wi-Fi. Doors opened by hand in the router are not seen; look at them in the router.
- **Look from the internet** asks ipify.org for your internet address and Shodan what it already knows about it. Only when you press it.
- **Find my Wi-Fi on public map** asks WiGLE, a map made by volunteers, if and where your Wi-Fi was recorded, and when last. Only when you press it. If it is
  there, **Request removal** opens a ready email that you send.

To use WiGLE: make a free account at [wigle.net](https://wigle.net), open [wigle.net/account](https://wigle.net/account), and copy the text called "Encoded for use" into
the window. The BSSID is your Wi-Fi's hardware address; the network check fills in the one this computer uses. Your router has another for each band. The key is
kept in your private folder, not encrypted like the password vault, and is not shown again. New accounts can make only a few searches a day.

**Smart home** is a list of your devices: maker, model, firmware version, MAC address, Bluetooth name and identifier. **Check all for known flaws** looks up
each maker and model in the NVD, the public list of known flaws, and marks those that CISA lists as used in real attacks. Write the model as short as
the label does (`Tapo C200`, not `Tapo C200 v3 EU`). "None listed" is no proof: a flaw that nobody has reported is in no list. The Bluetooth fields only
help you recognise a device. The NVD answers slowly, so allow about 10 seconds per device.

**Check every week and tell me** repeats both once a week while the computer is on, and puts new devices and new flaws in the bell. Away from home it leaves the network alone.

The network check is a program of its own, `incognito-lan` (port 8095, this computer only). It reaches the home network but not the internet, and has no
access to your files. The flaw lists are read by the online helper, which gets only the maker and the model.

### Checking for your family
Incognito's **Settings > Family** holds the details of people you check for, up to 12: full name, emails, phone numbers, usernames, words about them,
social media links and an address for the letters. They do not need an account. Ask them first; the form has a box for that.

- The blue dot on the card with the name chooses whose results you see. The scans, the settings for finding pages,
  data brokers, letters and **Search in your own browser** then work for that person.
- **Everyone** under the blue dot scans all of you once, one after another. The weekly check takes everyone too.
- Each person's results are in their own file. **Remove** deletes their details and results.
- Passwords are only checked for you, because the vault is yours. Keys, the choice of programs and the weekly check are shared.
- Anyone who can open Incognito on this computer sees everybody's results. Their details go online in the same way as yours (the tables here say where).

### Pages that mention you

A news article may name you once, far down in the text, so one plain search does not show it. Incognito therefore makes several
narrow searches, opens each page found (up to 150 in one check) and looks for the name in it. You see each page once, with the passage that names you.

| In Settings > Scans | What it does |
|---|---|
| Words about you | Employer, school, town, a show or project. The biggest help: they find more pages and tell you from others with your name. The first 6 are searched for. |
| Sites to look in | Each is searched on its own for your name. At first Postimees, Delfi, ERR and Õhtuleht. |
| Other names | First and last name together: a former name, another spelling, your name in Cyrillic. |
| Country for the search | Which country's results come first. |
| Search with your own key too | Optional: Serper (Google's results) or Brave. The key stays in Incognito and goes only to that service. |
| Podcasts | Episodes that name you, from Apple's free directory. |
| Use my work, projects and schools | Employers, projects and schools from Settings also count as words about you. On at first; they are sent with your name. |

- It needs your **full name**: from Settings. With only a first name it asks for the rest and does not search for the name, because that finds strangers.
- **News** comes first, from Bing News' public feed, which searches inside the articles. It has no human check, so a check finds something even when DuckDuckGo refuses.
- **Search in your own browser**: DuckDuckGo refuses programs often, and Google does not allow them at all. So you do the search: click Google, Bing or
  DuckDuckGo next to a search, and bring the results back. Either press Ctrl+A and Ctrl+C on the results page and paste it into Incognito, or drag
  **Send to Incognito** to the bookmarks bar once and click it on each results page. Only the links and the words beside them are taken. Each page is
  then opened and checked. If you open Incognito at another address (`localhost`, an IP number), drag the bookmark again from there.
- **Correct** also adds that site to the next searches. **False** hides a page of somebody with your name and stops counting it.
- **Add a page**: paste the address of a page that is missing. It is read and kept with the others.
- A name counts in small or big letters, without accents, with a middle name, as "Last, First" and with common endings ("Tamme", "Tammega").
- A page that named you before stays in the list when a search does not show it. Pages are read again after 30 days.
- Searches go slowly on purpose, about 8 seconds each. If DuckDuckGo asks for a human check, Incognito waits, tries that search once more, then stops and says how far it got. The next check starts with the searches that were left.
- It cannot find everything: pages no search engine has, posts behind a sign-in (Facebook, Instagram), and names only in a picture or a video.

### GHunt sign-in

GHunt needs a Google account to ask Google. Use a spare Google account, not your main one: GHunt keeps a key to that
account in `/var/lib/incognito-check`, and Google may limit accounts that are used this way. You do this once; it also covers your family.

1. On the laptop, install the **GHunt Companion** extension: [Firefox](https://addons.mozilla.org/en-US/firefox/addon/ghunt-companion/) or
   [Chrome](https://chrome.google.com/webstore/detail/ghunt-companion/dpdcofblfbmmnikcbmmiakkclocadjab). Best in a separate browser profile
   where only the spare account is used.
2. In a terminal, run this. If it asks for a password first, that is your Ubuntu password.

   ```
   sudo -u incognito-check env HOME=/var/lib/incognito-check /opt/incognito/osint/ghunt/bin/ghunt login
   ```

3. Type `1` (listening mode) and press Enter. In the extension, choose the matching option and sign in with the spare account.
4. It worked when the terminal shows the account's name and email, then "Cookies and osids generated !".
5. In Incognito, choose **Check one part > Google accounts behind your emails**.

The terminal shows secret keys while you sign in, so do not share a picture or copy of that window.

| Problem | What to do |
|---|---|
| Option 1 keeps waiting | Ctrl+C, run it again and type `2`: copy the text from the extension and paste it into the terminal |
| "The oauth_token may be expired" | Start again and finish the steps quickly |
| "No such file" or "command not found" | GHunt is not installed. Run the installer again and look for a note about GHunt |
| Incognito says the sign-in has run out | Run the same command again |

To sign out and delete the saved key:

```
sudo -u incognito-check env HOME=/var/lib/incognito-check /opt/incognito/osint/ghunt/bin/ghunt login --clean
```

Without the sign-in, the Google check just says it is not signed in; everything else works.

Limits: there is no free way to find which sites have your phone number, so phone numbers are only searched on the web.
Usernames found on a site may belong to someone else. DuckDuckGo may ask for a human check; Incognito then waits once, stops and does not
try to get around it. Maigret's Cloudflare bypass is never used either. Sign-in and password-reset pages are never used to
test for accounts. Sherlock and Maigret find many sites, so expect some wrong hits: open each one before you act on it.

## Problems

| Problem | What to do |
|---|---|
| Restart it | `sudo systemctl restart incognito incognito-check incognito-lan` |
| See errors of the page | `journalctl -u incognito -n 50` |
| See errors of the online checks | `journalctl -u incognito-check -n 50` |
| Forgot the password | `sudo rm /var/lib/incognito/auth.json`, then run the installer again. Your data stays; the password vault keeps its own password |
| Not allowed to open or change a file | Run the installer again |

## Two versions

Files have the same names and places as in Local AI, so a fix can be carried from one to the other.

| Files | Compared with Local AI |
|---|---|
| `private/` household, company, letters, delist, dossier, mailbox, newsletters, platforms | The same, apart from names, addresses and ports. Contacts and topic buttons are left out |
| `private/` incognito, incognito_api, vault | Also have Quick Scan, Deep Scan, Stop and the numbers of what there is to scan for |
| `app/` lan, netguard, pages, emailscan, auth | The same, apart from names and ports |
| `app/` check, search, config, notifier; `private/` business, files, pdf, notify | Shortened to what Incognito needs. `check` can also stop a scan's programs |
| `private/web/` | A design of its own since 24/12/2026: `views.js`, `style.css` and the fonts are new, and the other scripts were changed to fit. Carry fixes over by hand |
| `private/main.py`, `private/bring.py`, `start.py`, `install.sh` | Written for this version |

Settings start with `INCOGNITO_` here and with `LOCALAI_` there. The vault files are the same in both.

The font is Inter by Rasmus Andersson, under the SIL Open Font License (`private/web/fonts/Inter-LICENSE.txt`). It is loaded from your computer, not from the internet.

## Tests

`pip install -r requirements.txt pytest`, then `python -m pytest tests`
