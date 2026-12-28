"use strict";
// Your own AI assistant: connecting it in Settings, and what it suggested or prepared (private/assistant.py). Names start with ast.
const AST_CAN = [
  ["pages", "Pages about you", "Searches, reads the pages found, and suggests which are about you. You accept or refuse.", "Sees your name, the words about you, and the addresses and text of the pages found."],
  ["letters", "Removal letters", "Picks the right letter and fills it in. You read it and send it yourself.", "Sees the pages you marked Unwanted, which data brokers have your data, and which of them did not answer."],
  ["newsletters", "Newsletters", "Unsubscribes on the sender’s page when the automatic request did not work, before you have to. Only from senders you tagged Unwanted. Your assistant needs a browser of its own for this.", "Sees those senders, their unsubscribe links, and which of your email addresses each one writes to."],
  ["mails", "Mails to newsletters", "Writes to senders you tagged Unwanted and asks them to stop, also where unsubscribing did not work. It does this in your own mailbox, so connect that in your assistant first, for example with Gmail in Claude. It leaves drafts, and sends only if you tell it to.", "Sees those senders, the subject of their last mail, and which of your email addresses each one writes to. Incognito cannot see your mailbox or what your assistant does there."],
  ["brokers", "Data brokers", "Looks you up at data brokers in its own browser, writes the letters in your own mailbox, and reads there what they answered. For the letters and answers, connect your mailbox in your assistant first. It leaves drafts, and sends only if you tell it to. You decide what each finding and answer means.", "Sees your name, the words about you, your status at each company, the open requests, and the letters with your name and the email address of that mailbox. In your mailbox it reads the answers. It types your name into the search of these companies."],
  ["requests", "Removal mails", "Writes removal requests in your own mailbox: to websites with pages you marked Unwanted, to platforms with accounts you marked Old, to data brokers, and reminders to those who did not answer. It looks up their privacy address, leaves drafts, and sends only if you tell it to. What it sent is marked as sent here, and the month they have is counted. Connect your mailbox in your assistant first.", "Sees those pages and accounts, your open requests, and the letters with your name and the email address of that mailbox. For an old account also the address you used there. In your mailbox it reads the answers. Incognito cannot see your mailbox or what your assistant does there."],
];

function astPanel(d) {
  const p = el("div", undefined, "panel ast"), body = el("div"), msg = el("p"); p.dataset.part = "assistant"; msg.setAttribute("role", "status");
  const act = async (fn) => { msg.textContent = ""; try { await fn(); } catch (e) { msg.className = "error"; msg.textContent = e.message; } };
  const draw = (made = "") => {
    body.textContent = "";
    for (const [k, name, does, sees] of AST_CAN) {
      const l = el("label", undefined, "ast-can"), i = el("input"), t = el("span"); i.type = "checkbox"; i.checked = d.can[k];
      i.onchange = () => act(async () => { try { d = await post("/api/assistant/settings", { ...d.can, [k]: i.checked }); } finally { i.checked = d.can[k]; } msg.className = "hint"; msg.textContent = d.on ? "Saved. Restart your assistant to see the change." : "Saved."; });
      t.append(el("b", name), el("small", does), el("small", sees, "ast-sees")); l.append(i, t); body.append(l);
    }
    const bar = el("div", undefined, "tools"), connect = async () => {
      if (d.on && !await question({ title: "Make a new key?", text: "The key your assistant has now stops working.", ok: "Make a new key" })) return;
      await act(async () => { const x = await post("/api/assistant/connect", {}); d = x; draw(x.config); });
    };
    bar.append(btn(d.on ? "Make a new key" : "Connect", connect, d.on ? "" : "main"));
    if (d.on) bar.append(btn("Disconnect", async () => {
      if (await question({ title: "Disconnect your assistant?", text: "It can no longer ask Incognito anything. What it suggested stays until you decide.", ok: "Disconnect", danger: true })) await act(async () => { d = await post("/api/assistant/disconnect", {}); draw(); });
    }));
    body.append(el("p", d.on ? `Connected. ${d.used ? `Last used ${new Date(d.used * 1000).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}.` : "Not used yet."}` : "Not connected.", "hint"));
    if (made) {
      const code = el("textarea"); code.readOnly = true; code.rows = 13; code.value = made; code.className = "ast-code"; code.setAttribute("aria-label", "Settings for your assistant");
      body.append(el("p", "Add this to the MCP settings of your assistant, then restart it. The key in it is shown only now. Keep it to yourself: whoever has it can use the tools above on this computer."), code,
        btn("Copy", async () => { await navigator.clipboard.writeText(made); msg.className = "hint"; msg.textContent = "Copied."; }));
    }
    body.append(bar);
  };
  p.append(el("h2", "Assistant"), el("p", "Let an AI assistant that you already use help with the slow parts. It works with any assistant that supports MCP and runs on this computer. It suggests and prepares; you decide.", "hint"),
    el("p", "What it reads goes to the company that runs it, unless its AI model runs on your own computer. Your emails, phone numbers, usernames and address are replaced, for example by [email 1], except where a line below says so or they are part of a web address. It never sees your password vault or your family, and it works only on your own results."), body, msg);
  draw();
  return p;
}

