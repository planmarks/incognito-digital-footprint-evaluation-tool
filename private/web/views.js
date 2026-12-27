"use strict";
// The four pages of Incognito (Dashboard, New Scan, Extra tools, Dossier): their titles, whose results they show, starting a scan,
// and the cards that fold. Loaded after incognito.js and uses its helpers. Names start with vw.
const VW_PAGES = ["dashboard", "scan", "tools", "dossier"];
let vwAll = false;  // the next scan is for everyone

function vwPage(k, ...parts) {
  const x = el("div", undefined, "view"); x.dataset.view = k; x.hidden = tab !== k; x.append(...parts.filter(Boolean));
  return x;
}
function vwTitle(text, sub, ...pills) {
  const x = el("div", undefined, "page-head"), row = el("div", undefined, "page-title");
  row.append(el("h1", text), ...pills); x.append(row, el("p", sub, "page-sub"));
  return x;
}
function vwAgo(t) {  // "2 days ago"
  if (!t) return "never";
  const m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60)), say = (n, w) => `${n} ${w}${n === 1 ? "" : "s"} ago`;
  if (m < 1) return "just now";
  if (m < 60) return say(m, "minute");
  if (m < 1440) return say(Math.round(m / 60), "hour");
  return m < 2880 ? "yesterday" : say(Math.floor(m / 1440), "day");
}

// ---------- the top of Dashboard and New Scan: the scans, whose details are used, and how many of each there are
function vwTop(d, k) {
  const last = Math.max(0, ...INC_ORDER.map((p) => d.results[p]?.time || 0)), quick = btn("Quick Scan", () => vwScan("quick"), "pill blue"), deep = btn("Deep Scan", () => vwScan("deep"), "pill purple");
  quick.title = "Passwords, leaks, infected computers, email traces and a short username check. Up to two minutes" + (vwAll ? " for each person" : ""); deep.title = "Every check with every tool, to its full extent. This can take hours";
  const head = vwTitle(k === "scan" ? "New Scan" : "Dashboard", "Last checked: " + vwAgo(last), quick, deep, ...(k === "scan" ? [btn("Advanced", vwAdvanced, "pill")] : [])), row = el("div", undefined, "who");
  row.append(vwCard(d), vwCounts(d)); head.append(row, ...(k === "scan" ? [vwScope(d)] : []), ...vwNeeds(d));
  return head;
}
const VW_KINDS = [["emails", "Emails", "Leaks, infected computers, Google accounts and platforms that know your emails"], ["usernames", "Usernames", "Accounts with your usernames"], ["passwords", "Passwords", "Only for you, from the password vault"],
  ["phones", "Phone numbers", "Searched for among the pages that mention you (deep scan)"], ["domains", "Domains", "Other websites that write about your domains, searched for among the pages (deep scan)"],
  ["plates", "Number plates", "Searched for among the pages that mention you (deep scan)"], ["pages", "Pages", "Pages, news and podcasts that mention you (deep scan)"], ["copies", "Old copies", "Copies of removed pages in the Internet Archive (deep scan)"]];
