"use strict";
// Incognito's newsletters: senders whose mails can be unsubscribed from, found while mailbox.js reads the mailbox file. You tag each
// one Keep or Unwanted, and leave the unwanted ones. Loaded after delist.js. Names start with nws.
const nws = { d: null, box: null, show: "", q: "", to: "", step: "", more: 30, busy: false, stop: false, note: "", bad: false };
const NWS_SAYS = /unsubscri|\bopt(?:ing)?[ -]?out\b|loobu|t[üu]hista.{0,30}(?:tellimus|uudiskir)|ei soovi.{0,60}(?:uudiskir|kirju|pakkumi)|отпис|abmelden|abbestell|(?:peruuta|lopeta).{0,20}tilau|avregistrera|avsluta.{0,20}prenumeration|désinscri|désabonn/i;
const NWS_LINK = /unsub|opt-?out|loobu|abmeld|desinscri|desabon/i, NWS_HERE = /\b(?:here|link|click|hier|ici)\b|siit|siin|siia|sellel|здесь|тут|сюда|ссылк|tästä|tässä|här/i;
const NWS_NOT = /privacy|\bterms\b|\bhelp\b|support|\bfaq|contact us|cookie|view (?:it |this )?(?:in|online)|privaatsus|tingimus|конфиденциальн|datenschutz|impressum|tietosuoja|integritet|confidentialité/i;  // links that often stand next to the right one
const NWS_PEOPLE = /@(?:gmail|googlemail|outlook|hotmail|live|msn|yahoo|ymail|icloud|me|mac|aol|gmx|web|proton|protonmail|pm|yandex|ya|mail|bk|list|inbox|rambler|hot|online|neti|zoho)\.(?:com|net|de|me|ru|ee|lv|fr|co\.uk)$/;