// ---------- its suggestions for pages
const AST_SAYS = { me: "probably about you", not: "probably somebody else", unsure: "not sure" };
const astOf = (d, y) => (d.marks[y.url] ? null : d.advice?.[y.url]);
function astNote(y) {  // the line is there from the start, so a suggestion that comes later has its place
  const s = el("small", undefined, "ast-says");
  s.show = () => { const a = astOf(dos.d, y); s.hidden = !a; s.textContent = a ? `Your assistant: ${incYou(AST_SAYS[a.value])}. ${a.why}` : ""; };
  s.show();
  return s;
}
function astBar(rows) {  // accept them all at once
  const box = el("div", undefined, "inc-bar ast-bar");
  box.show = () => { const x = astPuts(rows); box.replaceChildren(...x); box.hidden = !x.length; };
  box.show();
  return box;
}
function astPuts(rows) {
  const of = (v) => rows.filter((y) => astOf(dos.d, y)?.value === v).map((y) => "page/" + y.url), me = of("me"), not = of("not"), out = [];
  const put = (keys, value, text) => { const b = incSmall(text, async () => { b.disabled = true; try { await dosSay(keys.filter((k) => !dos.d.marks[k.slice(5)]), value); } catch (e) { b.disabled = false; await question({ title: "Not saved", text: e.message, ok: "OK" }); } }); out.push(b); };
  if (me.length) put(me, "me", `Mark ${me.length} correct`);
  if (not.length) put(not, "not", `Mark ${not.length} false`);
  return out.length ? [el("span", "Your assistant’s suggestions:", "hint"), ...out] : [];
}
const astShow = () => document.querySelectorAll("#incognito .ast-says, #incognito .ast-bar").forEach((x) => x.show());