let vwSaved = Promise.resolve();  // changes under "Look for" are saved one by one; a scan waits for them
async function vwFresh() {  // everything about this person, never from before a click that was still being saved
  for (;;) {
    const was = vwSaved;
    await was;
    const d = await get(incUrl(""));
    if (was === vwSaved) return d;
  }
}
function vwScope(d) {  // New Scan: which kinds of detail the next scan looks for. Switched-off kinds are skipped and keep their last results
  const wrap = el("div", undefined, "scan-scope chips"), chips = {}, note = el("span", undefined, "hint scope-note"); let kept = d.settings.scope; wrap.append(el("span", "Look for", "scope-lab"));
  note.setAttribute("role", "status");
  for (const [k, label, tip] of VW_KINDS) {
    if (k === "plates" && !d.targets.plates.length) continue;  // few people have saved one
    const b = btn(label, () => {
      show(VW_KINDS.map(([x]) => x).filter((x) => (x === k) !== d.settings.scope.includes(x)));  // at once, so that the next click builds on this one
      vwSaved = vwSaved.then(async () => {
        const scope = d.settings.scope;
        try { await post("/api/incognito/settings", { scope }); kept = scope; } catch (e) { show(kept); question({ title: "Not saved", text: e.message, ok: "OK" }); }
      });
    }, "chip");
    b.title = incYou(tip); chips[k] = b; wrap.append(b);
  }
  const show = (scope) => {
    d.settings.scope = scope; for (const k in chips) chips[k].setAttribute("aria-pressed", String(scope.includes(k)));
    const lost = scope.includes("pages") ? [] : ["phones", "domains", "plates"].filter((k) => chips[k] && scope.includes(k)).map((k) => chips[k].textContent);  // these are only words to search pages with
    note.textContent = lost.length ? `${lost.join(" and ")} are searched for among pages, so turn on Pages too.` : "";
  };
  wrap.append(note); show(kept);
  return wrap;
}
function vwCard(d) {
  const x = el("div", undefined, "who-card"), t = d.targets, dot = el("button", undefined, "who-dot"), born = incDate(d.details.born).replaceAll("/", ".");
  dot.type = "button"; dot.setAttribute("aria-label", "Choose whose details are used"); dot.title = "Choose the person"; dot.setAttribute("aria-haspopup", "true"); dot.setAttribute("aria-expanded", "false");
  dot.onclick = (ev) => { ev.stopPropagation(); vwMenu(x, dot); };
  if (vwAll) x.append(el("strong", "Everyone"), el("span", "For the next scan"), el("span", ["Me", ...incFamily.map((m) => m.name.split(" ")[0])].join(", ")));
  else x.append(el("strong", t.name || "No name yet"), ...[born, d.details.birthplace || t.address].filter(Boolean).map((y) => el("span", y)));
  x.append(dot);
  return x;
}
function vwMenu(card, dot) {  // me, each family member, or everyone for one scan
  const was = card.querySelector(".menu");
  if (was) { was.remove(); dot.setAttribute("aria-expanded", "false"); return; }
  const m = el("div", undefined, "menu"), shut = (ev) => { if (ev && ev.type === "keydown" && ev.key !== "Escape") return; m.remove(); dot.setAttribute("aria-expanded", "false"); document.removeEventListener("click", shut); document.removeEventListener("keydown", shut); if (ev?.type === "keydown") dot.focus(); };
  m.setAttribute("role", "menu");
  const add = (name, on, fn, small) => { const b = btn(name, () => { shut(); fn(); }); b.setAttribute("role", on === null ? "menuitem" : "menuitemradio"); if (on !== null) b.setAttribute("aria-checked", String(on)); if (small) b.append(el("small", small)); m.append(b); };
  const pick = (id) => async () => { vwAll = false; incPerson = id; await showIncognito(); };
  add("Me", !vwAll && !incPerson, pick(""));
  for (const p of incFamily) add(p.name, !vwAll && incPerson === p.id, pick(p.id));
  if (incFamily.length) add("Everyone", vwAll, async () => { vwAll = true; await showIncognito(); }, "for one scan");
  m.append(el("hr")); add("Add a family member", null, () => incMember());
  card.append(m); dot.setAttribute("aria-expanded", "true"); m.querySelector("button").focus();
  document.addEventListener("click", shut); document.addEventListener("keydown", shut);
}
function vwCounts(d) {  // how much there is to scan for; a click chooses which items to search (emails/phones/usernames) or goes to where the rest is filled in
  const box = el("div", undefined, "who-counts"), g = vwAll ? d.given_all : d.given, skip = d.settings.skip || {};
  const change = (set) => () => { if (vwAll) return openSettings("family"); if (!incPerson) return openSettings(set); if (set === "details") return openSettings(set); return incMember(incFamily.find((m) => m.id === incPerson)); };
  for (const [k, one, many, set] of [["emails", "Email", "Emails", "about"], ["passwords", "Password", "Passwords", "vault"], ["phones", "Phone number", "Phone numbers", "about"], ["other", "Other info", "Other info", "details"],
    ["socials", "Social", "Socials", "about"], ["usernames", "Username", "Usernames", "about"], ["domains", "Domain", "Domains", "details"], ["companies", "Company", "Companies", "firms"]]) {
    if (g[k] === undefined) continue;  // passwords and companies are only yours
    const pick = !vwAll && ["emails", "phones", "usernames"].includes(k), off = pick ? (skip[k] || []).filter((x) => (d.targets[k] || []).includes(x)).length : 0;
    const b = btn("", pick ? () => vwPick(d, k, many) : change(set), "count"); b.append(el("b", incNum(g[k])), " " + (g[k] === 1 ? one : many));
    if (off) b.append(el("small", ` · ${off} off`));
    b.title = pick ? "Choose which to search" : "Change"; box.append(b);
  }
  return box;
}
async function vwPick(d, kind, label) {  // choose which exact emails, phones or usernames the next scan looks for. Unticked ones are left out and keep their earlier results
  const vals = d.targets[kind] || [], skip = new Set((d.settings.skip || {})[kind] || []), rows = [];
  await openForm(label + " to search", "Use selected", (body, dirty) => {
    body.append(el("p", `Tick the ${label.toLowerCase()} to look for in the next scan. Unticked ones are left out and keep what earlier scans found about them.`, "hint"));
    const bar = el("div", undefined, "inc-bar"); bar.append(btn("All", () => set(true), "small"), btn("None", () => set(false), "small")); body.append(bar);
    const set = (on) => rows.forEach(([v, cb]) => { cb.checked = on; }) || dirty();
    for (const v of vals) {
      const row = el("label", undefined, "pick-row"), cb = el("input"); cb.type = "checkbox"; cb.checked = !skip.has(v); cb.onchange = dirty;
      row.append(cb, el("span", v)); body.append(row); rows.push([v, cb]);
    }
    if (!vals.length) body.append(el("p", "None saved yet. Add some in Settings.", "hint"));
    if (!d.settings.scope.includes(kind)) body.append(el("p", `"${label}" is switched off under "Look for", so none are searched until you turn it back on.`, "warn"));
    return () => rows.filter(([, cb]) => !cb.checked).map(([v]) => v);
  }, async (read) => {
    const next = { ...(d.settings.skip || {}), [kind]: read() };
    await post(incUrl("/settings"), { skip: next });
    d.settings.skip = next; document.querySelectorAll("#incognito .who-counts").forEach((x) => x.replaceWith(vwCounts(d)));
    return true;
  });
}
function vwNeeds(d) {  // what is missing for a good scan
  const t = d.targets, out = [];
  if (!t.name && !t.emails.length && !t.usernames.length) out.push(el("p", "Add your name, emails and usernames in Settings first.", "error"));
  if (!t.name_from) out.push(incFullName(t.name));
  if (d.parts.passwords && !d.vault.open) {
    const p = el("p", d.vault.exists ? "The password vault is locked, so passwords are left out of a scan. " : "To check your passwords too, save them in the password vault. ", "hint");
    p.append(btn(d.vault.exists ? "Unlock it" : "Open the vault", () => openSettings("vault"), "link")); out.push(p);
  }
  return out;
}