// ---------- reading the mailbox: the header lines first, the text only if they hold no link
const nwsOne = (t) => { const all = [...new Set(t.toLowerCase().match(/[\w.+-]{1,64}@[a-z0-9.-]{3,120}/g) || [])]; return all.length === 1 ? all[0] : ""; };
function nwsHead(get1, text, x, subs) {  // -> the sender, if the text of this mail should be looked through
  const said = get1("List-Unsubscribe"), ways = (said.match(/<[^>]{5,4200}>/g) || [said]).map((w) => w.replace(/[<>\s]/g, "")).filter((w) => w.length <= 4000);
  const link = ways.find((w) => /^https:/i.test(w)) || ways.find((w) => /^http:/i.test(w)) || "", mail = ways.find((w) => /^mailto:/i.test(w)) || "", head = !!(link || mail);
  if (!head && (NWS_PEOPLE.test(x.sender) || /^(re|fw|fwd|vs|edasi)\s*:/i.test(x.subject))) return null;  // a letter from a person, or one that quotes a newsletter
  const sender = x.sender.replace(/\+[^@]*/, ""), to = nwsOne(get1("To")) || nwsOne(get1("Delivered-To")), key = sender + "|" + to;  // each address of yours has its own subscription
  const s = subs.get(key) || { sender, to, name: "", subject: "", n: 0, first: x.day, last: x.day, at: "", forged: false, post: "", link: "", mail: "", alt: "", altAt: "", looked: "", head: false, tries: 0 };
  subs.set(key, s);
  s.n++; if (x.day < s.first) s.first = x.day; if (x.day >= s.last) Object.assign(s, { last: x.day, name: x.name || s.name, subject: x.subject });
  if (head) {
    if (s.head && x.day < s.at) return null;
    const dkim = (text.match(/^Authentication-Results:.*$/gim) || []).join(" ");
    Object.assign(s, { head: true, at: x.day, link, mail, post: /^https:/i.test(link) && /List-Unsubscribe=One-Click/i.test(get1("List-Unsubscribe-Post")) ? link : "", forged: /dkim=/i.test(dkim) && !/dkim=pass/i.test(dkim) });
    if (s.looked && Date.parse(x.day) - Date.parse(s.looked) < 30 * 864e5) return null;
    s.looked = x.day;  // the text often has a page for people, for when the link in the header does not work
    return s;
  }
  if (s.head || (s.at ? Date.parse(x.day) - Date.parse(s.at) < 30 * 864e5 : s.tries >= 8)) return null;
  s.tries++;
  return s;
}
function nwsBody(s, day, plain, html) {  // the newest link counts
  if (day < (s.head ? s.altAt : s.at)) return;
  const link = nwsFind(plain, html);
  if (!link || link.length > 4000) return;
  if (s.head) Object.assign(s, { alt: link, altAt: day }); else Object.assign(s, { link, at: day });
}
const nwsHome = (u) => /^https?:\/\/[^/?#]+\/?$/i.test(u) && !NWS_LINK.test(u);  // the front page of a website is never the place
function nwsSentence(a) {  // the words of the sentence a link stands in, up to the links next to it
  const link = (n) => n.nodeType === 1 && (n.matches("a[href]") || n.querySelector("a[href]"));
  const side = (way) => { let t = "", n = a[way]; for (; n && !link(n); n = n[way]) t = way === "nextSibling" ? t + n.textContent : n.textContent + t; return [t.replace(/\s+/g, " "), !!n]; };
  const [before, shared] = side("previousSibling"), [after] = side("nextSibling");
  return before.split(shared ? /[.!?] |[,;|]| (?:or|and|või|ja|или|и|oder|und|ou|et|eller|och|tai) / : /[.!?] /).pop() + " " + a.textContent + " " + after.split(/[.!?](?: |$)/)[0];  // “here to unsubscribe or here for the shop”
}
function nwsFind(plain, html) {  // the unsubscribe link in the text of a mail. The page made here is never shown and loads nothing
  let best = "", most = 0;
  if (html && (NWS_SAYS.test(html) || NWS_LINK.test(html) || /&(?:#|\w+uml;)/.test(html))) {
    for (const a of mbxDoc(html).querySelectorAll("a[href], area[href]")) {
      const u = a.getAttribute("href").trim(), t = (a.textContent + " " + (a.title || "") + " " + [...a.querySelectorAll("img[alt]")].map((i) => i.alt).join(" ")).replace(/\s+/g, " ").trim();
      if (!/^https?:\/\//i.test(u) || nwsHome(u)) continue;
      const w = (a.parentElement?.textContent || "").replace(/\s+/g, " "), known = NWS_LINK.test(u);
      let n = known ? 1 : 0;
      if (t.length < 200 && NWS_SAYS.test(t)) n = 3;
      else if (t.length < 60 && NWS_HERE.test(t) && w.length < 500 && NWS_SAYS.test(w)) n = NWS_SAYS.test(nwsSentence(a)) ? 2 + (500 - w.length) / 1000 : Math.max(n, 0.8);  // “click here”: the shorter the text around it, the surer
      if (!known && NWS_NOT.test(t)) n -= 2.5;  // “privacy policy and how to opt out”
      if (n > 0 && n >= most) { best = u; most = n; }
    }
  }
  if (best) return best;
  for (const m of plain.matchAll(/https?:\/\/[^\s<>"')\]]+/gi)) {
    if (nwsHome(m[0])) continue;
    const before = plain.slice(Math.max(0, m.index - 160), m.index).split(/https?:\/\/\S+/i).pop().replace(/\s+/g, " "), near = before.split(/[.!?] /).pop();
    const n = NWS_LINK.test(m[0]) ? 3 : NWS_NOT.test(near) ? 0 : NWS_SAYS.test(near) ? 2 : NWS_SAYS.test(before) ? 1 : 0;
    if (n && n >= most) { best = m[0]; most = n; }
  }
  return best;
}
function nwsOwner(subs) {  // whose mailbox it is: the address most newsletters went to
  const n = {};
  for (const s of subs.values()) if (s.at && s.to) n[s.to] = (n[s.to] || 0) + s.n;
  return (Object.entries(n).sort((a, b) => b[1] - a[1])[0]?.[0] || "").slice(0, 320);
}
const nwsList = (subs) => [...subs.values()].filter((s) => s.at).sort((a, b) => (a.last < b.last ? 1 : -1)).slice(0, 10000).map(({ head: _, tries: __, looked: ___, altAt: ____, ...s }) => ({ ...s, sender: s.sender.slice(0, 320), name: s.name.slice(0, 300), subject: s.subject.slice(0, 1000) }));
async function nwsSend(all, who) {  // -> how many are in the list now
  let total = who === incPerson && nws.d ? nws.d.items.length : 0;
  for (let i = 0; i < all.length;) {
    const some = []; let size = 0;
    while (i < all.length && size < 700000 && some.length < 4000) { size += JSON.stringify(all[i]).length; some.push(all[i++]); }
    total = (await post(incUrl("/subs", who), { items: some })).subs;
  }
  return total;
}

// ---------- the panel
const NWS_LISTS = [["", "Not decided"], ["unwanted", "Unwanted"], ["stuck", "Couldn’t"], ["keep", "Keep"], ["closed", "Closed"], ["done", "Unsubscribed"]];
const nwsIn = (x) => (x.tag !== "unwanted" ? x.tag : x.done ? (x.how === "block" ? "closed" : "done") : x.fail ? (x.quiet ? "closed" : "stuck") : "unwanted");  // as _place in newsletters.py
const NWS_STEPS = [["page", "Open a page"], ["mail", "Write a mail"], ["block", "Only blocking is left"]];
function nwsPanel() {
  nws.box = el("section", undefined, "panel hh nws"); nws.box.id = "inc-subs";
  if (nws.who !== incPerson) Object.assign(nws, { who: incPerson, d: null, show: "", q: "", to: "", step: "", more: 30, note: nws.busy ? nws.note : "", bad: false });
  nws.box.append(vwHead("Newsletters", skLine()), skWait(skRows(4))); vwFold(nws.box);
  nwsLoad();
  return nws.box;
}
async function nwsLoad() {
  const box = nws.box, who = incPerson;
  let d;
  try { d = await get(incUrl("/subs", who)); } catch (e) { if (nws.box === box) box.replaceChildren(vwHead("Newsletters", el("p", e.message, "error"))); vwFold(box); return; }
  if (nws.box !== box || who !== incPerson) return;
  if (!nws.d && !d.items.some((x) => !nwsIn(x)) && d.items.some((x) => nwsIn(x) === "unwanted")) nws.show = "unwanted";
  nws.d = d; nwsDraw();
}
async function nwsNews() {  // your assistant left some: only their rows change. -> false: not now, ask again later
  const box = nws.box, who = incPerson;
  if (!nws.d || nws.busy) return false;
  const { items } = await get(incUrl("/subs", who));
  if (nws.box !== box || who !== incPerson || nws.busy) return false;
  const have = new Map(nws.d.items.map((x) => [x.id, x]));
  if (items.length !== have.size || !items.every((x) => have.has(x.id))) { nws.d.items = items; nwsDraw(); return true; }
  for (const x of items) {
    const was = have.get(x.id), tag = was.tag;  // a tag is only yours to change
    if (JSON.stringify({ ...x, tag }) === JSON.stringify({ ...was, tag })) continue;
    for (const k of Object.keys(was)) delete was[k];
    Object.assign(was, x, { tag });
    const row = [...box.querySelectorAll("[data-sub]")].find((r) => r.dataset.sub === x.id);
    row?.replaceWith(nwsRow(was, nws.count));
  }
  nws.count?.();
  return true;
}
function nwsDraw() {
  const box = nws.box, all = nws.d.items, bar = el("div", undefined, "inc-bar"), foot = el("div", undefined, "inc-bar foot"), list = el("div");
  const about = (all.length ? incYou("Senders in your mailboxes that let you unsubscribe. Tag each one, then leave the unwanted ones.") : "Which newsletters and other regular mails can be stopped?"), head = vwHead("Newsletters", about, bar);
  const state = el("p", nws.note, nws.bad ? "error" : "hh-said"), prog = el("progress"); state.id = "nws-state"; state.hidden = !nws.note; state.setAttribute("role", "status"); prog.id = "nws-prog"; prog.max = 1; prog.hidden = !nws.busy; prog.setAttribute("aria-label", "How far it is");
  box.replaceChildren(head, mbxStatus(), prog, state); vwFold(box, all.some((x) => nwsIn(x) === "unwanted") || nws.busy);
  if (!all.length) {
    nwsCount();
    box.append(el("p", "They are found in a copy of your mailbox. How to get one is described under Usernames in mailboxes. You can choose several files at once."), ...mbxPick("Choose mailbox files", ""));
    return;
  }
  const go = incSmall("", nwsLeaveAll), stop = incSmall("Stop", () => { nws.stop = true; }), chips = el("div", undefined, "chips dos-chips");
  stop.hidden = !nws.busy;
  bar.append(go, stop); foot.append(...mbxPick("Upload mailboxes", ""), incSmall("Clear list", async () => {
    if (!await question({ title: "Clear the list?", text: "The senders, your tags and what you unsubscribed from are deleted here. Nothing changes at the senders.", ok: "Clear", danger: true })) return;
    try { await post(incUrl("/subs/clear"), {}); nws.note = ""; await nwsLoad(); } catch (e) { await question({ title: "Not cleared", text: e.message, ok: "OK" }); }
  }));
  const count = () => {  // the numbers follow each tag; the rows stay where they are
    nwsCount();
    const n = all.filter((x) => nwsIn(x) === "unwanted").length;
    go.textContent = `Unsubscribe from all unwanted (${n})`; go.disabled = !n || nws.busy;
    chips.replaceChildren(...NWS_LISTS.map(([k, name]) => { const b = btn(`${name} ${incNum(all.filter((x) => nwsIn(x) === k).length)}`, () => { nws.show = k; nws.step = ""; nws.more = 30; nwsDraw(); }, "chip"); b.setAttribute("aria-pressed", String(nws.show === k)); return b; }));
  };
  count();
  const find = el("input", undefined, "nws-find"), tools = el("div", undefined, "inc-bar nws-tools"), each = el("span", undefined, "inc-bar");
  find.type = "search"; find.placeholder = "Search senders"; find.value = nws.q; find.setAttribute("aria-label", "Search senders");
  const rows = () => { const q = nws.q.toLowerCase(); return all.filter((x) => nwsIn(x) === nws.show && (!nws.to || x.to === nws.to) && (nws.show !== "stuck" || !nws.step || x.way === nws.step) && (!q || `${x.name} ${x.sender} ${x.to} ${x.subject}`.toLowerCase().includes(q))); };
  const fill = () => {
    const some = rows();
    list.replaceChildren(...some.slice(0, nws.more).map((x) => nwsRow(x, nws.count)));
    if (!some.length) list.append(el("p", nws.q || nws.to || nws.step ? "No sender fits." : nws.show ? "None here." : "Every sender has a tag."));
    if (some.length > nws.more) list.append(incSmall(`Show more (${incNum(some.length - nws.more)} left)`, () => { nws.more += 100; fill(); }));
    puts();
  };
  const puts = () => {  // what can be done with all that are shown: follows each tag, and what your assistant did
    const some = rows(), wrote = some.filter((x) => x.wrote), drafts = some.filter((x) => x.draft);
    each.replaceChildren(...(drafts.length > 1 ? [incSmall(`I sent all ${incNum(drafts.length)} drafts`, () => nwsSent(drafts), "main")] : []), ...(nws.show === "stuck" && some.length ? [...(wrote.length ? [incSmall(`Read and send ${incNum(wrote.length)} ${wrote.length === 1 ? "mail" : "mails"}`, () => cldSend(wrote), "main")] : []), ...nwsOut(some, wrote.length + drafts.length)] : []));
    if (some.length > 1 && !nws.show) for (const [k, name] of [["keep", "Keep"], ["unwanted", "Unwanted"]]) each.append(incSmall(`Tag all ${incNum(some.length)} ${name}`, async () => {
      if (!await question({ title: `Tag ${incNum(some.length)} senders ${name}?`, text: `${nws.q || nws.to ? `All without a tag${nws.to ? ` that write to ${nws.to}` : ""}${nws.q ? ` and fit “${nws.q}”` : ""}.` : "All senders without a tag."} This only sets the tag.`, ok: "Tag them" })) return;
      try { await post(incUrl("/subs/tag"), { ids: some.map((x) => x.id), tag: k }); await nwsLoad(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
    }));
  };
  nws.count = () => { count(); puts(); };
  find.oninput = () => { nws.q = find.value.trim(); nws.more = 30; fill(); };
  tools.append(find);
  const tos = Object.entries(all.reduce((n, x) => { if (x.to) n[x.to] = (n[x.to] || 0) + 1; return n; }, {})).sort((a, b) => b[1] - a[1]).slice(0, 30);
  if (nws.to && !tos.some(([k]) => k === nws.to)) nws.to = "";
  if (tos.length > 1) {  // several mailboxes: one address at a time
    const pick = el("select", undefined, "nws-to"); pick.setAttribute("aria-label", "Which of your addresses");
    for (const [k, name] of [["", "All addresses"], ...tos.map(([k, n]) => [k, `${k} (${incNum(n)})`])]) pick.append(Object.assign(el("option", name), { value: k }));
    pick.value = nws.to; pick.onchange = () => { nws.to = pick.value; nws.more = 30; fill(); }; tools.append(pick);
  }
  if (nws.show === "stuck") {
    const n = (k) => all.filter((x) => nwsIn(x) === "stuck" && x.way === k).length;
    if (nws.step && !n(nws.step)) nws.step = "";
    const pick = el("select", undefined, "nws-to"); pick.setAttribute("aria-label", "By next step");
    for (const [k, name] of [["", "All next steps"], ...NWS_STEPS.filter(([k]) => n(k)).map(([k, name]) => [k, `${name} (${incNum(n(k))})`])]) pick.append(Object.assign(el("option", name), { value: k }));
    pick.value = nws.step; pick.onchange = () => { nws.step = pick.value; nws.more = 30; fill(); }; tools.append(pick);
  }
  tools.append(each); box.append(chips);
  if (nws.show === "unwanted") box.append(el("p", "Senders marked “automatic” are left with the button above. The others open their page or send a mail: do that, then press “I did it”. A mail unsubscribe works once you send it — any link inside it is only a backup. If a page is dead or will not load, or a mail bounces, press “Didn’t work”: it moves to Couldn’t, with the next thing to try.", "hint inc-src"));
  if (!nws.show) box.append(el("p", "Do not unsubscribe from senders you never dealt with: it tells them that somebody reads your address. Mark those as spam in your mail program.", "hint inc-src"));
  if (nws.show === "stuck" && all.some((x) => nwsIn(x) === "stuck")) box.append(el("p", "Each one shows the next way to try. The quickest for all of them is to block them in your mail program. Reading a new copy of your mailbox also helps: links stop working with time, and it brings newer ones.", "hint inc-src"));
  if (nws.show === "stuck") box.append(cldBar("write"));
  if (nws.show === "closed") box.append(el("p", "Nothing is left to do here: you blocked these, or they did not work but have not written for more than a year before your newest mail. If a silent one writes again, a newer mailbox file brings it back.", "hint inc-src"));
  if (nws.show === "done") box.append(el("p", "They have 10 days to stop. If you read a newer mailbox file and they still write, they are back under Unwanted.", "hint inc-src"));
  box.append(tools, list, foot); fill();
}
// ---------- in the statistics
const NWS_SHOWN = [["open", "Not decided", "st-none-yet"], ["unwanted", "Unwanted", "st-found"], ["stuck", "Couldn’t", "st-stuck"], ["closed", "Closed", "st-closed"], ["done", "Unsubscribed", "st-asked"], ["keep", "Keep", "st-none"]];  // red never next to green
function nwsChart(n) {
  const body = el("div"), total = el("p", undefined, "nws-total"), key = el("div", undefined, "inc-key two"), bar = el("div", undefined, "inc-stack");
  total.append(el("strong", incNum(n.total)), " Total");
  for (const k of ["open", "keep", "unwanted", "stuck", "closed", "done"]) { const [, name, cls] = NWS_SHOWN.find((x) => x[0] === k), x = el("span"); x.append(el("i", undefined, cls), name, el("b", incNum(n[k]))); key.append(x); }
  for (const [k, name, cls] of NWS_SHOWN) if (n[k]) { const seg = incTip(el("span", undefined, cls), `${name}: ${incNum(n[k])} of ${incNum(n.total)}`); seg.style.flexGrow = n[k]; bar.append(seg); }
  body.append(total, key, bar, btn("Go to Newsletters", () => vwTo("scan", "inc-subs"), "link"));
  const f = incChart("Newsletters", incYou("Mailing lists you are in").replace("you are", incPerson ? incFirst() + " is" : "you are"), body);
  f.id = "nws-chart";
  return f;
}
function nwsCount() {  // the statistics follow each tag
  const n = { total: nws.d.items.length, keep: 0, unwanted: 0, stuck: 0, closed: 0, done: 0, open: 0 };
  for (const x of nws.d.items) n[nwsIn(x) || "open"]++;
  if (dos.d) dos.d.subs = n;
  const old = $("nws-chart");
  if (old) { if (n.total) old.replaceWith(nwsChart(n)); else old.remove(); }
}
const NWS_WAY = { auto: "automatic", page: "on their page", mail: "by mail", assistant: "by your assistant" };
function nwsRow(x, count) {
  const row = el("div", undefined, "item inc-row"), t = el("span", x.name && x.name.toLowerCase() !== x.sender ? x.name : x.sender), acts = el("span", undefined, "inc-bar"), tags = el("span", undefined, "dos-say"), at = nwsIn(x);
  t.append(el("small", [x.name ? x.sender : "", hhMany(incNum(x.n), "mail").replace(/^1 mails$/, "1 mail"), `last ${incDate(x.last)}`, x.to && `to ${x.to}`].filter(Boolean).join(" · ")));
  if (x.subject) t.append(el("small", `“${x.subject.slice(0, 120)}”`));
  if (x.again) t.append(el("small", "Still wrote more than 10 days after you unsubscribed", "hh-bad"));
  if (x.fail && at === "stuck") t.append(el("small", `Couldn’t unsubscribe: ${x.fail}`, "hh-bad"));
  if (x.helper && at !== "done" && at !== "closed") t.append(el("small", `Your assistant tried their page and could not: ${x.helper}`, "hh-bad"));
  if (x.nomail && at !== "done" && at !== "closed") t.append(el("small", `Your assistant could not write to them: ${x.nomail}`, "hh-bad"));
  if (x.forged && x.way !== "block" && at !== "closed") t.append(el("small", "The mail server could not prove who sent this, so it is not done automatically", "hh-bad"));
  const act = (outcome, label) => incSmall(label, async () => { try { await post(incUrl("/subs/done"), { ids: [x.id], outcome }); await nwsLoad(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } });
  const draw = () => {
    acts.replaceChildren();
    if (at === "done") { t.append(el("small", `Unsubscribed ${NWS_WAY[x.how] || ""} on ${dosDay(x.done)}`.replace("automatic", "automatically"))); acts.append(act("", "Undo")); return; }
    if (at === "closed") { if (x.done) { t.append(el("small", `Blocked in your mail program on ${dosDay(x.done)}`)); acts.append(act("", "Undo")); } else t.append(el("small", "It did not work, but they stopped writing")); return; }
    if (x.tag === "keep") return;
    if (x.wrote) acts.append(incSmall("Read and send", () => cldSend([x]), "main"));
    if (x.draft) { acts.append(act("sent", "I sent it"), incSmall("I deleted it", async () => { try { await post("/api/incognito/subs/unwrite", { id: x.id }); await nwsLoad(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } })); return; }
    if (x.way === "block") { acts.append(act("blocked", "I blocked it"), act("done", "I did it"), act("", "Try again")); return; }
    if (x.way === "auto") { const b = incSmall("Unsubscribe", () => nwsLeave([x])); b.title = `Automatic: asks ${x.goes} to stop`; b.disabled = nws.busy; acts.append(b); return; }
    const a = incLink(x.way === "page" ? "Unsubscribe on their page" : "Write the mail", x.way === "page" ? x.link : x.mail);
    a.title = x.way === "page" ? `Opens ${x.goes}` : `Opens your mail program. Send it as it is${x.to ? ` from ${x.to}` : ""}; any link in it is only a backup.`;
    if (x.way === "mail") a.removeAttribute("target");
    acts.append(a);
    if (x.tag === "unwanted") { acts.append(act("done", "I did it")); acts.append(act("failed", "Didn’t work")); }
  };
  for (const [k, name, cls] of x.done ? [] : [["keep", "Keep", "yes"], ["unwanted", "Unwanted", "no"]]) {
    const b = btn(name, async () => {
      const next = x.tag === k ? "" : k;
      try { await post(incUrl("/subs/tag"), { ids: [x.id], tag: next }); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); return; }
      x.tag = next; tags.querySelectorAll("button").forEach((y) => y.setAttribute("aria-pressed", String(y === b && !!next))); draw(); count();
    }, "small " + cls);
    b.setAttribute("aria-pressed", String(x.tag === k)); tags.append(b);
  }
  if (x.draft) t.append(el("small", `Your assistant left a draft to them in your mailbox on ${dosDay(x.draft)}. Read it there and send it.`, "ast-says"));
  else if (at === "unwanted") t.append(el("small", `Unsubscribe: ${NWS_WAY[x.way]}${x.way === "page" ? `, opens ${x.goes}` : ""}`));
  if (at === "stuck" && !x.draft) t.append(el("small", "Next: " + { page: `open their page at ${x.goes}`, mail: "send a mail, which does not need their website", block: "block them in your mail program, no other way is left" }[x.way], "nws-next"));
  if (x.wrote) t.append(el("small", `Claude wrote a mail to them: “${x.wrote.subject}”`, "ast-says"));
  draw(); row.dataset.tag = at; row.dataset.sub = x.id; row.append(t, tags, acts);
  return row;
}
async function nwsSave(some, kind) {  // a file to take along -> true when it is in the downloads
  try {
    const { name, text } = await post(incUrl("/subs/file"), { ids: some.map((x) => x.id), kind }), u = URL.createObjectURL(new Blob([text], { type: "application/octet-stream" })), a = el("a");
    a.href = u; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(u), 120000);
    return true;
  } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); return false; }
}
async function nwsSent(some) {  // drafts of your assistant that you sent in your mail program
  if (!await question({ title: `Did you send all ${incNum(some.length)} drafts?`, text: "Your assistant left them in your mailbox. Press the button only when you have sent them there. The senders then go to Unsubscribed, with 10 days to stop.", ok: "I sent them all" })) return;
  try { await post(incUrl("/subs/done"), { ids: some.map((x) => x.id), outcome: "sent" }); await nwsLoad(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
}
async function nwsBlock(some) {
  const who = incPerson, n = hhMany(some.length, "sender"), boxes = new Set(some.map((x) => x.to).filter(Boolean)).size;
  const kind = await question({ title: `Block ${n}?`, label: "Your mail program", options: [{ value: "gmail", label: "Gmail: a file with filters" }, { value: "list", label: "Another one: a list of addresses" }], value: "gmail", ok: "Save the file",
    text: `This works without the sender. You get a file for your mail program, and nothing changes until you add it there. Everything from these addresses is affected, also orders and bills, so tag those you need Keep first.${boxes > 1 ? ` They write to ${boxes} addresses of yours: add the file in each mail account, or choose one address first.` : ""}` });
  if (!kind || !await nwsSave(some, kind)) return;
  const how = kind === "gmail" ? "In Gmail on a computer: Settings, See all settings, Filters and Blocked Addresses, Import filters. Choose the file “Gmail filters.xml”, press Open file, then Create filters. Their mails then skip the inbox and go to the label “Blocked newsletters”. Nothing is deleted."
    : "The file “Senders to block.txt” has one address on each line. Add them to the blocked senders of your mail program, or to a filter that moves their mails out of the inbox.";
  if (!await question({ title: "Is it added?", text: how + " Press the button when that is done. Cancel leaves them in this list.", ok: `Mark ${n} as blocked` })) return;
  try { await post(incUrl("/subs/done", who), { ids: some.map((x) => x.id), outcome: "blocked" }); if (who === incPerson) await nwsLoad(); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
}
function nwsOut(some, wrote = 0) {  // what can be done with all that are shown
  const help = incSmall("Export for help", async () => {
    if (await question({ title: `Export ${incNum(some.length)} for help?`, text: "The file says who the senders are, what did not work and what kind of links they have. Your addresses, the subjects and the codes in the links are left out. It still shows which newsletters you get, so give it only to somebody you trust.", ok: "Save the file" })) await nwsSave(some, "help");
  });
  return [incSmall(`Block ${some.length > 1 ? "all " : ""}${incNum(some.length)}`, () => nwsBlock(some), wrote ? "" : "main"), help];
}
async function nwsLeaveAll() {
  const all = nws.d.items.filter((x) => nwsIn(x) === "unwanted"), auto = all.filter((x) => x.way === "auto"), hand = all.length - auto.length;
  const rest = hand ? `${hhMany(hand, "sender")} ${hand === 1 ? "wants" : "want"} you to open a page or send a mail. ${hand === 1 ? "It stays" : "They stay"} in the list under Unwanted.` : "";
  if (!auto.length) { nws.show = "unwanted"; nws.bad = false; nws.note = "None of these can be left automatically. " + rest; nwsDraw(); return; }
  if (!await question({ title: `Unsubscribe from ${hhMany(auto.length, "sender")}?`, text: `Each gets the same request that the unsubscribe button of a mail program sends. This cannot be taken back here: you would have to subscribe again. ${rest}`, ok: "Unsubscribe" })) return;
  await nwsLeave(auto, rest);
}
async function nwsLeave(all, rest = "") {  // five at a time, so it can be stopped
  if (nws.busy) return;
  const who = incPerson; let ok = 0, no = 0, n = 0;
  nws.busy = true; nws.stop = nws.bad = false; nws.note = "Unsubscribing…"; nwsDraw();
  try {
    const open = all.filter((x) => x.tag !== "unwanted");
    if (open.length) await post(incUrl("/subs/tag", who), { ids: open.map((x) => x.id), tag: "unwanted" });
    for (; n < all.length && !nws.stop; n += 5) {
      const { said } = await post(incUrl("/subs/leave", who), { ids: all.slice(n, n + 5).map((x) => x.id) });
      for (const why of Object.values(said)) if (why) no++; else ok++;
      nws.note = `Unsubscribing, ${Math.min(n + 5, all.length)} of ${all.length}…`;
      if (who === incPerson && $("nws-state")) { $("nws-state").textContent = nws.note; $("nws-prog").value = Math.min(1, (n + 5) / all.length); }
    }
    nws.note = [nws.stop && n < all.length ? "Stopped." : "", ok ? `${hhMany(ok, "sender")} accepted the request.` : "", no ? `${hhMany(no, "sender")} did not: the next way to try is under Couldn’t.` : "", rest].filter(Boolean).join(" "); nws.bad = !ok && !!no;
  } catch (e) { nws.bad = true; nws.note = (ok ? `${hhMany(ok, "sender")} accepted the request. Then it stopped: ` : "") + e.message; }
  nws.busy = false;
  if (who !== incPerson) nws.note = "";
  else if (tab !== "settings") { if (no || rest) nws.show = no ? "stuck" : "unwanted"; await nwsLoad(); }
}