// ---------- what it does while the page is open: only what changed is drawn anew, so nothing you read or type moves away
const ast = { seen: {}, busy: false };
const astSeen = (now) => { ast.seen = { ...now }; };  // the whole page was drawn
async function astLive(now) {  // now: when it last changed something of each kind (live() in private/assistant.py)
  if (!now || incPerson || ast.busy) return;  // it only works for you, not for your family
  const fresh = (k) => now[k] && now[k] !== ast.seen[k];
  ast.busy = true;
  try {
    await cldLive(now.claude);
    if (fresh("mail") && !cldBusy(now.claude) && !mbx.busy) {  // once at the end, so the list does not move while you read it
      await dosFresh(); ast.seen.mail = now.mail;
      if (!incPerson) $("inc-mailbox")?.replaceWith(mbxPanel(dos.d));
    }
    if (fresh("pages") || fresh("letters")) {
      const x = await get("/api/incognito/assistant");
      if (incPerson || tab === "settings") return;
      dos.d.advice = x.advice; dos.d.drafts = x.drafts;
      if (fresh("pages")) astShow();
      if (fresh("letters")) astLetters();
      ast.seen.pages = now.pages; ast.seen.letters = now.letters;
    }
    if ((fresh("newsletters") || fresh("write") || fresh("mails")) && await nwsNews()) Object.assign(ast.seen, { newsletters: now.newsletters, write: now.write, mails: now.mails });
    const at = document.activeElement;
    if ((fresh("brokers") || fresh("requests")) && !document.querySelector("dialog[open]") && !(at?.matches("input, select, textarea") && at.closest("#inc-brokers, #inc-letters"))) {  // not while you type a note there
      await dosFresh(); ast.seen.brokers = now.brokers; ast.seen.requests = now.requests;
      if (!incPerson) $("inc-brokers")?.replaceWith(incBrokers(dos.d));
    }
  } catch { /* the next question tries again */ } finally { ast.busy = false; }
}
function astLetters() {
  const p = $("inc-letters"), old = p?.querySelector(".ast-drafts"), now = astDrafts(dos.d);
  if (old && now.length) old.replaceWith(...now); else p?.replaceWith(ltrPanel(dos.d));
}

// ---------- letters it prepared
function astDrafts(d) {
  if (!d.drafts?.length) return [];
  const box = el("div", undefined, "ast-drafts"); box.append(el("h3", `Prepared by your assistant (${d.drafts.length})`), el("p", "Read each one before you send it. None of these was sent.", "hint"));
  for (const x of d.drafts) {
    const row = el("div", undefined, "item inc-row"), t = el("span", `${LTR_KINDS[x.kind]}: ${x.title}`), acts = el("div", undefined, "acts"), page = x.copy || x.found.split("\n")[0];
    const pages = x.copy ? 1 : x.found.split("\n").filter((l) => /^https?:/.test(l)).length;
    if (page) t.append(el("small", pages > 1 ? `${page} and ${pages - 1} more` : page)); if (x.why) t.append(el("small", x.why));
    if (x.box) t.append(el("small", `A draft waits in your mailbox ${x.box} since ${ltrDay(x.time)}. Read it and press Send there.`));
    if (x.failed) t.append(el("small", `Your assistant could not write a mail: ${x.failed}. Use their form, or write to them yourself.`));
    if (x.box) t.append(el("small", x.odd ? `It is addressed to ${x.to}, which does not belong to this website. Check that address before you send it.` : `To ${x.to}`, x.odd ? "error" : ""));
    else if (x.to) t.append(el("small", `Your assistant found the address ${x.to}. ${x.odd ? "It does not belong to this website, so it was left out of the letter. Look for the right one on the website." : "Check it on their website before you send the letter."}`, x.odd ? "error" : ""));
    if (x.box) acts.append(incSmall("I sent it", async () => { try { await post(incUrl("/draft/sent"), { id: x.id }); await ltrFresh(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } }, "main"));
    acts.append(incSmall("Open the letter", () => ltrWrite(x.kind, [...d.brokers, ...d.asks].find((b) => b.id === x.bid) || null, { found: x.found, copy: x.copy, name: x.name, about: x.about, to: x.odd ? "" : x.to, lang: x.lang, show: x.show, draft: x.id, harm: x.harm || undefined }), x.box ? "" : "main"),
      incSmall("Discard", async () => { if ((x.box || x.failed) && !await question({ title: "Discard it?", text: `${x.box ? "Delete the draft in your mailbox too. " : ""}Your assistant will not write about ${pages > 1 ? "these pages" : "this page"} again. You still can.`, ok: "Discard" })) return; try { await post(incUrl("/draft/remove"), { id: x.id }); await ltrFresh(); } catch (e) { await question({ title: "Not removed", text: e.message, ok: "OK" }); } }));
    row.append(t, acts); box.append(row);
  }
  return [box];
}