// ---------- starting a scan
async function vwScan(depth) {
  const people = vwAll ? ["", ...incFamily.map((m) => m.id)] : [incPerson];
  let g;
  await vwSaved;
  try { g = await post("/api/incognito/run", { parts: [], people, depth }); } catch (e) { await question({ title: "Not started", text: e.message, ok: "OK" }); return; }
  const all = vwAll;
  vwAll = false;  // for a single scan
  if (all) document.querySelectorAll("#incognito .who").forEach((x) => x.replaceChildren(vwCard(dos.d), vwCounts(dos.d)));
  if (tab !== "scan") go("scan");
  incStarted(g);
}
async function vwAdvanced() {  // mailboxes, read in this browser, and how the scans are done
  let sets, touched = false;
  const done = await openForm("Advanced", "Done", (box, dirty) => {
    box.append(el("h3", "Mailboxes"), el("p", incYou("Old mail knows which websites you have an account at, which usernames you had, and which newsletters you are in. Choose one or more mailbox files. They are read here, in this browser."), "hint"));
    const bar = el("div", undefined, "inc-bar"); bar.append(...mbxPick("Upload mailboxes")); box.append(bar, mbxStatus(), ...mbxBoxes(dos.d.results.mailbox), mbxHow(!dos.d.results.mailbox));
    if (!incPerson && dos.d.claude) cldSetup(box);
    sets = incSettingsTab(dos.d, () => { touched = true; $("form-ok").textContent = "Save"; dirty(); });
    box.append(el("h3", "How the scans work"), sets);
    return () => null;
  }, async () => { if (touched) await sets.save(); return true; });
  if (done && touched) await showIncognito();
  if (done && mbx.note && !mbx.busy) { mbx.note = ""; mbxTell(""); }
}

