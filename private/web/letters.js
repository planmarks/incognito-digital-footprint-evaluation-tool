"use strict";
// Incognito's letters to data brokers and any other website: written here, sent by you from your own mail program. Loaded after household.js.
// Names start with ltr.
const LTR_KINDS = { erase: "Delete my data", access: "Ask what they have", both: "Ask, then delete", object: "Show less about me", remind: "Reminder", complain: "Complaint" };
const ltrDay = (t) => new Date(t * 1000).toLocaleDateString("en-GB");
const ltrNext = (b) => (b.status === "asked" && b.next && (b.late || b.refused) ? b.next : b.first || "erase");

async function ltrFresh() {  // after a letter or a status: the numbers, the report and the companies
  await dosFresh();
  $("inc-brokers")?.replaceWith(incBrokers(dos.d));
}
function ltrWhen(b) {  // the line under a company's name
  if (b.status !== "asked") return "";
  const last = b.letters[b.letters.length - 1], sent = `${last ? { erase: b.engine ? "Request" : "Letter", access: "Question", both: "Letter", object: "Objection", remind: "Reminder", complain: "Complaint" }[last.kind] : "Letter"} sent ${ltrDay(last ? last.time : b.time)}`;
  if (b.refused) return `${sent} · they refused`;
  return b.due ? `${sent} · ${b.late ? "no answer, it was due" : "answer due"} ${ltrDay(b.due)}` : sent;
}
// ---------- a request button next to a finding. Once the request is sent it is a clock with the day, so nobody sends the same one twice
const ltrAsked = (d, url) => d.asks.find((b) => b.status === "asked" && !b.engine && !b.copy && !b.leak && b.letters.some((x) => x.kind === "erase" || x.kind === "both") && (b.found.split("\n").some((x) => x.trim() === url) || b.about === "page/" + url || b.about === "account/" + url));
function ltrClock() {
  return incSvg("svg", { viewBox: "0 0 16 16", width: 15, height: 15, fill: "none", stroke: "currentColor", "stroke-width": 1.5, "stroke-linecap": "round", "aria-hidden": "true" }, incSvg("circle", { cx: 8, cy: 8, r: 6.4 }), incSvg("path", { d: "M8 4.4V8l2.4 1.6" }));
}
// find: the open request about this finding, if there is one. when: whether the button has a place there at all. dosFresh calls show() on each
function ltrAsk(name, open, find, { cls = "", title = "", when = () => true, says = () => "Requested" } = {}) {
  const b = incSmall(name, () => { const r = find(dos.d); if (!r) open(); else if (r.engine) vwTo("scan", "inc-delist"); else ltrWrite(r.next || "remind", r); }, "ltr-ask");
  b.show = () => {
    const r = find(dos.d);
    b.hidden = !r && !when(); b.classList.toggle("sent", !!r); b.classList.toggle("late", !!r?.late); if (cls) b.classList.toggle(cls, !r);
    b.replaceChildren(...(r ? [ltrClock(), r.late ? "No answer yet" : `${says(r)} ${ltrDay(r.letters[r.letters.length - 1]?.time || r.time)}`] : [name]));
    b.title = r ? `${ltrWhen(r)}. Click to see the request${r.engine ? "" : ", send a reminder or take it back"}.` : title;
  };
  b.show();
  return b;
}
async function ltrAll(rows) {  // one company after another
  let n = 0;
  for (const b of rows) { n++; if (!await ltrWrite(b.first || "erase", b, { count: `${n} of ${rows.length}: ` })) break; }  // closing the window stops; Skip goes on
}
const ltrArchive = (url, opts) => ltrAsk("Letter to the Archive", () => ltrWrite("erase", null, { copy: url }), (d) => d.asks.find((b) => b.copy === url && b.status === "asked"), opts);
const ltrLeak = (name, domain) => (/^([a-z0-9-]+\.)+[a-z][a-z0-9-]+$/i.test(domain || "") ? [ltrAsk("Ask what leaked", () => ltrWrite("access", null, { leak: name }), (d) => d.asks.find((b) => b.leak === name && b.status === "asked"))] : []);  // a list of many leaks has no company to ask
// b: the company, or nothing for a letter to any website (name), about a leak (leak) or to the Internet Archive about a page (copy)
async function ltrWrite(kind, b, { found = b?.found || "", count = "", leak = "", copy = "", name = "", about = "", to: known = "", lang = "", show = null, draft = "", harm = b?.harm || "" } = {}) {
  if (!b && !name && found) try { name = new URL(found.trim().split("\n")[0]).hostname.replace(/^www\./, ""); } catch { /* not an address: you write it */ }
  let d, no = 0, skip = false;
  const ask = () => post(incUrl("/letter"), { kind, id: b?.id || "", lang, show, found, leak, copy_of: copy, name, harm });
  try { d = await ask(); } catch (e) { await question({ title: "No letter", text: e.message, ok: "OK" }); return false; }
  const done = await openForm(count + (b ? b.name : leak ? `Ask ${d.company} what leaked` : copy ? "Old copies in the Internet Archive" : "Letter to a website"), "I sent it", (box) => {
    const msg = el("p", "", "hint"); msg.setAttribute("role", "status");
    const pick = el("div", undefined, "inc-bar"), langs = el("select"), who = el("div", undefined, "ltr-who"), acts = el("div", undefined, "inc-bar");
    const field = (label, i) => { const l = el("label", label), x = el("div", undefined, "ltr-field"); i.id = "ltr-" + label.toLowerCase().replace(/[^a-z]+/g, "-"); l.htmlFor = i.id; x.append(l, i); return x; };
    const firm = el("input"), firmRow = field("Website or company", firm); firm.maxLength = 300; firm.autocomplete = "off"; firm.value = name; firm.placeholder = "example.ee"; firmRow.hidden = !!(b || leak || copy);
    firm.onchange = () => { name = firm.value; again(); };
    const to = el("input"), subject = el("input"), body = el("textarea"), where = el("textarea");
    to.type = "email"; to.autocomplete = "off"; to.placeholder = leak ? "The privacy address from their website" : b && !b.removal ? "Not known: look for it on their website and write it here" : "Not known: use their form, or write the address here"; subject.maxLength = 200; subject.autocomplete = "off"; body.rows = 14; body.maxLength = 12000;
    where.rows = 2; where.maxLength = 3000; where.value = found; where.placeholder = leak ? "Leave empty, or write what you want to know most" : "For example the address of the page about you, or “my mobile number on my profile”";
    langs.setAttribute("aria-label", "Language");
    for (const [v, t] of [["en", "English"], ["et", "Estonian"]]) langs.append(Object.assign(el("option", t), { value: v }));
    const fill = () => {
      subject.value = d.subject; body.value = d.body; langs.value = d.lang; langs.disabled = kind === "complain" || !!(copy || b?.copy);
      toRow.hidden = mail.hidden = toCopy.hidden = kind === "complain"; form.textContent = kind === "complain" ? "Open the Inspectorate's form" : leak || !b?.removal ? "Open their website" : "Open their form"; form.href = d.form || "#"; form.hidden = !d.form;
      hint.textContent = kind === "complain" ? "For Estonia's Data Protection Inspectorate, in Estonian. Use their form, or save this as a document, sign it digitally and send it to info@aki.ee with your letters attached."
        : leak ? "Look for a privacy address in the privacy policy on their website and write it below. Then open the letter in your mail program and press Send there. Come back and press “I sent it”: the month they have is counted from then."
        : copy ? "The Archive's help page asks for requests at this address. It looks at each one and promises nothing beforehand. Open the letter in your mail program, press Send there, then come back and press “I sent it”."
        : kind === "object" ? "They may keep showing your name and role in a company, because the business register is public. This letter asks them to hide the rest. If your private email or phone is the company's contact in the register, change it there first, or it comes back. Open the letter in your mail program, press Send there, then come back and press “I sent it”."
        : "Nothing is sent from here. Open it in your mail program and press Send there. Then come back and press “I sent it”.";
      harmRow.hidden = kind !== "object";
      early.hidden = !(b?.due && !b.late && (kind === "remind" || kind === "complain"));
    };
    const again = async () => {
      const mine = ++no;
      try { const x = await ask(); if (mine !== no) return; d = x; fill(); msg.textContent = ""; } catch (e) { msg.className = "error"; msg.textContent = e.message; }
    };
    const early = el("p", b?.due ? `This is early: they have until ${ltrDay(b.due)} to answer.` : "", "error"), hint = el("p", "", "hint"), toRow = field("To", to), mail = el("a", "Open in my mail program", "inc-pill ltr-mail"), form = incLink("", "#");
    if (b) {
      const first = b.register ? ["object", "erase", "access"] : ["both", "erase", "access"], kinds = b.engine ? ["complain"] : b.status === "asked" ? ["remind", "complain", ...first] : first;
      for (const k of kinds) {
        const c = btn(LTR_KINDS[k], () => { kind = k; pick.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", String(x === c))); again(); }, "chip");
        c.setAttribute("aria-pressed", String(k === kind)); pick.append(c);
      }
    }
    pick.append(langs);
    langs.onchange = () => { lang = langs.value; again(); };
    for (const c of d.choices) {
      const l = el("label", undefined, "check"), i = el("input"); i.type = "checkbox"; i.checked = c.on; i.value = c.value;
      i.onchange = () => { show = [...who.querySelectorAll("input:checked")].map((x) => x.value); again(); };
      l.append(i, " " + c.value); who.append(l);
    }
    where.onchange = () => { found = where.value; again(); };
    const why = el("textarea"), harmRow = field("How it harms you", why); why.rows = 3; why.maxLength = 3000; why.value = harm; why.onchange = () => { harm = why.value; again(); };
    why.placeholder = "In the language of the letter, for example: my home is the company's address, and strangers have come to the door. Without your own reasons they refuse more easily";
    mail.onclick = () => {
      const start = `mailto:${encodeURIComponent(to.value.trim()).replace("%40", "@")}?subject=${encodeURIComponent(subject.value)}`, whole = `${start}&body=${encodeURIComponent(body.value.replace(/\n/g, "\r\n"))}`;
      const long = whole.length > 2000 && /Windows/.test(navigator.userAgent);  // browsers on Windows drop a longer link without a word
      mail.href = long ? start : whole;
      if (long) navigator.clipboard.writeText(body.value).then(() => { msg.className = "hint"; msg.textContent = "The letter is too long to hand over on Windows, so it was copied. Paste it into the mail that opens."; }, () => { msg.className = "error"; msg.textContent = "The letter is too long to hand over on Windows. Press “Copy the text” and paste it into the mail."; });
    };
    mail.href = "mailto:";
    const copyIt = (name, what) => incSmall(name, async () => { await navigator.clipboard.writeText(what()); msg.className = "hint"; msg.textContent = "Copied."; });
    acts.append(mail, copyIt("Copy the text", () => body.value), copyIt("Copy the subject", () => subject.value), form);
    const toCopy = copyIt("Copy the address", () => to.value); acts.append(toCopy);
    to.value = d.to || known;
    const more = el("details"); more.append(el("summary", "Details of you in the letter"), el("p", "Give only what they need to find you. What you tick is told to the company.", "hint"), who);
    if (count) acts.append(incSmall("Skip this one", () => { skip = true; $("form").close(); }));
    const whereRow = field(leak ? "Anything to add" : "What you found, and where", where); whereRow.hidden = !!(copy || b?.copy);
    box.append(pick, early, hint, firmRow, toRow, field("Subject", subject), harmRow, whereRow, more, field("Letter", body), acts, msg);
    fill();
    if (b?.status === "asked") box.append(ltrPast(b));
    return () => ({ to: to.value.trim(), name: firm.value.trim() });
  }, async (read) => {
    const x = read();
    await post(incUrl("/letter/sent"), { id: b?.id || "", kind, to: kind === "complain" ? "" : x.to, name: x.name, found, leak, copy_of: copy, about, draft, harm: kind === "object" ? harm : "", lang: d.lang, show: d.choices.filter((c) => c.on).map((c) => c.value) });
    return true;
  });
  if (done) await ltrFresh();
  return done || skip;
}
function ltrPast(b) {  // what was sent before, and what to do if they asked for more time
  const box = el("div", undefined, "ltr-past"), l = el("label", undefined, "check"), i = el("input");
  box.append(el("h3", "Until now"));
  for (const x of b.letters) box.append(el("p", `${ltrDay(x.time)}: ${b.engine && x.kind === "erase" ? "Request" : LTR_KINDS[x.kind]}${x.to ? ", to " + x.to : ""}`, "hint"));
  const act = async (path, body) => { try { await post(incUrl(path), body); $("form").close(); await ltrFresh(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } };
  i.type = "checkbox"; i.checked = b.more; i.onchange = () => act("/letter/more", { id: b.id, yes: i.checked });
  l.append(i, " They wrote that they need more time (up to two more months)");
  box.append(l);
  if (b.letters.length) box.append(incSmall("Take back the last letter", () => act("/letter/undo", { id: b.id })));
  return box;
}

// ---------- what your assistant says about a company: listed there, a draft in your mailbox, what they answered (private/firms.py). You decide
const LTR_SAYS = {  // [what it says, buttons: [name, what is saved]]
  listed: ["You seem to be listed here.", [["Yes, that is me", "found"], ["Not me", "none"]]], absent: ["You do not seem to be listed here.", [["Mark as nothing found", "none"]]], unsure: ["It could not tell.", []],
  removed: ["They write that your data is deleted.", [["Mark as removed", "removed"]]], nothing: ["They write that they have nothing about you.", [["Mark as nothing found", "none"]]],
  partly: ["They keep some of your data.", [["That is enough", "removed"], ["Not enough", "refused"]]], more_time: ["They need more time.", [["Give them two more months", "more"]]],
  limited: ["They hid part of it. The rest is public by law.", [["Mark as public by law", "public"], ["Not enough", "refused"]]],
  needs_more: ["They want to know something first. Answer from the address you wrote from. Do not send a copy of your ID if another way will do.", []],
  refused: ["They refuse.", [["Prepare a complaint", "refused"], ["It is public by law", "public"]]], bounced: ["Your letter did not arrive.", [["Take the letter back", "undo"]]],
};
const ltrNeeds = (b) => !!(b.answer || b.draft || (b.advice && b.advice.value !== "unsure"));  // something for you to decide or send
async function ltrDecide(b, what) {
  try {
    if (b.advice && !b.answer && what === "none") await post(incUrl("/broker"), { id: b.id, status: "none", note: b.note }); else await post(incUrl("/firm/decide"), { id: b.id, what });
    await ltrFresh();
    const now = [...dos.d.brokers, ...dos.d.asks].find((x) => x.id === b.id);
    if (what === "refused" && now) await ltrWrite("complain", now);
  } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
}
async function ltrSentDrafts(rows) {
  try { await post(incUrl("/firm/sent"), { ids: rows.map((b) => b.id) }); await ltrFresh(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
}
function ltrSaid(b) {
  const out = [], line = (cls = "") => { const x = el("div", undefined, "ltr-said " + cls); out.push(x); return x; };
  for (const a of [b.advice, b.answer]) {
    if (!a || a.off) continue;
    const x = line(), [text, ways] = LTR_SAYS[a.value], s = el("span", `Your assistant: ${text} `);
    s.append(el("small", a.why)); x.append(s);
    if (a.url) x.append(incLink("Open the page", a.url));
    for (const [name, what] of ways) if (what !== "public" || b.register) x.append(incSmall(name, () => ltrDecide(b, what)));
    if (a !== b.advice || a.value === "absent") x.append(incSmall(a.value === "needs_more" ? "Done" : "Ignore", () => ltrDecide(b, "drop")));
  }
  if (b.draft) { const x = line(); x.append(el("span", `A draft of your letter waits in your mailbox ${b.draft.box} since ${ltrDay(b.draft.time)}. ${b.draft.odd ? `It is addressed to ${b.draft.to}, which does not belong to this company: check that first. Then` : "Read it and"} press Send there.`), incSmall("I sent it", () => ltrSentDrafts([b]), "main")); }
  if (b.nomail && (["", "found"].includes(b.status) || b.late)) line().append(el("span", `A mail to ${b.to || "them"} did not work: ${b.nomail}. ${b.removal ? "Use their form instead." : "Look for another address on their website."}`));
  return out;
}
const LTR_ASK = [
  ["Write to websites, platforms and the rest", "Use Incognito to write my removal requests from my Gmail. Show me the list first, then leave drafts."],
  ["Write and send", "Use Incognito to write my removal requests from my Gmail. Show me the list first, then send them."],
  ["Read the answers", "Use Incognito to look for answers to my removal requests in my Gmail."]];
function ltrHelp(tick = "Data brokers", needs = "It needs a browser to look you up, and your mailbox to write and read.", rows = null) {  // what to say to an assistant that is connected in Settings
  const box = el("details", undefined, "ltr-help"); rows ||= [
    ["Look me up", "Use Incognito to look me up at the data brokers."],
    ["Write the letters", "Use Incognito to write to the data brokers from my Gmail. Leave drafts."],
    ["Read the answers", "Use Incognito to look for answers to my removal requests in my Gmail."]];
  box.append(el("summary", "Let your assistant do this"), el("p", "For an assistant connected in Settings, Assistant, with “" + tick + "” ticked. " + needs + " Say to it:", "hint"));
  for (const [name, text] of rows) { const x = el("div", undefined, "item inc-row"), t = el("span", name); t.append(el("small", text)); x.append(t, incSmall("Copy", async (ev) => { const c = ev.currentTarget; await navigator.clipboard.writeText(text); c.textContent = "Copied"; })); box.append(x); }
  return box;
}

// ---------- letters to everyone who is not in the list of data brokers
function ltrPanel(d) {
  const p = el("section", undefined, "panel hh"), bar = el("div", undefined, "inc-bar"), asks = d.asks.filter((b) => !b.engine), open = asks.filter((b) => b.status !== "done"), done = asks.filter((b) => b.status === "done"), late = open.filter((b) => b.late).length;
  p.id = "inc-letters";
  bar.append(incSmall("Write a letter", () => ltrWrite("erase")));
  p.append(vwHead("Removal letters to other websites", incYou("Ask any website or company to delete your data. They have one month to answer, and it is tracked here.")), bar);
  if (late) p.append(el("p", `${late === 1 ? "1 has" : late + " have"} not answered in time.`, "error"));
  const settle = async (b, what) => { try { await post(incUrl("/letter/settle"), { id: b.id, what }); await ltrFresh(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } };
  const line = (b) => {
    const x = el("div", undefined, "item inc-row"), t = el("span", b.name), about = b.copy ? "copies of " + b.copy : b.leak ? "what leaked" : b.found.split("\n")[0], acts = el("div", undefined, "acts");
    t.append(el("small", b.status === "done" ? `Closed ${ltrDay(b.closed)}` : ltrWhen(b), b.late ? "hh-bad" : "")); if (about) t.append(el("small", about));
    if (b.status === "done") acts.append(incSmall("Open again", () => settle(b, "asked")), incSmall("Delete", async () => { if (await question({ title: "Delete it from the list?", text: `The dates of your letters to ${b.name} are deleted here. The letters in your mail program stay.`, ok: "Delete", danger: true })) await settle(b, "delete"); }));
    else acts.append(incSmall((b.late || b.refused) && b.next === "complain" ? "Complain" : b.late ? "Send a reminder" : "Letters", () => ltrWrite(b.next || "remind", b), b.late || b.refused ? "main" : ""), incSmall("They did it", () => settle(b, "done")));
    x.append(t, acts, ...ltrSaid(b)); return x;
  };
  p.append(cldBar("letters"), ...astDrafts(d));
  if (!incPerson) p.append(ltrHelp("Removal mails", "It writes about pages you marked Unwanted and accounts you marked Old, and looks up the privacy address of each website.", LTR_ASK));
  p.append(...open.sort((a, b) => b.late - a.late || (a.due || 9e12) - (b.due || 9e12)).map(line));
  if (done.length) { const x = el("details"); x.append(el("summary", `Closed (${done.length})`), ...done.map(line)); p.append(x); }
  return vwFold(p, open.length > 0 || !!d.drafts?.length);
}
