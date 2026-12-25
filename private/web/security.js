"use strict";
// The Privacy Score in the sidebar, the score of each password in the vault, and "Fix Security". Names start with sec.
const SEC_KEY = "https://store.muru.global/2fak";

// a score from 0 to 100 as a word and a color. The word is always shown, so the color is never the only sign
const secLevel = (n, words = ["At risk", "Fair", "Good"]) => (n >= 80 ? ["good", words[2]] : n >= 50 ? ["fair", words[1]] : ["poor", words[0]]);
function secBar(n, tone) {
  const track = el("span", undefined, "sec-bar " + tone), fill = el("span");
  fill.style.width = n + "%"; track.append(fill); track.setAttribute("aria-hidden", "true");
  return track;
}

// ---------- Fix Security: shown where a leaked password is
function secTip(cls = "") {
  const b = btn("Fix Security", secFix, ("fix-tip " + cls).trim());
  b.title = "What to do about leaked passwords"; b.hidden = !dos.d.summary.passwords;
  return b;
}
function secFix() {
  return openForm("Fix Security", "Buy Now", (box) => {
    const n = dos.d?.summary.passwords || 0, ol = el("ol", undefined, "sec-steps"), card = el("div", undefined, "sec-key"), list = el("ul");
    const step = (title, text, ...more) => { const x = el("li"); x.append(el("b", title), el("span", text), ...more); ol.append(x); };
    step("Change the leaked passwords", n ? `${n === 1 ? "One password in your vault has" : `${n} passwords in your vault have`} leaked. A new password stops anyone who has the old one.` : "A new password stops anyone who has the old one.",
      btn("See which ones", () => { $("form").close(); incOpen("passwords"); }, "link"));
    step("Turn on two-step sign-in", "Then a password alone is not enough to get in. Start with your email, because it can reset all the others.");
    step("Use a security key for the second step", "Codes can be typed into a fake website. A security key only answers the real one.");
    for (const t of ["Plug it into a USB-A port and tap the button to sign in", "Works with Google, Microsoft, GitHub and hundreds of other services", "Two keys in the package: one to use and one as a backup", "Open-source hardware and firmware, made in Estonia"]) list.append(el("li", t));
    card.append(el("b", "2FAK Security Key"), el("small", "by MURU GLOBAL, the maker of Incognito", "hint"), list);
    box.append(ol, card, el("p", "Buy Now opens store.muru.global in a new tab. Nothing about you or your results is sent there.", "hint"));
    return () => null;
  }, async () => { window.open(SEC_KEY, "_blank", "noopener,noreferrer"); return true; });
}

// ---------- the Privacy Score of the person whose results are shown
const SEC_GO = { passwords: () => incOpen("passwords"), stealers: () => incOpen("stealers"), breaches: () => incOpen("breaches"), google: () => incOpen("google"), mentions: () => incOpen("mentions"),
  accounts: () => incOpen(dos.d.results.usernames ? "usernames" : "accounts"), brokers: () => vwTo("tools", "inc-brokers") };
const secName = () => "Privacy Score" + (incPerson ? " of " + incFirst() : "");
function secMeter() {  // above the table of contents
  const s = dos.d?.score, b = btn("", secWhy, "sec-meter"), top = el("span", undefined, "sec-top");
  if (!s) return "";
  b.append(el("span", secName(), "toc-head"));
  if (s.value === null) { b.append(el("span", "–", "sec-num"), el("small", "Run a scan to get it")); b.title = "How it is worked out"; return b; }
  const [tone, word] = secLevel(s.value);
  top.append(el("span", String(s.value), "sec-num"), el("span", "of 100"), el("span", word, "sec-word " + tone));
  b.append(top, secBar(s.value, tone));
  if (s.done < s.checks) b.append(el("small", `From ${s.done} of ${s.checks} checks`));
  b.title = "What lowers it, and how to raise it";
  return b;
}
function secWhy() {
  const s = dos.d.score;
  return openForm(secName() + (s.value === null ? "" : `: ${s.value} of 100`), "OK", (box) => {
    if (s.value !== null) box.append(secBar(s.value, secLevel(s.value)[0]));
    box.append(el("p", s.value === null ? "It starts at 100 and goes down for what the checks find. Run a scan first." : "It starts at 100 and goes down for what the checks found. The biggest losses come first, so that is where to begin.", "hint"));
    for (const x of [...s.parts].sort((a, b) => b.lost - a.lost || b.done - a.done)) {
      const row = el("div", undefined, "item inc-row sec-row"), t = el("span", incYou(x.name));
      t.append(el("small", !x.done ? "Not checked yet" : x.lost ? incYou(x.text) : "Nothing found that lowers it"));
      row.append(t, el("b", !x.done ? "–" : x.lost ? "−" + x.lost : "0"), incSmall(x.done ? "Look" : "Go there", () => { $("form").close(); SEC_GO[x.key](); }));
      box.append(row);
    }
    box.append(el("p", "To raise it: change leaked passwords in the vault and check again, mark what is not yours as False, have pages and accounts removed, and tick off what you did in the report. What was not checked is not counted. It is a rule of thumb, worked out on this computer.", "hint"));
    return () => null;
  }, async () => true);
}