// ---------- cards that fold: closed until there is something to look at, and as you left them after that
const vwFolds = new Map();
function vwHead(name, sub, ...right) {
  const head = el("div", undefined, "inc-head"), t = el("div", undefined, "fold-title"), h = el("h2"), b = btn(name, () => {
    const p = b.closest(".fold"), open = p.classList.toggle("closed") === false;
    vwFolds.set(p.id, open); b.setAttribute("aria-expanded", String(open));
  }, "fold-btn");
  h.append(b); t.append(h, ...(sub ? [typeof sub === "string" ? el("p", sub, "hint") : sub] : [])); head.append(t, ...right);
  return head;
}
function vwFold(p, open = false) {  // after the card's content was made
  const on = vwFolds.get(p.id) ?? open;
  p.classList.add("fold"); p.classList.toggle("closed", !on);
  p.querySelector(".fold-btn")?.setAttribute("aria-expanded", String(on));
  return p;
}
async function vwTo(page, id) {  // go to a card and open it
  await go(page);
  const p = $(id);
  if (!p) return;
  vwFolds.set(id, true); if (p.classList.contains("fold")) vwFold(p);
  p.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- your network, among the numbers
function vwNet() {
  const t = el("button", undefined, "inc-tile net"), d = hh.d, near = d?.scan?.devices || [], dl = el("dl"), o = d?.outside, w = d?.scan?.wifi;
  t.type = "button"; t.onclick = () => vwTo("tools", "inc-home");
  const row = (name, v, cls = "") => dl.append(el("dt", name), el("dd", v, cls)), odd = near.filter((x) => !x.known && !x.router).length;
  const tests = d ? [w?.name ? hhWifiGood(w) : null, d.scan ? !d.scan.upnp : null, o ? !o.ports.length && !o.flaws.length : null].filter((x) => x !== null) : [], good = tests.filter(Boolean).length;
  const maps = (d?.wifi || []).filter((m) => d.wigle[m]), shown = maps.some((m) => d.wigle[m].found);
  row("Known devices", d?.scan ? incNum(near.length - odd) : "–"); row("Unknown devices", d?.scan ? incNum(odd) : "–", !d?.scan ? "" : odd ? "warn" : "ok");
  row("Network security", tests.length ? `${good}/${tests.length}` : "–", !tests.length ? "" : good === tests.length ? "ok" : "bad");
  row("Net on public map", maps.length ? (shown ? "Yes" : "No") : "–", !maps.length ? "" : shown ? "bad" : "ok");
  row("Open ports", o ? incNum(o.ports.length) : "–", !o ? "" : o.ports.length ? "bad" : "ok");
  t.append(el("span", "Your network", "lab"), dl); if (d && !d.scan) t.append(el("span", "Not checked yet", "sub"));
  return t;
}
const vwNetFresh = () => document.querySelectorAll(".inc-tile.net").forEach((x) => x.replaceWith(vwNet()));
