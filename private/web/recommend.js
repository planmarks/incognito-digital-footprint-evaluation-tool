"use strict";
// The dossier's Recommendations: questions and answers about privacy and security online. The ones that fit what the checks found come first. Names start with rec.
const recShut = new Set(), recOpen = new Set();  // as the reader left them
const recTo = (label, fn) => [label, fn];
const recBad = (d, re) => (d.results.breaches?.items || []).some((x) => x.breaches.some((b) => d.marks["leak/" + b.name] !== "not" && re.test((b.data || []).join(" "))));
// [group, [{q: question, a: short answer, do: steps, go: [button, what it does], if: does it fit what was found}]]
const REC = [
  ["Passwords and signing in", [
    { q: "One of my passwords leaked. What do I do?", if: (d) => d.summary.passwords > 0, a: "Change it now, everywhere you used it. People who buy leaked passwords try them on other websites too.",
      do: ["Go to the website yourself. Do not use a link from an email.", "Set a new password that you use nowhere else.", "Look for “sign out of all devices” in its settings and use it.", "Put the new password in the vault and check again."], go: recTo("See leaked passwords", () => incOpen("passwords")) },
    { q: "What makes a good password?", a: "Length matters most, and using it in one place only. Four or five random words are strong and easy to type.",
      do: ["Use at least 12 characters, better 16.", "Leave out names, birthdays and the name of the website.", "Never use the same password twice."], go: recTo("See the scores in the vault", () => openSettings("vault")) },
    { q: "How can I remember them all?", a: "You do not have to. A password manager makes and remembers them, and you remember one long password.",
      do: ["Choose a well-known password manager, or the one in your phone or browser.", "Protect it with a long password and two-step sign-in.", "Move your email and bank first, and the others as you use them.", "Write the main password on paper and keep it somewhere safe at home."] },
    { q: "What is two-step sign-in, and where do I need it?", a: "A second proof next to the password, such as a code or a key. With it, a stolen password alone is not enough.",
      do: ["Turn it on for your email first: it can reset all your other passwords.", "Then your bank, Apple, Google or Microsoft account, and social media.", "Choose an app or a security key over text messages where you can.", "Save the backup codes somewhere other than your phone."] },
    { q: "Do I need a security key?", if: (d) => d.summary.passwords > 0 || d.summary.stealers > 0, a: "It is the strongest second step. A code can be typed into a fake website by mistake, while a key only answers the real one. It makes most sense for your email and for accounts you cannot afford to lose.",
      do: ["Check that the website supports security keys (FIDO2 or passkeys).", "Add two keys: one to use, one to keep at home as a backup."], go: recTo("About the 2FAK Security Key", () => secFix()) },
    { q: "What is a passkey?", a: "A way to sign in without a password. Your phone, computer or security key proves it is you, and there is no password that could leak or be typed into a fake website.",
      do: ["When a website offers a passkey, accept it on your own device.", "Never make one on a shared computer.", "Have a second way in, in case you lose the device."] },
  ]],
  ["Leaks and viruses", [
    { q: "My email is in a leak. How bad is it?", if: (d) => d.summary.breaches > 0, a: "It depends on what leaked with it. An address alone means more spam. A password, a card or an ID number means you should act.",
      do: ["Look at what each leak held.", "Password: change it. Card: ask the bank for a new one. ID number: watch for contracts and loans in your name.", "Expect convincing scam emails that mention that company."], go: recTo("See the leaks", () => incOpen("breaches")) },
    { q: "A virus copied passwords from my computer. What now?", if: (d) => d.summary.stealers > 0, a: "Treat every password saved on that computer as stolen. Do not change them on the same computer: the virus may still be there.",
      do: ["Use another, clean device.", "Change your email password first, then the bank, then the rest.", "Sign out everywhere, because stolen sign-ins work without a password.", "Reinstall the infected computer before you use it again."], go: recTo("See infected computers", () => incOpen("stealers")) },
    { q: "My card or bank details leaked. What do I do?", if: (d) => recBad(d, /card|bank|payment|financ/i), a: "Call your bank. It can block the card and watch the account.",
      do: ["Use the number on the back of the card, not one from a message.", "Check the payments of the last months.", "Turn on a notification for every payment."] },
    { q: "Can I get my data out of a leak?", a: "No. Once copied, it stays copied. You can make it useless, though: change what can be changed, and close accounts you do not need.",
      do: ["Change the password and turn on two-step sign-in.", "Ask the company what exactly leaked. It has to tell you.", "Delete the account if you do not use it."], go: recTo("See removal letters", () => vwTo("tools", "inc-letters")) },
    { q: "How do I keep viruses off my devices?", a: "Update, and be careful what you install. Most password-stealing viruses come with pirated programs, game cheats and fake updates.",
      do: ["Turn on automatic updates for the system, the browser and the apps.", "Install programs only from their maker or an official store.", "Never paste a command from a website because a “check” tells you to.", "Remove browser add-ons you do not use."] },
  ]],
  ["What others can find about you", [
    { q: "How do I get a page about me taken down?", if: (d) => d.summary.pages > 0, a: "Ask the website. In the EU it has to answer within a month, and Incognito writes the letter for you.",
      do: ["Mark the page Correct in the results.", "Press Request removal and send the letter.", "No answer after a month? Send the reminder, then complain to the data protection authority."], go: recTo("See pages about you", () => incOpen("mentions")) },
    { q: "Can Google and Bing stop showing a page about me?", if: (d) => d.summary.pages > 0, a: "Often, in the EU. They can hide it when someone searches for your name. The page itself stays, so ask the website as well.", do: ["Choose the page and your reasons.", "Send the ready-made request with the search engine’s own form."], go: recTo("Remove from search results", () => vwTo("tools", "inc-delist")) },
    { q: "What are data brokers, and how do I get out?", if: (d) => d.brokers.some((b) => b.status === "found"), a: "Companies that collect and sell details about people. You can ask each one to delete yours.",
      do: ["Look yourself up at a few of them at a time.", "Send the removal letter where you find your data.", "Look again after half a year: some come back."], go: recTo("Open data brokers", () => vwTo("tools", "inc-brokers")) },
    { q: "What should I do with old accounts?", if: (d) => d.summary.accounts > 20, a: "Delete the ones you do not use. Each is one more place your details can leak from.",
      do: ["Find them: upload your mailbox and see who has written to you.", "Sign in, remove your details, then delete the account.", "If you cannot get in, send the deletion letter."], go: recTo("See accounts found", () => incOpen("usernames")) },
    { q: "Should I use the same username everywhere?", if: (d) => d.targets.usernames.length > 0 && d.summary.accounts > 5, a: "Better not. One username lets anyone connect your accounts, such as a forum from years ago with your work profile.",
      do: ["Use a different name for things you want to keep apart.", "Do not put your birth year or full name in it."] },
    { q: "What does my Google account show to strangers?", if: (d) => d.summary.google > 0, a: "Your name, picture and Maps reviews can be public to anyone who knows your email. Reviews show where you go.",
      do: ["Open your Google profile and choose what others see.", "Make the calendar private.", "Go through your Maps reviews and photos."], go: recTo("See Google accounts", () => incOpen("google")) },
    { q: "What is safe to share on social media?", a: "Think about what someone could do with it: answer your security questions, guess when you are away, or pretend to be you.",
      do: ["Set your profiles to friends only.", "Leave out your birthday, address, phone number and children’s school.", "Post holiday pictures when you are back."] },
  ]],
  ["Email, messages and scams", [
    { q: "How do I spot a scam message?", a: "It hurries you, and it wants a password, a code, money or a click. Real companies do not ask for your codes.",
      do: ["Look at the address after the @, not only the name.", "Do not press the link. Open the website or app yourself.", "If a relative asks for money, call them on the number you know."] },
    { q: "I clicked a bad link or gave away my password. What now?", a: "Be quick, and start with the account you gave away.",
      do: ["Change the password on the real website and sign out everywhere.", "If it was your bank or an ID code, call the bank at once.", "Check your email settings for forwarding you did not turn on.", "Report it to the police, and in Estonia also to CERT-EE (cert@cert.ee)."] },
    { q: "How do I get fewer newsletters and less spam?", if: (d) => (d.subs?.unwanted || 0) + (d.subs?.open || 0) > 10, a: "Leave the lists of companies you know. Do not press “unsubscribe” in real spam: it tells the sender that you read it.",
      do: ["Upload your mailbox and see every list you are on.", "Unsubscribe there, or block the sender.", "Use a second address for shops and sign-ups."], go: recTo("Open newsletters", () => vwTo("scan", "inc-subs")) },
    { q: "Should I have more than one email address?", a: "Yes, two or three help. If the one for shops leaks, your bank and your main accounts are not at that address.",
      do: ["One for the bank, the state and important accounts. Give it to nobody else.", "One for shops, newsletters and forums.", "Many mail services also make extra addresses that forward to you."] },
  ]],
  ["Phone, home and travel", [
    { q: "How do I protect my phone?", a: "Your phone gets your codes and opens your email, so it deserves the best lock you have.",
      do: ["Use a code of at least 6 digits, and a fingerprint or face.", "Turn on “find my device”, so that you can erase it from afar.", "Look through which apps may use your location, contacts and microphone.", "Ask your operator for a password or PIN on your number, so that nobody else can move it."] },
    { q: "Is my home network safe?", if: (d) => d.report.tasks.some((a) => a.key.startsWith("home/") && !a.done), a: "Mostly, if the router is up to date and has its own password. Cameras and other smart devices are the usual weak spot.",
      do: ["Change the router’s administrator password.", "Use WPA3 or WPA2 with a long password.", "Put guests and smart devices on the guest network.", "Update devices, and unplug the ones that get no more updates."], go: recTo("Check the home network", () => vwTo("tools", "inc-home")) },
    { q: "Is public Wi-Fi dangerous?", a: "Less than it used to be, since most websites are encrypted. The risk is a fake sign-in page.",
      do: ["Never ignore a browser warning about a certificate.", "Do not type your email password into a Wi-Fi sign-in page.", "Use your phone’s own connection for the bank."] },
    { q: "Do I need a VPN?", a: "Usually not for security. It hides the websites you visit from the network you are on, but the VPN company sees them instead. It does not stop viruses, scams or leaks.",
      do: ["It helps on networks you do not trust.", "If you use one, choose a paid one with a good name. Free ones often sell what they see."] },
  ]],
  ["Family and habits", [
    { q: "How do I protect my children’s privacy?", a: "Share less about them, and set their accounts up together.",
      do: ["Do not post their full name, school or birthday.", "Set their profiles to private, and turn off messages from strangers.", "Agree that they come to you when something feels wrong, without getting in trouble."], go: recTo("Add a family member", () => openSettings("family")) },
    { q: "How do I help my parents avoid scams?", a: "Agree on simple rules before something happens.",
      do: ["Nobody real asks for a code by phone. Hang up and call back.", "Agree on a family word for emergencies, since voices can be faked.", "Set up two-step sign-in and updates for them."] },
    { q: "What if I lose access to everything?", a: "Prepare for it once, and a lost phone stays a small problem.",
      do: ["Keep a copy of important files on a separate drive.", "Print the backup codes of your email and password manager.", "Tell someone you trust where to find them."] },
    { q: "How often should I check?", a: "Every month is plenty for a quick scan, and every half a year for a deep one. New leaks become known all the time.",
      do: ["Turn on the weekly check and let Incognito do it.", "After a scan, look only at what is new."], go: recTo("Open scan settings", () => openSettings("checks")) },
  ]],
];
function recItem(x, first) {
  const box = el("details", undefined, "rec"), ol = el("ol"), bar = el("div", undefined, "inc-bar");
  box.append(el("summary", x.q), el("p", x.a));
  for (const s of x.do) ol.append(el("li", s));
  box.append(ol);
  if (x.go) { bar.append(incSmall(x.go[0], x.go[1], "main")); box.append(bar); }
  box.open = recOpen.has(x.q) || (first && !recShut.has(x.q));
  box.ontoggle = () => { (box.open ? recOpen : recShut).add(x.q); (box.open ? recShut : recOpen).delete(x.q); };
  return box;
}
const recStart = () => (incPerson ? `Start here: what fits ${incFirst()}’s results` : "Start here: what fits your results");
function recPaper(d) {  // the same for the PDF
  const mine = REC.flatMap(([, rows]) => rows).filter((x) => x.if?.(d)), plain = (x) => ({ q: x.q, a: x.a, do: x.do });
  return [[recStart(), mine], ...REC.map(([name, rows]) => [name, rows.filter((x) => !mine.includes(x))])].filter(([, rows]) => rows.length).map(([name, rows]) => ({ name, items: rows.map(plain) }));
}
function recDraw(box, d) {
  const mine = REC.flatMap(([, rows]) => rows).filter((x) => x.if?.(d));
  box.append(el("p", "Short answers, and what to do. Nothing here is looked up online.", "hint"));
  if (mine.length) box.append(el("h3", recStart()), ...mine.map((x, i) => recItem(x, !i)));
  for (const [name, rows] of REC) {
    const rest = rows.filter((x) => !mine.includes(x));
    if (rest.length) box.append(el("h3", name), ...rest.map((x) => recItem(x)));
  }
}