// ---------- how strong a password is: roughly how many guesses it takes. Worked out here in the page and never saved
const SEC_WORDS = ("password passwort parool salasana salasona passord kennwort admin administrator root user guest login welcome letmein master secret access hello iloveyou love lovely sunshine princess prince dragon monkey " +
  "football baseball basketball soccer hockey superman batman spiderman pokemon starwars matrix ninja shadow hunter killer tiger lion eagle wolf bear horse kitty puppy flower summer winter spring autumn january february march april june july " +
  "august september october november december monday tuesday wednesday thursday friday saturday sunday michael jennifer jessica daniel thomas george robert andrew joshua matthew charlie ashley amanda nicole maria anna martin peter kristjan " +
  "mustang ferrari porsche mercedes yamaha harley freedom whatever trustno computer internet google facebook apple samsung windows cheese cookie chocolate orange banana pepper ginger silver golden diamond purple yellow black white green " +
  "changeme default test temp pass money lucky happy angel baby jesus london paris tallinn tartu eesti estonia kallis armastus suvi talv kevad home family school work").split(" ");
const SEC_ROWS = ["abcdefghijklmnopqrstuvwxyz", "01234567890", "qwertyuiop", "qwertzuiop", "asdfghjkl", "zxcvbnm", "1qaz2wsx3edc4rfv5tgb6yhn", "1q2w3e4r5t6y7u8i9o0p"].flatMap((r) => [r, [...r].reverse().join("")]);
const secPlain = (s) => s.toLowerCase().replace(/[@4310$57!]/g, (c) => ({ "@": "a", 4: "a", 3: "e", 1: "i", 0: "o", $: "s", 5: "s", 7: "t", "!": "i" })[c]);
function secBits(pw, near = []) {
  const low = pw.toLowerCase(), plain = secPlain(pw), cost = [];
  if (low.length !== pw.length) return Math.min(pw.length, 40) * 4;  // rare letters that change their length
  const mixed = Math.log2((/[a-z]/.test(pw) ? 26 : 0) + (/[A-Z]/.test(pw) ? 26 : 0) || 26);
  for (const m of pw.matchAll(/[a-z]+|[^a-z]/gi)) {  // what each character adds when nothing about it is known
    const x = m[0], letters = /[a-z]/i.test(x[0]), v = (x.match(/[aeiouy]/gi) || []).length / x.length;
    const word = letters && x.length > 3 && v >= 0.2 && v <= 0.65 && /^(?:[A-Z]?[a-z]+|[A-Z]+)$/.test(x);  // reads like a word: far easier to guess than random letters
    for (let i = 0; i < x.length; i++) cost.push(!letters ? (/\d/.test(x) ? 3.3 : 5) : word ? (i ? 2.6 : 4.7) : mixed);
  }
  let bits = 0;
  for (let i = 0; i < pw.length;) {
    let len = 1, b = cost[i];
    const take = (n, c) => { if (n > len && c < cost.slice(i, i + n).reduce((s, x) => s + x, 0)) { len = n; b = c; } };
    for (const [words, c] of [[near, 4], [SEC_WORDS, 9]]) for (const w of words) if (low.startsWith(w, i) || plain.startsWith(w, i)) take(w.length, c + (/[A-Z]/.test(pw.slice(i, i + w.length)) ? 1 : 0) + (low.startsWith(w, i) ? 0 : 1.5));
    for (const r of SEC_ROWS) { let n = 3; while (i + n <= pw.length && r.includes(low.slice(i, i + n))) n++; if (n > 3) take(n - 1, 5); }
    const same = low.slice(i).match(/^(.)\1{2,}/), again = low.slice(i).match(/^(.{2,12}?)\1+/);
    if (same) take(same[0].length, 5 + Math.log2(same[0].length));
    if (again && !same) take(again[0].length, cost.slice(i, i + again[1].length).reduce((s, x) => s + x, 0) + 2);
    if (/^(19|20)\d\d/.test(low.slice(i))) take(4, 6);
    bits += b; i += len;
  }
  return bits;
}
const secNear = (where) => [...new Set(where.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((x) => x.length > 2 && !/^(www|https?|com|net|org)$/.test(x)))];
function secPassword(pw, { where = "", twice = 0, leak = null } = {}) {  // {score, tone, word, why}
  const near = secNear(where), low = pw.toLowerCase(), plain = secPlain(pw), why = [];
  let n = Math.min(100, Math.round(secBits(pw, near) * 1.35));
  const cap = (max, text) => { if (n > max) n = max; why.push(text); };
  if (leak) { if (leak.count > 0) cap(5, "It is in the lists of leaked passwords: change it"); else if (leak.sure) cap(15, leak.say + ": change it"); else cap(45, leak.say); }
  if (twice > 1) cap(35, `Used in ${twice} lines: one leak opens them all`);
  if (pw.length < 8) cap(30, "Too short: use at least 12 characters"); else if (pw.length < 12 && n < 80) why.push("Longer is stronger: use at least 12 characters");
  if (near.some((w) => low.includes(w) || plain.includes(w))) why.push("It has the name of the website, or of you, in it");
  else if (n < 80 && SEC_WORDS.some((w) => w.length > 3 && (low.includes(w) || plain.includes(w)))) why.push("It has a very common word in it");
  if (n < 50 && !why.length) why.push("Easy to guess: use four or more random words, or let a password manager make one");
  const [tone, word] = secLevel(n, ["Weak", "Fair", "Strong"]);
  return { score: n, tone, word: leak && (leak.count > 0 || leak.sure) ? "Leaked" : word, why: why.join(". ") };
}
