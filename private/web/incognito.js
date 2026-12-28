"use strict";
// Incognito: the scans, their live view, the numbers, the charts and the findings. Loaded after space.js and settings.js and uses their helpers.
// Every name here starts with inc so it cannot clash with the other two scripts.
let incTimer = 0, incTick = null, incTyped = 0;
$("incognito").addEventListener("input", () => { incTyped = Date.now(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && incTick) { clearTimeout(incTimer); incTick(); } });  // you came back: look at once
const incWhen = (t) => (t ? new Date(t * 1000).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" }) : "never");
const incLink = (text, url) => { const a = el("a", text, "inc-pill"); a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer"; return a; };
const incSmall = (text, fn, cls = "") => btn(text, fn, ("small " + cls).trim());
const incNum = (n) => Number(n || 0).toLocaleString();
const INC_ORDER = ["passwords", "stealers", "breaches", "google", "usernames", "accounts", "mentions", "copies"];  // results first, by how much they matter

// Whose results are shown: "" is you, otherwise a family member. Every request says whose it is.
let incPerson = "", incFamily = [];
const incUrl = (path, who = incPerson) => "/api/incognito" + path + (who ? (path.includes("?") ? "&" : "?") + "person=" + who : "");
const incFirst = (id = incPerson) => (incFamily.find((m) => m.id === id)?.name || "").split(" ")[0];
function incYou(text, name = incFirst()) {  // "Pages that mention you" -> "Pages that mention Anna"
  if (!name) return text;
  return text.replace(/\b(about|names?|mentions?|of|for) (you|me)\b/g, `$1 ${name}`).replace(/\b[Yy]our\b(?! own browser)/g, name + "'s");
}

const incSince = (d) => Object.fromEntries(Object.entries(d.results).filter(([, r]) => (r.time || 0) > (d.cleared || 0)));  // what New Scan shows: only what was checked since you cleared it

let incSocial = {};
async function showIncognito() {
  const box = $("incognito");
  let d;
  try { d = await vwFresh(); } catch (e) { if (incPerson) { incPerson = ""; return showIncognito(); } box.textContent = ""; box.append(el("p", e.message, "error")); return; }
  if (tab === "settings") return;
  if (d.person !== incPerson) return;  // another person was chosen meanwhile
  incFamily = d.family; incSocial = d.social_names;
  dos.d = d; astSeen(d.assistant);
  if (incWaiting) vwFolds.set("inc-mentions", true);
  incLiveFeed(d.progress);
  const state = el("div", undefined, "inc-state"), dossier = dosPanel(d), mine = !incPerson;  // your companies, and the home, which is everyone's and shown once
  state.id = "inc-state"; state.setAttribute("role", "status");
  const home = mine ? hhPanel() : null;
  const charts = incCharts(d), stats = el("div", undefined, "stats-head"); stats.id = "inc-stats"; stats.hidden = !charts; stats.append(vwTitle("Statistics", incYou("Your privacy in depth")));
  const y = window.scrollY;  // now, not when it began to load: you may have scrolled since
  box.replaceChildren(
    vwPage("dashboard", vwTop(d, "dashboard"), el("hr"), incTiles(d, "dashboard"), stats, charts, incRemovals(d)),
    vwPage("scan", vwTop(d, "scan"), state, incLive.box, incTiles(d, "scan"), vwTitle("Review results", "Mark results accordingly", ...incExport(d), ...incClear(d)), incCollapseAll(), ...INC_ORDER.filter((k) => d.parts[k]).map((k) => incPart(k, d.parts[k], incSince(d)[k], d)), mbxPanel(d), nwsPanel()),
    vwPage("tools", vwTitle("Extra tools", "Find more results"), home, mine && cmpPanel(), incBrokers(d), dlsPanel(d), ltrPanel(d)),
    vwPage("dossier", dossier));
  incShowProgress(d.progress, state); incLiveTiles(d.progress);
  window.scrollTo(0, y);
  incPoll(d.progress.running, d.assistant.active);
}

async function incFile(what, b) {  // a .csv file into the downloads. b: the button that was pressed
  b.disabled = true;
  try {
    const { name, text } = await post(incUrl("/export"), { what }), u = URL.createObjectURL(new Blob([text], { type: "text/csv" })), a = el("a");
    a.href = u; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(u), 120000);
    return name;
  } catch (e) { await question({ title: "Not exported", text: e.message, ok: "OK" }); return ""; }
  finally { b.disabled = false; }
}
function incExport(d) {  // everything New Scan found, as a file. There only when it shows something
  if (!INC_ORDER.some((k) => incSince(d)[k]) && !d.results.mailbox) return [];
  const b = btn("Export results", async () => { if (await incFile("findings", b)) { b.textContent = "Saved to your downloads"; setTimeout(() => { b.textContent = "Export results"; }, 3000); } }, "pill");
  b.title = "Save all findings as a .csv file for a spreadsheet, with what you marked them"; b.id = "inc-export";
  return [b];
}
function incClear(d) {  // empties New Scan, for a fresh start. There only when it shows something
  if (!INC_ORDER.some((k) => incSince(d)[k])) return [];
  const b = btn("Clear results", async () => {
    const who = incFirst();
    if (!await question({ title: who ? `Clear the results of ${who}?` : "Clear the results?", ok: "Clear", danger: true,
      text: "New Scan becomes empty, and findings you have not marked are deleted for good. What you marked Correct or Removed stays in the Dossier, and what you marked False stays hidden in later scans. Leaked passwords stay on the Dashboard until the next check. Mailboxes, newsletters and removal requests are not touched." })) return;
    try { await post(incUrl("/clear"), {}); } catch (e) { await question({ title: "Not cleared", text: e.message, ok: "OK" }); return; }
    vwFolds.clear(); await showIncognito(); window.tocBuild?.();
  }, "pill");
  b.title = "Empty this page. What you marked Correct stays in the Dossier"; b.id = "inc-clear";
  return [b];
}

function incByHand(x, row) {  // big sites that no program may look at. What you say is not there leaves the list
  const hand = el("details", undefined, "inc-more"), all = x.by_hand;
  const draw = () => {
    const left = all.filter((s) => !dos.d.absent.includes(s.url)), away = all.filter((s) => dos.d.absent.includes(s.url));
    hand.replaceChildren(el("summary", left.length ? `Check ${left.length} big ${left.length === 1 ? "site" : "sites"} yourself` : incYou("You are on none of the big sites you checked yourself")));
    for (const s of left) {
      const no = incSmall("Not there", () => say([s.url], true, left.indexOf(s)));
      no.title = "The page says that it does not exist: take it off this list"; no.setAttribute("aria-label", `${s.site}: not there`);
      hand.append(row(s.site, "", incLink("Open", s.url), no));
    }
    if (away.length) { const back = el("p", `Not there: ${away.map((s) => s.site).join(", ")}. `, "hint"); back.append(btn("Show again", () => say(away.map((s) => s.url), false, 0), "link")); hand.append(back); }
  };
  const say = async (urls, absent, at) => {
    const who = incPerson;
    try { const r = await post(incUrl("/absent"), { urls, absent }); if (who !== incPerson) return; dos.d.absent = r.absent; } catch (e) { return question({ title: "Not saved", text: e.message, ok: "OK" }); }
    draw();
    const nos = [...hand.querySelectorAll(".item button")]; (nos[Math.min(at, nos.length - 1)] || hand.firstChild).focus();  // on to the next one
  };
  draw();
  return hand;
}

const incShown = new Set();  // which long lists are shown whole
const incOpen = (k) => vwTo("scan", "inc-" + k);  // open one check's findings and go there

async function incMember(m, open) {  // add or change a family member. open: show the details too
  let had = { domains: [], macs: [], plates: [], photo: "" }, read, id = m?.id || "";
  if (m) try { had = await get(incUrl("/details", id)); } catch (e) { await question({ title: "Not opened", text: e.message, ok: "OK" }); return; }
  const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean), old = m || { emails: [], phones: [], usernames: [], about: [], social: {} };
  const saved = await openForm(m ? m.name : "Add a family member", "Save", (box, dirty) => {
    const main = fields(box, [["name", "Full name", { required: true, max: 100, hint: "First and last name" }], ["address", "Address", { note: "Only for the letters to data brokers. It is not searched for." }],
      ["emails", "Emails", { rows: 3, max: 4000, hint: "One per line" }], ["phones", "Phone numbers", { rows: 3, max: 1000, hint: "One per line, such as +372 5123 4567" }],
      ["usernames", "Usernames", { rows: 3, max: 3000, hint: "One per line: names they use on websites and apps" }],
      ["about", "Words about them", { rows: 3, max: 1500, hint: "One per line", note: "Employer, school, town, hobby. They are sent to the search engines with the name, and tell them from others with the same name." }]],
    { ...old, emails: old.emails.join("\n"), phones: old.phones.join("\n"), usernames: old.usernames.join("\n"), about: old.about.join("\n") }, dirty);
    const more = el("details"); more.append(el("summary", "Social media links"));
    const social = fields(more, Object.entries(incSocial).map(([k, n]) => [k, n, { max: 300, hint: "https://" }]), old.social, dirty);
    const extra = el("details"); extra.append(el("summary", "More details")); extra.open = !!open;
    read = dosDetails(extra, had, m ? m.name.split(" ")[0] : "them", dirty);
    box.append(more, extra);
    const ok = m ? null : fields(box, [["agreed", "They know about this and agree (or they are my child)", { type: "checkbox" }]], {}, dirty);
    return () => { const v = main(); return { id, name: v.name, address: v.address, emails: lines(v.emails), phones: lines(v.phones), usernames: lines(v.usernames), about: lines(v.about), social: social(), agreed: ok ? ok().agreed : true }; };
  }, async (main) => {
    const r = await post("/api/incognito/family", main());
    id = r.id;  // if the details are refused, saving again changes this one and adds nobody
    await post(incUrl("/details", id), read());
    return r;
  });
  if (saved || id !== (m?.id || "")) { if (!m && tab !== "settings") incPerson = id; await showAgain(); }
}

async function incAddUsername(u) {  // put a username (e.g. one found in the mails) into the chosen person's usernames, so later scans look for it everywhere
  u = (u || "").trim();
  if (!u) return false;
  const same = (list) => (list || []).some((x) => x.toLowerCase() === u.toLowerCase());
  if (!incPerson) {
    const m = await get("/api/me");
    if (!same(m.usernames)) await post("/api/me", { usernames: [...m.usernames, u] });
  } else {
    const m = incFamily.find((x) => x.id === incPerson);
    if (!m) throw new Error("That family member is no longer here.");
    if (!same(m.usernames)) await post(incUrl("/family"), { id: m.id, name: m.name, address: m.address || "", emails: m.emails, phones: m.phones, usernames: [...m.usernames, u], about: m.about, social: m.social || {}, agreed: true });
  }
  return true;
}

function incFamilyTab() {
  const p = el("div");
  p.append(el("p", "People you check for, such as your partner or children. Their details and results are kept only here, and anyone who can open Incognito on this computer sees them. Passwords are checked only for you.", "hint"));
  for (const m of incFamily) {
    const x = el("div", undefined, "item inc-row"), t = el("span"), n = (c, one, many) => (c ? [`${c} ${c === 1 ? one : many}`] : []), acts = el("span", undefined, "inc-acts");
    t.append(m.name, el("small", [...n(m.emails.length, "email", "emails"), ...n(m.phones.length, "phone number", "phone numbers"), ...n(m.usernames.length, "username", "usernames")].join(" · ") || "Only the name"));
    acts.append(incSmall("Change", () => incMember(m)), incSmall("Remove", async () => {
      if (!await question({ title: `Remove ${m.name}?`, text: "Their details and everything found about them are deleted from this computer. This cannot be undone.", ok: "Remove", danger: true })) return;
      try { await post("/api/incognito/family/remove", { id: m.id }); if (incPerson === m.id) incPerson = ""; await showAgain(); }
      catch (e) { await question({ title: "Not removed", text: e.message, ok: "OK" }); }
    }));
    x.append(t, acts); p.append(x);
  }
  p.append(incSmall("Add a family member", () => incMember(), "main"));
  return p;
}

function incFullName(first) {  // only a first name finds strangers, so ask for the rest here
  const f = el("form", undefined, "inc-bar inc-add"), i = el("input"), b = el("button", "Save", "small main"), msg = el("span", undefined, "hint"), box = el("div");
  i.required = true; i.maxLength = 100; i.value = first ? first + " " : ""; i.placeholder = "First and last name"; i.autocomplete = "name"; i.setAttribute("aria-label", "Your first and last name"); msg.setAttribute("role", "status");
  f.onsubmit = async (ev) => {
    ev.preventDefault();
    if (i.value.trim().split(/\s+/).length < 2) { msg.className = "error"; msg.textContent = "Write both your first and last name."; return; }
    try { await post("/api/me", { name: i.value.trim() }); await showIncognito(); } catch (e) { msg.className = "error"; msg.textContent = e.message; }
  };
  f.append(i, b, msg);
  box.append(el("p", `${first ? `Settings has only “${first}”` : "Settings has no name"}, so pages about you are not searched by name: one name alone finds strangers. Write your full name:`, "error"), f);
  return box;
}

function incShowProgress(g, state = $("inc-state")) {  // the live view shows how far it is; here only what went wrong
  if (!state) return;
  state.textContent = "";
  for (const e of g.errors || []) state.append(el("p", incYou(e, (g.name || "").split(" ")[0]), "error"));
}

function incStarted(g) {
  incShowProgress(g); incLiveFeed(g); incLiveTiles(g); incPoll(true);
}

function incPoll(running, helped = false) {  // often while checks run or your assistant works; now and then otherwise, for the weekly check
  clearTimeout(incTimer);
  incTick = async () => {
    incTick = null;
    if (tab === "settings") return;
    const later = () => { if (token && tab !== "settings") incPoll(running, true); };  // it was restarted, or the computer slept: ask again
    let g;
    try { g = await get("/api/incognito/progress?after=" + (incLive.run ? incLive.last : 0)); } catch { return later(); }
    if (tab === "settings") return;
    if (g.started !== incLive.run && incLive.run) { try { g = await get("/api/incognito/progress"); } catch { return later(); } }  // another check began meanwhile
    const ended = !g.running && (running || g.started !== incLive.run);
    incLiveFeed(g, true); incLiveTiles(g); incShowProgress(g);
    if (ended && Date.now() - incTyped < 8000) return incPoll(true);  // you are typing: drawing everything anew would take it away
    if (ended) { await showIncognito(); incShowProgress(g); return; }
    await astLive(g.assistant);
    if (!incTick) incPoll(g.running, g.assistant.active);
  };
  incTimer = setTimeout(() => incTick?.(), running ? 1200 : helped ? 3000 : 15000);
}

// ---------- the live view: a radar, the newest finding, a log and how far each check is

const INC_LIVE = {  // short name and icon (24 x 24, lines) of each check, in the order they run
  passwords: ["Passwords", "M6 11h12v9H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11"],
  breaches: ["Leaks", "M12 4 21 20H3zM12 10v4M12 17v.1"],
  stealers: ["Computers", "M4 5h16v11H4zM2 20h20M9 8l6 5M15 8l-6 5"],
  accounts: ["Email traces", "M3 6h18v12H3zM3 7l9 6 9-6"],
  usernames: ["Usernames", "M12 12m-3.5 0a3.5 3.5 0 1 0 7 0a3.5 3.5 0 1 0-7 0M15.5 8.5V13a2.5 2.5 0 0 0 5 0v-1a8.5 8.5 0 1 0-3.5 6.9"],
  google: ["Google", "M19 8a8 8 0 1 0 1 4h-7"],
  mentions: ["Pages", "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"],
  copies: ["Old copies", "M4 7h16v13H4zM3 4h18v3H3zM9 12h6"],
};
const INC_SLICE = 360 / Object.keys(INC_LIVE).length;  // each check's part of the radar
const incSvg = (tag, at, ...kids) => { const x = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in at) x.setAttribute(k, at[k]); x.append(...kids); return x; };
const incTurn = (deg, r) => [105 + r * Math.sin(deg * Math.PI / 180), 105 - r * Math.cos(deg * Math.PI / 180)];  // a place on the radar, 0 is up

const incLive = (() => {
  const box = el("section", undefined, "panel inc-live"), L = { box, run: 0, last: 0, running: false, wait: [], shown: 0, tally: {}, timer: 0, hold: false };
  box.setAttribute("aria-label", "Live view of the check");
  L.head = el("div", undefined, "inc-live-head"); L.state = el("b"); L.count = el("span", undefined, "hint");
  L.stop = incSmall("Stop", async (e) => { L.stop.disabled = true; L.stop.textContent = "Stopping…"; try { await post("/api/incognito/stop", { how: e?.detail ? "mouse" : "keyboard" }); } catch { /* it goes on */ } });
  L.head.append(el("i"), L.state, L.stop, L.count);
  L.body = el("div");
  L.dots = incSvg("g", {});
  const svg = incSvg("svg", { viewBox: "0 0 210 210", "aria-hidden": "true" },
    ...[78, 52, 26].map((r) => incSvg("circle", { cx: 105, cy: 105, r, class: "ring" })),
    incSvg("g", { class: "sweep" }, incSvg("path", { d: "M105 105V27A78 78 0 0 0 49.8 49.8Z", class: "wedge" }), incSvg("path", { d: "M105 105V27", class: "hand" })),
    L.dots, incSvg("circle", { cx: 105, cy: 105, r: 4, class: "mid" }));
  L.icons = {}; L.bars = {};
  const bars = el("div", undefined, "inc-live-bars");
  Object.entries(INC_LIVE).forEach(([k, [name, path]], i) => {
    const [x, y] = incTurn((i + 0.5) * INC_SLICE, 93);  // the check's own icon sits around the edge of the radar
    const ic = incSvg("g", { class: "inc-spot", transform: `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(.7) translate(-12 -12)` }, incSvg("path", { d: path }), incSvg("title", {}, name));
    svg.append(ic); L.icons[k] = ic;
    const b = el("div"), track = el("span", undefined, "track"), fill = el("span", undefined, "fill"); track.append(fill); b.append(track, el("span", name)); bars.append(b); L.bars[k] = [b, fill];
  });
  const radar = el("div", undefined, "inc-radar"); radar.append(svg);
  L.card = el("div", undefined, "inc-hit"); L.card.setAttribute("role", "status");
  L.log = el("div", undefined, "inc-log");
  const right = el("div", undefined, "inc-live-right"), grid = el("div", undefined, "inc-live-grid");
  right.append(L.card, L.log); grid.append(radar, right); L.body.append(grid, bars); box.append(L.head, L.body);
  // a finding stays while the mouse or the keyboard is on it, so its link can be used
  const hold = (on) => () => { L.hold = on; };
  L.card.onmouseenter = hold(true); L.card.onmouseleave = hold(false);
  L.card.addEventListener("focusin", hold(true)); L.card.addEventListener("focusout", hold(false));
  return L;
})();

function incLiveCard(tone, what, title, text, url, pop) {
  const c = incLive.card, t = el("div");
  t.append(el("span", what, "what"), el("b", title), el("span", text, "hint"));
  c.className = "inc-hit " + tone + (pop ? " pop" : "");
  c.replaceChildren(t, ...(url ? [incLink("Open", url)] : []));
  if (pop) { c.style.animation = "none"; void c.offsetWidth; c.style.animation = ""; }  // so each one pops up anew
}

function incLiveDot(e, ping) {
  const i = Object.keys(INC_LIVE).indexOf(e.part), n = incLive.dots.childNodes.length, [cx, cy] = incTurn((i + 0.5) * INC_SLICE + (n * 37) % 34 - 17, 22 + (n * 23) % 52);
  if (i < 0) return;
  const g = incSvg("g", { class: e.bad ? "bad" : "" }, incSvg("circle", { cx, cy, r: 4.5 }));
  if (ping) g.prepend(incSvg("circle", { cx, cy, r: 4.5, class: "ping" }));
  incLive.dots.append(g);
}

function incLiveLog(e) {
  const text = e.kind === "found" ? `Found: ${e.title}` : e.text, x = el("div", undefined, e.kind === "found" ? (e.bad ? "bad" : "hit") : e.kind === "skipped" ? "bad" : "");
  x.append(el("time", new Date(e.time * 1000).toLocaleTimeString("en-GB")), " ", text); x.title = text;
  incLive.log.append(x);
  while (incLive.log.childNodes.length > 4) incLive.log.firstChild.remove();
}

function incLiveNext() {  // one finding after another; faster when many wait
  const L = incLive, e = L.hold ? null : L.wait.shift();
  L.timer = 0;
  if (L.hold) { L.timer = setTimeout(incLiveNext, 300); return; }
  if (!e) { incLiveHead(); return; }
  L.shown++;
  incLiveCard(e.bad ? "bad" : "hit", incYou(e.what, (L.g.name || "").split(" ")[0]), e.title, e.text + (L.wait.length ? ` · ${L.wait.length} more waiting` : ""), e.url, true);
  incLiveDot(e, true); incLiveHead();
  L.timer = setTimeout(incLiveNext, L.wait.length > 15 ? 600 : L.wait.length > 5 ? 1200 : 2500);
}

function incLiveHead() {
  const L = incLive, g = L.g, busy = g.running || L.wait.length || L.timer, now = (g.parts || []).find((p) => p.state === "now");
  L.box.classList.toggle("on", !!busy); L.box.classList.toggle("scan", !!g.running); L.box.classList.toggle("idle", !g.started);
  L.stop.hidden = !g.running;
  if (!g.running || !g.stop) { L.stop.disabled = false; L.stop.textContent = "Stop"; }
  if (!g.started) { L.state.textContent = "Ready to scan"; L.count.textContent = ""; for (const [b] of Object.values(L.bars)) b.className = ""; incLiveCard("", "Ready", "Choose a scan above", "Quick Scan takes up to two minutes. Deep Scan uses every tool and can take hours."); return; }
  L.state.textContent = g.running ? ({ quick: "Quick scan", deep: "Deep scan" }[g.depth] || "Scanning") + (g.name ? " " + g.name : "") + (now ? ": " + INC_LIVE[now.id][0].toLowerCase() : "") : busy ? "Showing what was found" : (g.stop ? "Scan stopped" : "Scan finished") + (g.name ? ": " + g.name : "");
  const all = Object.values(L.tally).reduce((a, b) => a + b, 0), things = (n) => `${n} ${n === 1 ? "thing" : "things"} found`;
  L.count.textContent = (busy ? things(L.shown) : things(all)) + (g.waiting ? ` · ${g.waiting} more ${g.waiting === 1 ? "person" : "people"} to check` : "");
  for (const [k, [b, fill]] of Object.entries(L.bars)) {
    const p = (g.parts || []).find((x) => x.id === k);
    b.hidden = !p;
    if (!p) { L.icons[k].setAttribute("class", "inc-spot"); continue; }
    fill.style.width = (p.state === "done" ? 100 : p.state === "now" ? Math.max(4, Math.min(97, 100 * p.done / (p.total || 1))) : 0) + "%";
    b.className = p.state; b.lastChild.textContent = INC_LIVE[k][0] + (p.state === "skipped" ? ": skipped" : "");
    L.icons[k].setAttribute("class", "inc-spot " + p.state);
  }
  if (busy) return;
  const t = L.tally, bit = (n, one, many) => (n ? [`${n} ${n === 1 ? one : many}`] : []), skipped = (g.parts || []).filter((p) => p.state === "skipped").length;
  const text = [...bit(t.passwords, "password to change", "passwords to change"), ...bit(t.stealers, "infected computer", "infected computers"), ...bit(t.breaches, "leak", "leaks"), ...bit((t.accounts || 0) + (t.usernames || 0) + (t.google || 0), "account", "accounts"),
    ...bit(t.mentions, "page or podcast", "pages and podcasts"), ...bit(t.copies, "old copy", "old copies"), ...bit(skipped, "check skipped", "checks skipped")].join(" · ");
  incLiveCard("done", g.stop ? "Stopped" : "Done", all ? things(all) : "Nothing new found", text || "Details are below");
}

function incLiveFeed(g, polled) {  // what the server says: draw what is new
  const L = incLive;
  if (g.started !== L.run) {  // another check: start from nothing
    clearTimeout(L.timer);
    Object.assign(L, { run: g.started, last: 0, wait: [], shown: 0, tally: {}, timer: 0, hold: false });
    L.dots.replaceChildren(); L.log.replaceChildren();
    if (g.running) incLiveCard("", "Working", incYou("Looking for traces of you", (g.name || "").split(" ")[0]), "Findings appear here");
    // a page opened in the middle of a check: what was found before is on the radar already, not shown one by one
    L.skip = polled || (g.running && Date.now() / 1000 - g.started < 10) ? 0 : g.last;
  }
  L.g = { ...g, events: undefined };
  for (const e of g.events || []) {
    if (e.n <= L.last) continue;
    L.last = e.n; incLiveLog(e);
    if (e.kind !== "found") continue;
    L.tally[e.part] = (L.tally[e.part] || 0) + 1;
    if (e.n <= L.skip) { L.shown++; incLiveDot(e); } else L.wait.push(e);
  }
  if (L.wait.length && !L.timer) incLiveNext(); else incLiveHead();
}

function incLiveTiles(g) {  // the numbers below count along
  if (!g.running || g.person !== incPerson) return;
  for (const [k, n] of Object.entries(g.live || {})) {
    if (k === "pages") continue;  // this tile counts what you marked correct, which a scan does not change
    for (const v of document.querySelectorAll(k === "accounts" ? '.inc-tiles[data-page="scan"] .inc-tile[data-k="usernames"] .val' : `.inc-tile[data-k="${k}"] .val`)) if (v.textContent !== incNum(n)) { v.textContent = incNum(n); v.classList.remove("bump"); void v.offsetWidth; v.classList.add("bump"); }
  }
}

// ---------- the tiles: one number each, with its change since the last check

function incTiles(d, page) {
  const s = d.summary, h = d.history, r = page === "scan" ? incSince(d) : d.results, b = d.brokers;
  const acctVal = page === "scan" ? s.accounts_now : s.accounts_sure;  // scan: found in this scan; dashboard: only the ones you marked correct
  const acctSub = page === "scan" ? "found in this scan" : "you marked correct";
  const count = (st) => b.filter((x) => x.status === st).length;
  const box = el("div", undefined, "inc-tiles"); box.dataset.page = page || "";  // a refresh re-renders with the same page meaning
  const tile = (k, label, v, sub, { done = true, bad = false, hot = false, badge = null, trend = [], quiet = false, open, graph = null, tip = null }) => {
    const t = el("button", undefined, "inc-tile"), head = el("span", undefined, "lab"), change = trend.length > 1 ? trend[trend.length - 1] - trend[trend.length - 2] : 0;
    t.type = "button"; t.dataset.k = k; t.onclick = open;
    head.append(incYou(label), ...(badge ? [badge] : []));
    t.append(head, el("span", done ? incNum(v) : "–", "val" + (done && hot && v ? " hot" : "")), el("span", done ? incYou(String(sub)) : "Not checked yet", "sub"));
    if (change) t.title = `${Math.abs(change)} ${change > 0 ? "more" : "fewer"} than in the check before`;
    t.append(graph || incSpark(trend, quiet ? "quiet" : bad && change > 0 ? "hot" : ""));
    if (!tip) { box.append(t); return; }
    const wrap = el("div", undefined, "inc-tile-tip"); wrap.append(t, tip); box.append(wrap);  // a button of its own, so it cannot be inside the tile
  };
  for (const [k, label, v, sub, bad] of [
    ["passwords", "Leaked passwords", s.passwords, r.passwords && `of ${incNum(s.passwords_total)} in the vault`, true],
    ["stealers", "Infected computers", s.stealers, r.stealers && "whose passwords a virus copied", true],
    ["breaches", "Leaked emails", s.breaches, r.breaches && "known data breaches", true],
    ["google", "Public Google accounts", s.google, r.google && "behind your emails", false],
    ["usernames", "Accounts found", acctVal, (r.usernames || r.accounts) && acctSub, false],
    ["mentions", "Pages about you", s.pages_sure, r.mentions && `you marked correct${s.pages_open ? `, ${incNum(s.pages_open)} to check` : ""}`, false],
  ]) {
    if (/^(passwords|stealers)$/.test(k) && !d.parts[k]) continue;
    const at = k === "usernames" && !r.usernames ? "accounts" : k, done = !!r[at], key = k === "usernames" ? "accounts" : k;
    const was = k === "mentions" ? h.map((x) => x.pages_sure).filter((n) => n !== undefined) : h.map((x) => x[key] ?? 0);
    const trend = !done ? [] : k === "usernames" ? was : [...was.slice(0, -1), v || 0];  // what you marked since the last scan counts too, so the line ends at the number shown
    tile(k, label, v, sub, { done, bad, hot: /^(passwords|stealers)$/.test(k), badge: bad && done ? incBadge(v ? "bad" : "good", v ? "Take action" : "Clear") : null, trend, quiet: k === "mentions" && !s.pages_open, tip: k === "passwords" && v ? secTip() : null, open: () => incOpen(at) });
  }
  // brokers are tracked by hand, so they have no trend over time: a proportion bar instead of a line
  const open = count("found") + count("asked");
  tile("brokers", "Data brokers with your data", open, `${incNum(count("removed"))} removed\u2002 ${count("public") ? incNum(count("public")) + " public by law\u2002 " : ""}${incNum(count(""))} not checked`,
    { open: () => vwTo("tools", "inc-brokers"), graph: incTileBar([[count("found"), "found", "with your data"], [count("asked"), "asked", "asked to remove"], [count("removed"), "removed", "removed"], [count("public"), "public", "public by law"], [count(""), "none", "not checked yet"]]) });
  if (!incPerson) box.append(vwNet());
  return box;
}

function incBadge(kind, text) { return el("span", text, "inc-badge " + kind); }

function incSpark(vals, cls) {  // a filled line through the last checks, a baseline, and a dot at the newest one
  const w = 280, hgt = 48, pad = 5, base = hgt - pad, span = hgt - pad * 2;
  const nums = (vals || []).map((n) => Math.max(0, +n || 0)), v = nums.length > 1 ? nums : [nums[0] || 0, nums[0] || 0];  // one check draws a flat line at its own value
  const top = Math.max(...v, 1), step = (w - pad * 2) / (v.length - 1);
  const pts = v.map((x, i) => [pad + i * step, base - (x / top) * span]), line = pts.map((p) => p.map((n) => n.toFixed(1)).join(",")).join(" "), [lx, ly] = pts[pts.length - 1];
  return incSvg("svg", { viewBox: `0 0 ${w} ${hgt}`, class: "inc-spark " + (cls || ""), "aria-hidden": "true" },
    incSvg("line", { x1: pad, y1: base.toFixed(1), x2: w - pad, y2: base.toFixed(1), class: "axis" }),
    incSvg("polygon", { points: `${pad},${base} ${line} ${w - pad},${base}`, class: "area" }),
    incSvg("polyline", { points: line, class: "line" }), incSvg("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: 4, class: "dot" }));
}
function incTileBar(parts) {  // a small proportion bar: [count, className, label] for each slice, for a tile whose number has no trend over time
  const bar = el("div", undefined, "inc-tilebar"), total = parts.reduce((a, [n]) => a + n, 0);
  for (const [n, kind, label] of parts) if (n) { const s = el("span", undefined, "seg " + kind); s.style.width = (100 * n / total) + "%"; s.title = `${incNum(n)} ${label}`; bar.append(s); }
  if (!total) bar.append(el("span", undefined, "seg empty"));
  return bar;
}

// ---------- charts, only where there is something to show

function incCharts(d) {  // four columns of cards; the cards say what there is, so an empty one is left out
  const r = d.results, cols = [[], [], [], []], leaks = new Map();
  for (const x of r.breaches?.items || []) for (const b of x.breaches) leaks.set(b.name.toLowerCase(), b);
  const years = {};
  for (const b of leaks.values()) { const y = /^(19|20)\d\d/.exec(b.date || "")?.[0]; if (y) years[y] = (years[y] || 0) + 1; }
  const ys = Object.keys(years).map(Number);
  if (ys.length) {
    const from = Math.max(Math.min(...ys), Math.max(...ys) - 11), all = [];
    for (let y = from; y <= Math.max(...ys); y++) all.push([String(y), years[y] || 0]);
    cols[0].push(incChart("Leaks by year", "When the breaches happened", incColumns(all, (n) => `${n} ${n === 1 ? "leak" : "leaks"}`)));
  }
  const kinds = {};
  for (const b of leaks.values()) for (const k of b.data || []) kinds[k] = (kinds[k] || 0) + 1;
  const top = Object.entries(kinds).sort((a, b) => b[1] - a[1]).slice(0, 8);
  if (top.length) cols[0].push(incChart("What leaked", "Kinds of data in those breaches", incBars(top, (n) => `in ${n} ${n === 1 ? "leak" : "leaks"}`, "hot")));
  if (d.brokers.some((b) => b.status)) cols[0].push(incChart("Data brokers", incYou("Where your data is being held"), incStack(d)));
  const users = (r.usernames?.items || []).map((x) => [x.username, x.sites.filter((s) => s.found === true).length]).filter(([, n]) => n).sort((a, b) => b[1] - a[1]);
  if (users.length) cols[1].push(incChart("Accounts per username", "Where the usernames are registered", incBars(users.slice(0, 16), (n) => `${n} ${n === 1 ? "site" : "sites"}`, "hot")));
  if (d.platforms.count) {
    const names = Object.fromEntries(d.platforms.types.map((x) => [x.name, x.platforms.map((y) => y.name)])), body = el("div");
    body.append(incBars(d.platforms.types.map((x) => [x.name, x.platforms.length]), (n, k) => `${n} ${n === 1 ? "platform" : "platforms"} (${names[k].slice(0, 8).join(", ")}${n > 8 ? ` and ${n - 8} more` : ""})`), btn("See the platforms", () => dosPlatforms(), "link"));
    cols[1].push(incChart(incYou("Where your accounts are"), `${incNum(d.platforms.count)} ${d.platforms.count === 1 ? "platform" : "platforms"}, by type`, body));
    const social = d.platforms.types.find((x) => x.name === "Social media")?.platforms || [];
    if (social.length) {
      const all = el("div"), rows = social.map((y) => [y.name, y.finds.length]).sort((a, b) => b[1] - a[1]);
      all.append(incBars(rows.slice(0, 16), (n) => `${n} ${n === 1 ? "account" : "accounts"}`), btn(rows.length > 16 ? `See all ${rows.length}` : "Look through them", () => dosPlatforms("Social media"), "link"));
      cols[2].push(incChart("Social media platforms", "Accounts on social media platforms", all));
    }
  }
  if (d.subs.total) cols[3].push(nwsChart(d.subs));
  const waits = incRequests(d).length, gone = incRequestsDone(d).length, s = d.summary;
  if (waits + gone) cols[3].push(incChart("Removal requests", "Active and successful requests", incShare([["Active", waits, "st-asked"], ["Removed", gone, "st-removed"]], waits ? btn("See the active ones", () => vwTo("dashboard", "inc-removals"), "link") : "")));
  if (s.accounts_sure) cols[2].push(incChart("Account pulse", "Accounts marked Correct", incShare([["Active", s.accounts_active, "st-none"], ["Old", s.accounts_old, "st-stuck"], ["Not set yet", s.accounts_sure - s.accounts_active - s.accounts_old, "st-none-yet"]], btn("See the accounts", () => dosPlatforms(), "link"))));
  const full = cols.filter((c) => c.length);
  if (!full.length) return null;
  const g = el("div", undefined, "inc-charts");
  g.id = "inc-charts";
  for (const c of full) { const x = el("div"); x.append(...c); g.append(x); }
  return g;
}

function incChart(title, sub, body) {
  const f = el("figure", undefined, "inc-chart panel");
  const cap = el("figcaption");
  cap.append(el("strong", title), el("span", sub, "hint"));
  f.append(cap, body);
  return f;
}

function incTip(node, text) {  // hover and keyboard focus show the value
  node.dataset.tip = text; node.tabIndex = 0; node.setAttribute("aria-label", text);
  return node;
}
document.addEventListener("pointerover", (ev) => incTipShow(ev.target.closest?.("[data-tip]")));
document.addEventListener("focusin", (ev) => incTipShow(ev.target.closest?.("[data-tip]")));
document.addEventListener("pointerout", (ev) => { if (ev.target.closest?.("[data-tip]")) incTipShow(null); });
document.addEventListener("focusout", () => incTipShow(null));
function incTipShow(node) {
  let tip = $("inc-tip");
  if (!node) { if (tip) tip.hidden = true; return; }
  if (!tip) { tip = el("div", undefined, "inc-tip"); tip.id = "inc-tip"; tip.setAttribute("role", "tooltip"); document.body.append(tip); }
  tip.textContent = node.dataset.tip; tip.hidden = false;
  const b = node.getBoundingClientRect(), w = tip.offsetWidth;
  tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, b.left + b.width / 2 - w / 2)) + "px";
  tip.style.top = Math.max(8, b.top - tip.offsetHeight - 8) + "px";
}

function incBars(rows, unit, cls = "") {  // horizontal bars, value at the tip
  const max = Math.max(1, ...rows.map(([, n]) => n)), box = el("div", undefined, ("inc-bars " + cls).trim());
  for (const [name, n] of rows) {
    const row = incTip(el("div", undefined, "inc-brow"), `${name}: ${unit(n, name)}`);
    const track = el("span", undefined, "track"), fill = el("span", undefined, "fill");
    fill.style.width = (n / max) * 100 + "%";
    track.append(fill);
    row.append(el("span", name, "name"), track, el("span", incNum(n), "num"));
    box.append(row);
  }
  return box;
}

function incColumns(cols, unit) {  // one column per year from one baseline
  const max = Math.max(1, ...cols.map(([, n]) => n)), box = el("div", undefined, "inc-cols");
  for (const [name, n] of cols) {
    const c = incTip(el("div", undefined, "col"), `${name}: ${unit(n)}`), bar = el("span", undefined, "bar");
    bar.style.height = (n / max) * 100 + "%";
    if (n) bar.append(el("b", incNum(n)));
    c.append(bar, el("span", name, "yr"));
    box.append(c);
  }
  return box;
}

const incStack = (d) => incShare(["", "found", "asked", "public", "none", "removed"].map((st) => [d.statuses[st], d.brokers.filter((b) => b.status === st).length, "st-" + (st || "none-yet")]).filter(([, n]) => n));
function incShare(rows, more = "") {  // one bar, a segment per [name, how many, colour], with a legend: never colour alone
  const box = el("div"), bar = el("div", undefined, "inc-stack"), key = el("div", undefined, "inc-key"), all = rows.reduce((a, [, n]) => a + n, 0);
  for (const [name, n, cls] of rows) {
    if (n) { const seg = incTip(el("span", undefined, cls), `${name}: ${incNum(n)} of ${incNum(all)}`); seg.style.flexGrow = n; bar.append(seg); }
    const k = el("span");
    k.append(el("i", undefined, cls), name, el("b", incNum(n)));
    key.append(k);
  }
  box.append(bar, key, more);
  return box;
}

// ---------- removal requests: one row per open GDPR request (a data broker, or a page/account you asked a site to delete)

const incNow = (b) => b.late || !!b.refused;  // it is your turn: they did not answer in time, or refused
const incHost = (b) => { if (b.host || !b.site) return b.host || ""; try { return new URL(b.site).hostname.replace(/^www\./, ""); } catch { return ""; } };
const incRequests = (d) => [...d.brokers.filter((b) => b.status === "asked"), ...d.asks.filter((b) => b.status === "asked" && !b.engine)];
const incRequestsDone = (d) => [...d.brokers.filter((b) => b.status === "removed"), ...d.asks.filter((b) => b.status === "done" && !b.engine && b.letters.some((x) => x.kind === "erase" || x.kind === "both"))];  // not a question that was answered
const incReq = { find: "", who: "" };  // what is typed in the search, also after the list was drawn anew
function incReqWords(d) {  // -> what a request can be found by: the company, its website and addresses, and the usernames and emails it is about
  const by = new Map(), mails = d.targets.emails;
  const own = (b) => { const show = b.show || [], n = show.filter((x) => mails.includes(x)).length; return show.filter((x) => mails.length < 2 || n < mails.length || !mails.includes(x)); };  // a letter that gives all your emails is not about one of them
  for (const e of d.dossier.edges) if (/^(user|email|phone):/.test(e.a)) by.set(e.b, [...(by.get(e.b) || []), e.a.slice(e.a.indexOf(":") + 1)]);
  return (b) => [b.name, incHost(b), b.site, b.to, ...(b.letters || []).map((x) => x.to), b.box, b.found, b.copy, b.leak, b.about, ...own(b),
    ...[...(b.about || "").split("\n"), ...(b.found || "").split("\n").flatMap((u) => ["account/" + u.trim(), "page/" + u.trim()])].flatMap((k) => by.get(k) || [])].filter(Boolean).join("\n").toLowerCase();
}
function incRemovals(d) {
  const when = (b) => (incNow(b) ? b.due || 1 : b.due || 9e12), first = 10;
  const reqs = incRequests(d).sort((a, b) => incNow(b) - incNow(a) || when(a) - when(b));
  const sec = el("section", undefined, "inc-removals-sec"); sec.id = "inc-removals"; sec.hidden = !reqs.length;
  sec.append(vwTitle("Removal requests", "Time since you requested data removal"));
  if (incReq.who !== incPerson) Object.assign(incReq, { find: "", who: incPerson });
  const list = el("div", undefined, "inc-removals-list"), bar = el("div", undefined, "inc-bar inc-removals-find"), find = el("input", undefined, "nws-find"), said = el("span", "", "hint");
  const words = incReqWords(d), text = new Map(), rows = new Map(), made = (b) => rows.get(b) || (rows.set(b, incRemoval(b)), rows.get(b));  // a row is made once, so its Undo lives on while you type
  const draw = () => {
    const w = incReq.find.toLowerCase().split(/\s+/).filter(Boolean), of = (b) => text.get(b) || (text.set(b, words(b)), text.get(b));
    const fit = w.length ? reqs.filter((b) => w.every((x) => of(b).includes(x))) : reqs, all = w.length || incShown.has("removals");
    list.replaceChildren(...(all ? fit : fit.slice(0, first)).map(made), ...(!all && fit.length > first ? [incSmall(`Show all ${fit.length}`, () => { incShown.add("removals"); draw(); })] : []));
    list.hidden = !fit.length; said.textContent = !w.length ? "" : fit.length ? `${fit.length} of ${reqs.length} ${reqs.length === 1 ? "request" : "requests"}` : "No request fits this search";
  };
  find.type = "search"; find.id = "inc-req-find"; find.maxLength = 200; find.autocomplete = "off"; find.placeholder = "Username, website or email"; find.value = incReq.find;
  find.setAttribute("aria-label", "Search the removal requests by username, website or email"); said.setAttribute("role", "status");
  find.oninput = () => { incReq.find = find.value; draw(); };
  bar.append(find, said); draw(); sec.append(bar, list);
  return sec;
}
function incRemovalDays(b) {  // [days, the words after it]. No number: there is nothing left for you to send
  if (!incNow(b) && !b.due) return ["", "Waiting, no next action"];
  const n = incNow(b) ? 0 : Math.max(1, Math.ceil((b.due - Date.now() / 1000) / 86400));
  return [String(n), n === 1 ? " day until next action" : " days until next action"];
}
function incRemoval(b) {
  const row = el("div", undefined, "inc-removal"), who = el("div", undefined, "inc-removal-who"), host = incHost(b), [n, words] = incRemovalDays(b), left = el("span", undefined, "inc-removal-days");
  who.append(el("b", b.name)); if (host && host.toLowerCase() !== b.name.toLowerCase()) who.append(el("small", host));
  if (n) left.append(el("b", n, incNow(b) ? "hot" : "")); left.append(words);
  const take = btn("Take action", () => ltrWrite(b.next || "remind", b), "small");
  take.disabled = !incNow(b); take.title = b.refused ? "They refused. Send the complaint." : b.late ? "They have not answered in time. Send the next step." : "Clickable once the time they have to answer has passed.";
  const acts = el("div", undefined, "inc-bar"), more = btn("Details", () => incRemovalInfo(b), "small");
  more.setAttribute("aria-label", "Details of the request to " + b.name);
  acts.append(more, take, incRemovalRemoved(b, !b.own));
  row.append(who, left, acts);
  return row;
}
async function incRemovalInfo(b) {  // everything that is known about one request
  const go = await openForm(b.name, incNow(b) ? "Take action" : "OK", (box) => {
    const list = el("dl", undefined, "inc-removal-info"), link = (u) => { if (!/^https?:\/\//.test(u)) return el("span", u); const a = incLink(u, u); a.className = ""; return a; };
    const row = (name, ...what) => { const rows = what.filter(Boolean); if (rows.length) { const v = el("dd"); for (const x of rows) { const l = el("div"); l.append(x); v.append(l); } list.append(el("dt", name), v); } };
    const first = [...b.letters].reverse().find((x) => !["remind", "complain"].includes(x.kind)), step = LTR_KINDS[b.next]?.toLowerCase(), [n, words] = incRemovalDays(b);
    row("You asked", b.leak ? `What leaked at ${b.leak}` : b.copy ? "Delete old copies of a page" : LTR_KINDS[first?.kind || "erase"]);
    row("Status", ltrWhen(b));
    row("Next action", n ? `Send a ${step}${incNow(b) ? " now" : ` in ${n}${words.replace(" until next action", "")} if they do not answer`}` : b.letters.some((x) => x.kind === "complain") ? "None. Your complaint is with the Data Protection Inspectorate" : "None. You have done what you can");
    row("Website", b.site && link(b.site));
    row("Their address", b.to || "Not known"); if (b.removal) row("Their form", link(b.removal));
    row("Your mailbox", b.box);
    row("About", ...(b.copy ? [link(b.copy)] : (b.found || "").split("\n").map((x) => x.trim()).filter(Boolean).map(link)));
    row("Your details in it", ...(b.show || []));
    row("How it harms you", b.harm); row("Your note", b.note);
    box.append(list);
    const said = ltrSaid(b);
    for (const x of said) x.addEventListener("click", (ev) => { if (ev.target.closest("button")) $("form").close(); }, true);  // its buttons open the next dialog
    box.append(...said, ltrPast(b));
    return () => null;
  }, async () => incNow(b));
  if (go) await ltrWrite(b.next || "remind", b);
}
function incRemovalRemoved(b, isBroker) {  // marks everything removed; first turns into "Undo" for 3 seconds to catch a false click
  const btnEl = incSmall("Removed", null); let timer = null;
  const commit = async () => {
    try {
      if (isBroker) await post(incUrl("/broker"), { id: b.id, status: "removed" });
      else if (b.about) await post(incUrl("/mark"), { keys: b.about.split("\n"), value: "gone" });
      else await post(incUrl("/letter/settle"), { id: b.id, what: "done" });
      await dosFresh();
    } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); btnEl.textContent = "Removed"; btnEl.classList.remove("undo"); }
  };
  btnEl.onclick = () => {
    if (timer) { clearTimeout(timer); timer = null; btnEl.textContent = "Removed"; btnEl.classList.remove("undo"); return; }
    btnEl.textContent = "Undo"; btnEl.classList.add("undo");
    timer = setTimeout(() => { timer = null; commit(); }, 3000);
  };
  return btnEl;
}

// ---------- the findings, one panel per check

function incCollapseAll() {  // a bar that stays in view and folds (or unfolds) every review panel at once
  const bar = el("div", undefined, "inc-collapse-bar"), b = btn("Collapse all", () => {
    const folds = [...bar.parentNode.querySelectorAll(".fold")], anyOpen = folds.some((p) => !p.classList.contains("closed"));
    for (const p of folds) { p.classList.toggle("closed", anyOpen); vwFolds.set(p.id, !anyOpen); p.querySelector(".fold-btn")?.setAttribute("aria-expanded", String(!anyOpen)); }
    b.textContent = anyOpen ? "Expand all" : "Collapse all";
  }, "small");
  bar.append(b);
  return bar;
}

const incComputer = (email, c) => "stealer/" + [email, c.date, c.computer, c.virus].join("|");
function incPartNote(k, d) {
  const r = incSince(d)[k], left = r ? dosLeft(k, d) : 0;
  return !r ? "Not checked yet" : (left ? `${left} to look at · ` : "") + incWhen(r.time);
}
function incPartSub(k, r, d) {  // the line under a card's title
  const items = r?.items || [], n = (c, one, many) => `${incNum(c)} ${c === 1 ? one : many}`;
  if (k === "passwords") { const bad = items.filter((x) => d.leaked[x.where]).length; return !r ? "Which passwords in the vault are known from leaks" : bad ? `${bad} of ${items.length} ${items.length === 1 ? "password" : "passwords"} ${bad === 1 ? "is in known leaks. Change it, and do not use it" : "are in known leaks. Change them, and do not use them"} anywhere` : `None of your ${items.length} passwords is in the known leaks`; }
  if (k === "stealers") return "From Hudson Rock, which collects what password-stealing viruses copied. Only your emails are sent to it";
  if (k === "breaches") return r ? `${n(items.filter((x) => x.breaches.length).length, "email is", "emails are")} in known leaks` : "Which known leaks hold your emails";
  if (k === "google") return "Which emails lead to a public Google account";
  if (k === "usernames") return "Which platforms have accounts with your usernames";
  if (k === "accounts") return "Which platforms show that your email address is used there";
  if (k === "mentions") return "Pages that were opened to see if your name is there";
  return "When a page is marked Removed, this looks whether the Internet Archive (web.archive.org) still shows an old copy of it";
}
function incPart(k, name, r, d) {
  const p = el("section", undefined, "panel inc-part"), foot = el("div", undefined, "inc-bar foot");
  p.id = "inc-" + k;
  p.append(vwHead(incYou(name), incYou(incPartSub(k, r, d)), ...(k === "passwords" ? [secTip("head")] : []), el("span", incPartNote(k, d), "hint when")));
  incPartBody(p, k, r, d);
  foot.append(btn(r ? "Check again" : "Check now", async () => {
    try { incStarted(await post(incUrl("/run"), { parts: [k] })); incLive.box.scrollIntoView({ behavior: "smooth", block: "center" }); }
    catch (e) { await question({ title: "Not started", text: e.message, ok: "OK" }); }
  }));
  p.append(foot);
  return vwFold(p, dosLeft(k, d) > 0);
}
function incPartBody(p, k, r, d) {
  if (k === "google" && d.installed?.ghunt && (!d.installed.ghunt_signed_in || d.installed.ghunt_out)) {
    const x = el("p", d.installed.ghunt_out ? "GHunt's Google sign-in has run out. " : "This check needs a Google sign-in for GHunt. ", "hint inc-src"); x.append(btn("Sign in under Settings", () => openSettings("google"), "link")); p.append(x);
  }
  if (k === "mentions") p.append(incOwnBrowser(d), incAddPage(), el("p", `The next check makes ${d.plan} searches, about ${Math.max(1, Math.round(d.plan * 8 / 60))} min, plus news and podcasts, then opens the pages. Other names, words about ${incPerson ? "them" : "you"} and the sites to look in are in Settings, under Scans.`, "hint inc-src"));
  if (!r) return;
  const items = r.items || [];
  if (r.left?.length) p.append(el("p", `Not reached in the last scan: ${r.left.slice(0, 6).join(", ")}${r.left.length > 6 ? ` and ${r.left.length - 6} more` : ""}. The next scan starts with ${r.left.length === 1 ? "it" : "them"}.`, "hint inc-src"));
  const row = (title, small, ...extra) => {
    const x = el("div", undefined, "item inc-row"), t = el("span");
    t.append(title);
    if (small) t.append(el("small", small));
    x.append(t, ...extra);
    return x;
  };
  // long lists show the first few, with a button for the rest
  const some = (box, rows, first = 6) => {
    rows.slice(0, first).forEach((x) => box.append(x));
    if (rows.length > first) box.append(incSmall(`Show all ${rows.length}`, (ev) => { ev.currentTarget.replaceWith(...rows.slice(first)); }));
  };
  if (k === "passwords") {
    const bad = items.filter((x) => d.leaked[x.where]).sort((a, b) => b.count - a.count || d.leaked[b.where].sure - d.leaked[a.where].sure);
    some(p, bad.map((x) => dosRow(row(x.where, d.leaked[x.where].say, dosButtons("password/" + x.where)), "password/" + x.where)));
    if (bad.length) p.append(el("p", "Changed one already? Put the new password in the vault, then check again: leaks from before the change no longer count.", "hint inc-src"));
    if (d.unchecked.length) {
      const x = el("p", `Not looked up in leaks, because ${d.unchecked.length === 1 ? "it is" : "they are"} not among your emails: ${d.unchecked.slice(0, 6).join(", ")}${d.unchecked.length > 6 ? ` and ${d.unchecked.length - 6} more` : ""}. `, "hint inc-src");
      x.append(btn("Add in Settings", () => openSettings("about"), "link")); p.append(x);
    }
  }
  if (k === "stealers") {
    for (const x of items) {
      if (!x.computers.length) p.append(row(x.email, "Not among the computers it knows."));
      for (const c of x.computers) p.append(dosRow(row(c.computer || "Unknown computer", [x.email, incDate(c.date) && "infected " + incDate(c.date), c.system, c.virus && "virus " + c.virus, c.sites + c.work > 0 && `passwords of about ${incNum(c.sites + c.work)} sites`].filter(Boolean).join(" · "), dosButtons(incComputer(x.email, c))), incComputer(x.email, c)));
    }
    const more = el("p", undefined, "hint inc-src"); more.append(incLink("Open Hudson Rock", "https://www.hudsonrock.com/free-tools")); p.append(more);
  }
  if (k === "copies") {
    if (!items.length) p.append(el("p", "No page is marked Removed yet."));
    for (const x of [...items].sort((a, b) => !!b.found - !!a.found)) {
      p.append(row(x.title, x.found ? `Copies from ${incDate(x.first)} to ${incDate(x.last)}` : x.found === false ? "No copy" : "The Archive did not answer. Check again later.",
        ...(x.found ? [ltrArchive(x.url, { cls: "main", when: () => dos.d.copies.includes(x.url) }), incLink("Open the copy", x.link)] : [])));
    }
  }
  if (k === "breaches") for (const x of items) {
    const top = el("div", undefined, "inc-who"), who = el("span", x.email), n = x.breaches.length; who.append(el("small", "Source: " + x.source));
    top.append(who, el("span", n ? `${n} ${n === 1 ? "leak" : "leaks"}` : "No known leaks", n ? "no" : "yes")); p.append(top);
    some(p, [...x.breaches].sort((a, b) => String(b.date).localeCompare(String(a.date))).map((b) => {
      const y = row(b.name + (b.domain ? ` (${b.domain})` : ""), [incDate(b.date) || b.date, b.data.join(", ")].filter(Boolean).join(" · "), dosButtons("leak/" + b.name), ...ltrLeak(b.name, b.domain));
      for (const [how, say] of [["leaks", "Your password for "], ["maybe", "Maybe your password for "]]) {  // which lines of the vault it gave away
        const held = Object.keys(d.leaked).filter((w) => d.marks["password/" + w] !== "not" && d.leaked[w][how].includes(b.name));
        if (held.length) y.firstChild.append(el("small", say + held.slice(0, 3).join("; ") + (held.length > 3 ? ` and ${held.length - 3} more` : ""), "error"));
      }
      return dosRow(y, "leak/" + b.name);
    }));
  }
  if (k === "accounts") for (const x of items) {
    p.append(el("h3", x.email));
    if (x.checked) p.append(el("p", x.checked + ". Site checks that would message you, or that pose as a browser to get past a site's protection, are left out.", "hint inc-src"));
    if (x.error) p.append(el("p", x.error, "error"));
    for (const a of x.accounts) p.append((a.found === true ? dosRow : (z) => z)(row(a.site, (a.found === true ? "Found" : a.found === false ? "Not found" : "Not sure") + (a.count ? ` (${a.count})` : ""), ...(a.found === true ? [dosButtons("account/" + a.url)] : []), incLink("Open", a.url)), "account/" + a.url));
  }
  if (k === "usernames") for (const x of items) {
    const found = x.sites.filter((s) => s.found === true);  // only confirmed accounts; sites with a missing profile or that did not answer are left out
    p.append(el("h3", `${x.username}: found on ${found.length} ${found.length === 1 ? "site" : "sites"}`));
    p.append(el("p", "Checked with " + Object.entries(x.checked || {}).map(([k, v]) => `${k} (${v})`).join(", ") + ". Each platform is shown once. Open each one: it may be someone else.", "hint inc-src"));
    for (const e of x.errors || []) p.append(el("p", e, "error"));
    const about = (s) => [s.old && "From an earlier deep scan", `Found by ${(s.by || []).join(", ")}`, ...Object.entries(s.info || {}).map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`)].filter(Boolean).join(" · ");
    if (found.length > 1) p.append(dosAll(found.map((s) => "account/" + s.url)));
    some(p, found.map((s) => dosRow(row(s.site, about(s), dosButtons("account/" + s.url, { life: true }), incLink("Open", s.url)), "account/" + s.url)), 8);
    if (x.by_hand?.length) p.append(incByHand(x, row));
  }
  if (k === "google") for (const x of items) {
    if (x.error && !x.found) { p.append(row(x.email, x.error)); continue; }
    if (!x.found) { p.append(row(x.email, "No public Google account found.")); continue; }
    const facts = [x.error && `From an earlier scan, the last one did not work: ${x.error.replace(/\.$/, "")}`, x.name && `Name shown: ${x.name}`, x.own_photo ? "Has its own profile picture" : "Default profile picture",
      x.last_edit && `Profile last changed: ${x.last_edit}`, x.maps_reviews == null ? "Maps: Google did not say, look at the Maps profile" : `Maps: ${x.maps_reviews} reviews, ${x.maps_photos} photos`,
      x.calendar ? "Calendar is PUBLIC" : x.calendar == null ? "Calendar: Google did not say" : "Calendar not public", x.games ? "Has a Play Games profile" : "",
      x.services?.length ? "Services: " + x.services.join(", ") : ""].filter(Boolean).join(" · ");
    p.append(dosRow(row(x.email + (x.id ? ` (Google ID ${x.id})` : ""), facts, dosButtons("google/" + x.email), ...(x.maps ? [incLink("Maps profile", x.maps)] : [])), "google/" + x.email));
  }
  if (k === "mentions") incPages(p, r, d);
}

// ---------- pages about you: each one once, with the passage that names you

const INC_WHERE = { title: "in the title", code: "in the hidden part of the page (it may be behind a paywall)", address: "in the page's address", podcast: "in the podcast directory", search: "in the search result; the site did not let this program open the page" };
const incDate = (t) => (/^\d{4}-\d\d-\d\d$/.test(t || "") ? t.split("-").reverse().join("/") : "");
function incPages(p, r, d) {
  const all = new Map();
  for (const x of r.items || []) for (const y of x.results) {
    const was = all.get(y.url);
    if (was) { was.by.push(x.query); if (was.on !== "yes" && y.on === "yes") Object.assign(was, y); } else all.set(y.url, { ...y, by: [x.query] });
  }
  const groups = { me: [], yes: [], unknown: [], no: [], not: [], gone: [] };
  for (const y of all.values()) groups[d.marks[y.url] || (y.gone ? "no" : y.on || "unknown")].push(y);
  // most likely you first: words that belong to you, then new ones
  for (const g of Object.values(groups)) g.sort((a, b) => (b.also?.length || 0) - (a.also?.length || 0) || !!b.new - !!a.new || (b.date || "").localeCompare(a.date || ""));
  const n = groups.me.length + groups.yes.length, fresh = [...groups.me, ...groups.yes].filter((y) => y.new).length;
  if (r.late) p.append(el("p", r.late, "error"));
  p.append(el("p", incYou(`${n} ${n === 1 ? "page names" : "pages name"} you${fresh ? `, ${fresh} new since the last check` : ""}. Each page was opened to see if your name is there. It can still be somebody with the same name: mark it False then.`), "hint inc-src"));
  p.append(cldBar("pages"), astBar([...groups.yes, ...groups.unknown]));
  const line = (y) => {
    const x = el("div", undefined, "item inc-row inc-page"), t = el("div", undefined, "inc-page-text"), host = (() => { try { return new URL(y.url).hostname.replace(/^www\./, ""); } catch { return ""; } })();
    const head = el("span"); head.append(...(y.new ? [incBadge("bad", "New"), " "] : []), y.page_title || y.title || y.url);
    t.append(head, el("small", [host, incDate(y.date), INC_WHERE[y.where] && incYou("Your name is ") + INC_WHERE[y.where]].filter(Boolean).join(" · ")));
    if (y.quote || y.text) t.append(el("small", y.quote || y.text, "inc-quote"));
    t.append(astNote(y));
    if (y.shows?.length) t.append(el("small", incYou("Shows your ") + y.shows.join(", "), "error"));
    if (y.also?.length) t.append(el("small", "Also on the page: " + y.also.join(", "), "inc-also"));
    if (d.marks[y.url] === "me" && y.on === "no") t.append(el("small", incYou("Your name was not found on this page.")));
    if (y.why && y.on === "unknown") t.append(el("small", y.why));
    t.append(el("small", /^(Added by you|Found earlier)$/.test(y.by[0]) ? y.by[0] : "Found with " + y.by.slice(0, 4).join(", "), "inc-by"));
    const acts = el("span", undefined, "inc-acts");
    acts.append(dosButtons("page/" + y.url, { life: true }));
    acts.append(dlsAsk(y.url, () => dos.d.marks[y.url] === "me"), incLink("Open", y.url));
    x.append(t, acts);
    return dosRow(x, "page/" + y.url);
  };
  const some = (box, rows, first) => {
    rows.slice(0, first).forEach((y) => box.append(line(y)));
    if (rows.length > first) box.append(incSmall(`Show all ${rows.length}`, (ev) => ev.currentTarget.replaceWith(...rows.slice(first).map(line))));
  };
  if (groups.me.length) { p.append(el("h3", "Marked correct")); some(p, groups.me, 10); }
  if (groups.yes.length) { p.append(el("h3", incYou(groups.me.length ? "Your name is on these too" : "Your name is on these"))); some(p, groups.yes, 10); }
  for (const [g, title] of [["unknown", "could not be checked, look yourself"], ["no", incYou("came up in the search, but do not name you or are gone")], ["not", "you marked false"], ["gone", "you marked removed"]]) {
    if (!groups[g].length) continue;
    const x = el("details"); x.append(el("summary", `${groups[g].length} ${groups[g].length === 1 ? "page" : "pages"} ${title}`)); some(x, groups[g], 20); p.append(x);
  }
  for (const x of r.moved || []) p.append(el("p", x, "hint inc-src"));
  const errors = new Map(); for (const x of r.items || []) if (x.error) errors.set(x.error, [...(errors.get(x.error) || []), x.query]);
  for (const [e, q] of errors) p.append(el("p", `${e} (${q.slice(0, 3).join(", ")}${q.length > 3 ? ` and ${q.length - 3} more` : ""})`, "hint inc-src"));
  if (d.targets.phones.length) p.append(el("p", "No free service tells which sites have a phone number, so it is searched on public pages here.", "hint inc-src"));
}
// ---------- searching in your own browser: you do the search, Incognito takes the results from the page

const INC_ENGINES = { Google: "https://www.google.com/search?q=", Bing: "https://www.bing.com/search?q=", DuckDuckGo: "https://duckduckgo.com/?q=" };
const incOpened = new Set();  // searches opened since this page was loaded
let incAskedAt = 0, incAskedFor = "", incWaiting = null;

// Reads the links of a results page. It also runs inside the bookmark, on the search engine's page, so it uses nothing from outside.
function incReadLinks(doc) {
  const own = /(^|\.)(google\.[a-z.]{2,6}|gstatic\.com|googleusercontent\.com|bing\.com|duckduckgo\.com|duck\.com|microsofttranslator\.com)$/, out = [], seen = {};
  const real = (href) => {
    let u;
    try { u = new URL(href, "https://www.google.com"); } catch (e) { return ""; }
    const q = u.searchParams;
    if (own.test(u.hostname)) {  // the engine's own link with the page's address inside
      let to = u.pathname === "/url" ? q.get("q") || q.get("url") : q.get("uddg");
      const b = /^a1(.+)/.exec(q.get("u") || "");
      if (!to && b) { try { to = atob(b[1].replace(/-/g, "+").replace(/_/g, "/")); } catch (e) { to = ""; } }
      try { u = new URL(to); } catch (e) { return ""; }
    }
    if (!/^https?:$/.test(u.protocol) || own.test(u.hostname) || u.href.length > 500) return "";
    u.hash = "";
    return u.href;
  };
  for (const a of doc.querySelectorAll("a[href]")) {
    const url = real(a.getAttribute("href")), h = a.querySelector("h2,h3") || a, title = h.textContent.replace(/\s+/g, " ").trim();
    if (!url || title.length < 3) continue;
    if (seen[url]) { if (a.querySelector("h2,h3")) seen[url].title = title.slice(0, 200); continue; }
    let box = a;  // the words around the link, as long as they belong to this result only
    while (box.parentElement && box.parentElement.textContent.length < 700 && ![...box.parentElement.querySelectorAll("a[href]")].some((x) => { const r = real(x.getAttribute("href")); return r && r !== url; })) box = box.parentElement;
    out.push(seen[url] = { url, title: title.slice(0, 200), text: box.textContent.replace(/\s+/g, " ").trim().slice(0, 300) });
    if (out.length === 60) break;
  }
  return out;
}

const incMark = () => "javascript:" + encodeURIComponent(`(()=>{const r=(${incReadLinks})(document).slice(0,40);if(!r.length)return alert("No results on this page.");open(${JSON.stringify(location.origin)}+"/#found="+encodeURIComponent(JSON.stringify({label:location.hostname.replace(/^www\\./,""),rows:r})))})()`);

async function incBring(label, rows, msg, who = incPerson) {
  if (!rows.length) { msg.className = "error"; msg.textContent = "There are no search results in that. On the results page press Ctrl+A, then Ctrl+C, and paste here."; return; }
  try {
    const r = await post(incUrl("/pages", who), { label, rows });
    msg.className = "hint"; msg.textContent = `${r.count} results taken. Each page is opened now to look for ${who ? incFirst(who) + "'s" : "your"} name.`;
    incStarted(r.progress);
  } catch (e) { msg.className = "error"; msg.textContent = e.message; }
}

function incOwnBrowser(d) {
  const x = el("details", undefined, "inc-own"), msg = el("p", undefined, "hint"), list = el("div");
  x.open = !!d.results.mentions?.late || incOpened.size > 0 || !!incWaiting;
  msg.setAttribute("role", "status");
  x.append(el("summary", "Search in your own browser"), el("p", "You search, as anyone does, so no key is needed and you can answer a human check yourself. Incognito then takes the results from the page and opens each one to look for the name. The first few searches find the most.", "hint"));
  const line = (q) => {
    const row = el("div", undefined, "item inc-row"), name = el("span", q), acts = el("span", undefined, "inc-acts");
    for (const [n, url] of Object.entries(INC_ENGINES)) {
      const key = n + q, a = incLink((incOpened.has(key) ? "✓ " : "") + n, url + encodeURIComponent(q));
      a.addEventListener("click", () => { incOpened.add(key); incAskedAt = Date.now(); incAskedFor = incPerson; a.textContent = "✓ " + n; });
      acts.append(a);
    }
    row.append(name, acts);
    return row;
  };
  d.browser.slice(0, 6).forEach((q) => list.append(line(q)));
  if (d.browser.length > 6) list.append(incSmall(`Show all ${d.browser.length} searches`, (ev) => ev.currentTarget.replaceWith(...d.browser.slice(6).map(line))));
  const t = el("textarea");
  t.rows = 2; t.placeholder = "Paste a results page here: Ctrl+A and Ctrl+C on that page, then Ctrl+V here"; t.setAttribute("aria-label", "Paste a page of search results");
  t.onpaste = (ev) => {
    ev.preventDefault();
    const html = ev.clipboardData.getData("text/html"), text = ev.clipboardData.getData("text/plain");
    let rows = html ? incReadLinks(mbxDoc(html)) : [];  // a page read this way runs nothing and loads nothing
    if (!rows.length) rows = [...new Set(text.match(/https?:\/\/[^\s<>"›]+/g) || [])].slice(0, 60).map((url) => ({ url, title: "", text: "" }));
    incBring("Your browser", rows, msg);
  };
  const mark = el("a", "Send to Incognito", "inc-pill");
  mark.href = incMark(); mark.onclick = (ev) => { ev.preventDefault(); msg.className = "hint"; msg.textContent = "Drag it to the bookmarks bar, then click it there while you look at search results."; };
  const tip = el("p", undefined, "hint");
  tip.append("Quicker: drag ", mark, " to your browser's bookmarks bar once. On a results page, click it and the results come here by themselves.");
  x.append(list, t, tip, msg);
  if (incWaiting) {  // results came without a search being opened here: ask first
    const w = incWaiting, ask = el("p");
    ask.append(`${w.rows.length} results came from ${w.label}${incPerson ? " for " + incFirst() : ""}. `, incSmall("Check them", () => { incWaiting = null; ask.remove(); incBring(w.label, w.rows, msg); }, "main"), " ", incSmall("Ignore", () => { incWaiting = null; ask.remove(); }));
    x.append(ask);
  }
  return x;
}

// The bookmark opens Incognito with the results behind the #. That tab hands them to the one where Incognito is open.
const incChannel = "BroadcastChannel" in window ? new BroadcastChannel("incognito") : null;
function incArrived() {  // called when Incognito opens; true if results are waiting
  if (!incWaiting) return false;
  go("scan");
  return true;
}
function incTake(w) {
  const rows = (Array.isArray(w?.rows) ? w.rows : []).slice(0, 60).map((r) => ({ url: String(r?.url || "").slice(0, 500), title: String(r?.title || "").slice(0, 200), text: String(r?.text || "").slice(0, 300) }));
  return rows.length ? { label: String(w.label || "your browser").slice(0, 60), rows } : null;
}
if (incChannel) incChannel.onmessage = (ev) => {
  if (ev.data?.kind !== "found" || $("space").hidden) return;
  const w = incTake(ev.data);
  if (!w) return;
  incChannel.postMessage({ kind: "taken", id: ev.data.id });
  const asked = Date.now() - incAskedAt < 3600000;
  if (asked && tab !== "settings" && document.querySelector(".inc-own")) incBring(w.label, w.rows, document.querySelector(".inc-own > [role=status]"), incFamily.some((m) => m.id === incAskedFor) ? incAskedFor : "");
  else { incWaiting = w; go("scan"); }
};
if (location.hash.startsWith("#found=")) {
  let w = null;
  try { w = incTake(JSON.parse(decodeURIComponent(location.hash.slice(7)))); } catch { /* not ours */ }
  window.history.replaceState(null, "", "/");
  incWaiting = w;
  if (w && incChannel) {
    const id = String(Math.random()), here = new BroadcastChannel("incognito");
    here.onmessage = (ev) => { if (ev.data?.kind === "taken" && ev.data.id === id) { incWaiting = null; here.close(); window.close(); document.querySelector("#login h2, #login h1")?.after(el("p", "The results went to the tab where Incognito is open. You can close this one.")); } };
    here.postMessage({ kind: "found", id, ...w });
  }
}

function incAddPage() {  // a page you know of
  const f = el("form", undefined, "inc-bar inc-add"), i = el("input"), b = el("button", "Add a page", "small"), msg = el("span", undefined, "hint");
  i.type = "url"; i.required = true; i.maxLength = 500; i.placeholder = incYou("https://… a page about you that is missing"); i.setAttribute("aria-label", incYou("Address of a page about you")); msg.setAttribute("role", "status");
  f.onsubmit = async (ev) => {
    ev.preventDefault(); b.disabled = true; msg.className = "hint"; msg.textContent = "Opening it…";
    try { await post(incUrl("/page/add"), { url: i.value }); await showIncognito(); await incOpen("mentions"); }
    catch (e) { msg.textContent = e.message; msg.className = "error"; b.disabled = false; }
  };
  f.append(i, b, msg);
  return f;
}

// ---------- data brokers, tracked by hand

function incBrokers(d) {
  const p = el("section", undefined, "panel inc-part");
  p.id = "inc-brokers";
  const about = el("p", incPerson ? `Companies that collect and sell details. The letters are written in ${incFirst()}'s name, and the time they have to answer is counted here.` : "Companies that collect and sell details about people. The time they have to answer your letter is counted here.", "hint");
  const acts = el("div", undefined, "inc-bar"), mine = d.brokers.filter((b) => b.status === "found"), late = d.brokers.filter((b) => b.late);
  const drafts = d.brokers.filter((b) => b.draft), gone = d.brokers.filter((b) => b.advice?.value === "absent"), blind = d.brokers.filter((b) => b.way === "write" && !b.status && !b.draft).sort((a, c) => !!c.to - !!a.to);  // those with an address first
  if (drafts.length > 1) acts.append(incSmall(`I sent all ${drafts.length} drafts`, () => ltrSentDrafts(drafts), "main"));
  if (mine.length > 1) acts.append(incSmall(`Write to all ${mine.length} that have your data`, () => ltrAll(mine), "main"));
  if (gone.length > 1) acts.append(incSmall(`Mark ${gone.length} as nothing found`, async () => { try { for (const b of gone) await post(incUrl("/broker"), { id: b.id, status: "none", note: b.note }); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } await ltrFresh(); }));
  if (blind.length) acts.append(incSmall(`Write to ${blind.length} without looking`, async () => {
    if (await question({ title: `Write to ${blind.length} companies?`, ok: "Start", text: `Nobody outside can see whether these have ${incPerson ? `details of ${incFirst()}` : "your details"}. One letter asks what they have and tells them to delete it. A company that has nothing learns the name and emails in the letter, so untick what it need not know. You read and send each letter yourself. Closing a letter stops, and you can go on later.` })) await ltrAll(blind);
  }));
  p.append(vwHead("Data brokers", about, acts));
  if (!incPerson) p.append(ltrHelp());
  if (late.length) p.append(el("p", `${late.length === 1 ? "1 company has" : late.length + " companies have"} not answered in time.`, "error"));
  const order = { found: 0, asked: 1, "": 2, public: 3, none: 4, removed: 5 };  // what needs you first
  const rows = [], sorted = [...d.brokers].sort((a, c) => c.late - a.late || ltrNeeds(c) - ltrNeeds(a) || order[a.status] - order[c.status] || a.name.localeCompare(c.name));
  for (const b of sorted) {
    const x = el("div", undefined, "item inc-row inc-broker"), t = el("span"), acts = el("div", undefined, "acts");
    t.append(b.name, el("small", ltrWhen(b) || `${b.kind}, ${b.where}${b.time && b.status ? " · " + ltrDay(b.time) : b.status ? "" : " · " + (b.register ? "your role in a company may stay, the rest need not" : { write: "write without looking", look: "look first", photo: "look first: leaving needs a photo of you", ask: "ask first: some of it may stay by law" }[b.way])}`, b.late ? "hh-bad" : ""));
    const s = el("select"), note = el("input");
    s.setAttribute("aria-label", "Status at " + b.name);
    for (const [v, n] of Object.entries(d.statuses)) if (v !== "public" || b.register) s.append(Object.assign(el("option", n), { value: v }));
    s.value = b.status;
    note.maxLength = 300; note.placeholder = "Note"; note.value = b.note; note.autocomplete = "off"; note.setAttribute("aria-label", "Note about " + b.name);
    const keep = async () => {
      try { await post(incUrl("/broker"), { id: b.id, status: s.value, note: note.value }); const moved = b.status !== s.value; b.status = s.value; b.note = note.value; x.dataset.st = s.value; if (moved) await ltrFresh(); }
      catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
    };
    s.onchange = keep; note.onchange = keep;
    x.dataset.st = b.status;
    acts.append(incLink(b.search ? "Search" : "Website", b.search || b.site));
    if (b.removal) acts.append(incLink("Removal", b.removal));
    const step = ltrNext(b);
    if (!["removed", "none", "public"].includes(b.status)) acts.append(incSmall(step === "remind" ? "Send a reminder" : step === "complain" ? "Complain" : "Letter", () => ltrWrite(b.status === "asked" && step === b.first ? "remind" : step, b), b.status === "found" || b.late || b.refused ? "main" : ""));
    acts.append(s, note);
    x.append(t, acts, ...ltrSaid(b)); rows.push(x);
  }
  // the ones that need you, then a few more; the rest behind a button
  const first = incShown.has("brokers") ? rows.length : Math.max(6, sorted.filter((b) => b.status === "found" || b.status === "asked" || ltrNeeds(b)).length + 4);
  rows.slice(0, first).forEach((x) => p.append(x));
  if (rows.length > first) p.append(incSmall(`Show all ${rows.length} companies`, (ev) => { incShown.add("brokers"); ev.currentTarget.replaceWith(...rows.slice(first)); }));
  return vwFold(p, !!(mine.length || late.length || d.brokers.some(ltrNeeds)));
}

// ---------- how scans are done, a part of Settings

async function incRestore() {
  const done = await openForm("Restore the default settings?", "Restore", (box) => {
    box.append(el("p", "How scans are done becomes as it was after the installation: the tools, the search engines, the country and the sites to look in. The weekly check is switched off."),
      ...(incPerson ? [el("p", `The page search is changed only for ${incFirst()}, the rest for everyone.`, "hint")] : []), el("p", "Your details, your results and the choices in New Scan stay.", "hint"));
    return fields(box, [["everything", "Also delete the keys I saved, and the other names and words I wrote here", { type: "checkbox" }]]);
  }, async (read) => { await post(incUrl("/settings/default"), read()); return true; }, true);
  if (!done) return;
  await showScanSets();
  const say = $("settings").querySelector('[data-part="checks"] .inc-said'); if (say) say.textContent = "The default settings are back.";
}
function incGoogle(p, has, inForm) {  // GHunt needs a Google account of its own. inForm: in a window already, where no second one can open
  const head = el("h3", "Google accounts (GHunt)"); head.dataset.section = "google"; p.append(head);
  if (!has?.ghunt) { p.append(el("p", has ? "GHunt is not installed. Run the installer again to get it." : "The online check helper is not running.", "hint")); return; }
  const on = has.ghunt_signed_in, out = on && has.ghunt_out, bar = el("div", undefined, "inc-bar");
  p.append(el("p", "GHunt shows what the Google account behind an email makes public: its name, photo and Maps reviews. Google shows this only to somebody who is signed in.", "hint"),
    el("p", !on ? "Not signed in yet, so this check is left out." : out ? "The sign-in has run out. Sign in again." : "Signed in" + (has.ghunt_who ? " as " + has.ghunt_who : "") + ".", out ? "error" : "inc-google"));
  if (inForm) { if (!on || out) p.append(el("p", "Sign in under Settings, Scans.", "hint")); return; }
  bar.append(incSmall(on ? "Sign in again" : "Sign in to Google", incGoogleIn, !on || out ? "main" : ""));
  if (on) bar.append(incSmall("Sign out", async () => {
    if (!await question({ title: "Sign GHunt out of Google?", text: "Its key is deleted from this computer. To end it at Google too, remove the device in that account under Security, Your devices.", ok: "Sign out" })) return;
    try { await post("/api/incognito/google/out", {}); await showScanSets(); } catch (e) { await question({ title: "Not signed out", text: e.message, ok: "OK" }); }
  }));
  p.append(bar);
}
async function incGoogleIn() {
  let who;
  const done = await openForm("Sign GHunt in to Google", "Connect", (box) => {
    const ol = el("ol", undefined, "steps"), step = (...x) => { const li = el("li"); li.append(...x); ol.append(li); }, b = (t) => el("b", t), more = el("details"), ul = el("ol", undefined, "steps");
    step("Open ", incLink("Google's sign-in page", "https://accounts.google.com/EmbeddedSetup"), " and sign in with a spare account, not your main one. Press ", b("I agree"), ". The page then keeps loading: that is right.");
    step("On that page press ", b("F12"), ". Chrome, Edge and Opera: open ", b("Application"), ", then ", b("Cookies"), " on the left. Firefox: open ", b("Storage"), ", then ", b("Cookies"), ". Click ", b("https://accounts.google.com"), ".");
    step("Find the line ", b("oauth_token"), " and copy its value. It starts with ", b("oauth2_4/"), ".");
    step("Paste it here within a few minutes. It works only once.");
    box.append(ol);
    const read = fields(box, [["code", "The code", { type: "password", max: 20000, required: true, hint: "oauth2_4/…" }]]);
    more.append(el("summary", "With Firefox it also works without F12"), ul);
    const s2 = (...x) => { const li = el("li"); li.append(...x); ul.append(li); };
    s2("Add ", incLink("GHunt Companion", "https://addons.mozilla.org/firefox/addon/ghunt-companion/"), " to Firefox. It is made by the makers of GHunt, and can read Google's cookies in that browser: remove it afterwards.");
    s2("Click its button, then ", b("Synchronize to GHunt"), ", and sign in with the spare account.");
    s2("Press ", b("Launch"), " next to ", b("Method 2"), ". Paste what it copied into the field above.");
    box.append(more, el("p", "GHunt then keeps a key to that Google account on this computer. It opens as much as a password does, so use an account with nothing important in it.", "hint"));
    return read;
  }, async (read) => {
    $("form-msg").className = ""; $("form-msg").textContent = "Signing in…";
    try { who = await post("/api/incognito/google/in", read()); } catch (e) { $("form-msg").className = "error"; throw e; }
    return true;
  });
  if (!done) return;
  await showScanSets();
  await question({ title: "GHunt is signed in", text: `It uses the Google account ${who.email || who.name || "you chose"}. The next Deep Scan checks your emails with it.`, ok: "OK" });
}

function incSettingsTab(d, changed) {  // changed: called when something was typed or chosen; then it has no Save button, and .save() of the answer saves it
  const p = el("div"), msg = el("p", undefined, "inc-said");
  msg.setAttribute("role", "status");
  const has = d.installed, tl = d.settings.tools;
  const maigretDepth = tl.maigret ? (tl.maigret_all ? "all" : "top") : "off";  // the two stored flags shown as one choice
  p.append(el("p", "Quick Scan only runs the fast built-in checks (up to two minutes). Deep Scan adds every tool below, at the depths you choose here, and can take hours. These settings are also used for the weekly check and for “Check again” on one card.", "hint"));
  const fGen = fields(p, [["auto", "Check again every week", { type: "checkbox", note: "Passwords only while the vault is open." }]], { auto: d.settings.auto }, changed);
  p.append(el("h3", "Username tools"), el("p", "A built-in check (about 30 sites) always runs. These add more.", "hint"));
  const fUser = fields(p, [
    ["sherlock", "Sherlock (about 400 sites)", { type: "checkbox" }],
    ["maigret_depth", "Maigret", { options: [["off", "Don’t use Maigret"], ["top", "Top 500 sites"], ["all", "All 10,000+ sites — much slower, more false hits"]], note: "The full list is best left to an overnight Deep Scan. The 500 most popular sites are then searched first, for all your usernames, so you have results early." }]],
  { sherlock: tl.sherlock, maigret_depth: maigretDepth }, changed);
  p.append(el("h3", "Email tools"), el("p", "These send your email address to the sites or service they check. Switched off here, no scan uses them.", "hint"));
  const fEmail = fields(p, [
    ["userscanner", "user-scanner (about 150 sites)", { type: "checkbox", note: "Asks each site whether the email has an account there." }],
    ["holehe", "Holehe (about 120 sites)", { type: "checkbox", note: "Checks sign-up and password-reset forms to see where the email is registered." }],
    ["hudson", "Hudson Rock: did a virus copy my passwords?", { type: "checkbox", note: "Your emails are sent to this security company, which may keep them." }],
    ["hibp_key", "Have I Been Pwned key (optional)", { type: "password", max: 100, note: d.settings.hibp ? "A key is saved. Leave empty to keep it." : "Without a key, the free XposedOrNot checks your emails." }]],
  { userscanner: tl.userscanner, holehe: tl.holehe, hudson: tl.hudson }, changed);
  fEmail.inputs.hibp_key.autocomplete = "off";
  incGoogle(p, has, !!changed);
  const pg = d.settings.pages, rows = (v) => v.split(/[\n,;]/).map((x) => x.trim()).filter(Boolean);
  p.append(el("h3", incYou("Finding pages about you")));
  if (incPerson) p.append(el("p", `Only for ${d.targets.name}, except the search-engine keys. What is above this is the same for everyone. Words about them are in the Family tab.`, "hint"));
  const g = fields(p, [["names", "Other names", { rows: 3, max: 400, note: "First and last name together: another spelling, a former name, or the name in Cyrillic. One per line. Nicknames of one word go under Usernames" + (incPerson ? " in the Family tab." : " under About me.") }],
    ["words", "Words about you", { rows: 3, max: 1500, note: "Employer, school, town, hobby, a show or project you were in. They find more pages, and tell you from others with your name. The first 6 are searched for." }],
    ["sites", "Sites to look in", { rows: 3, max: 1000, note: "News sites often name people only in the text, so each is searched on its own. Up to 12." }],
    ["region", "Country for the search", { options: [["ee-et", "Estonia"], ["lv-lv", "Latvia"], ["lt-lt", "Lithuania"], ["fi-fi", "Finland"], ["se-sv", "Sweden"], ["ru-ru", "Russia"], ["de-de", "Germany"], ["uk-en", "United Kingdom"], ["us-en", "United States"], ["wt-wt", "No country"]] }],
    ["podcasts", "Look in podcasts (Apple's free directory)", { type: "checkbox" }],
    ["profile", "Use my work, projects and schools from About me as words about me", { type: "checkbox", note: d.targets.about?.length ? "Now: " + d.targets.about.join(", ") + ". They are sent to the search engines together with your name." : "Settings has none yet." }]].filter(([k]) => !incPerson || (k !== "words" && k !== "profile")),
  { ...pg, names: pg.names.join("\n"), words: pg.words.join("\n"), sites: pg.sites.join("\n") }, changed);
  const sk = d.settings.search_keys || {}, keyNote = (e, hint) => (sk[e] ? "A key is saved. Leave empty to keep it." : hint);
  p.append(el("h3", "Search engines"),
    el("p", "DuckDuckGo is free and always used. Add a key for any engine below to search more and to keep going when DuckDuckGo asks for a human check. When one engine hits its limit, the next one takes over the rest of the searches.", "hint"));
  const eng = fields(p, [
    ["paid_first", "Use my paid engines first, before DuckDuckGo", { type: "checkbox", note: "On: a paid engine does the searching and DuckDuckGo is the backup. Off: DuckDuckGo searches first, and a paid engine takes over only when it hits a limit." }],
    ["serper", "Serper key — Google's results", { type: "password", max: 200, note: keyNote("serper", "From serper.dev. Google's results usually find the most. Free tier about 2,500 searches, but it may refuse the exact searches used here. The next engine then does them.") }],
    ["brave", "Brave Search key", { type: "password", max: 200, note: keyNote("brave", "From api.search.brave.com. Free tier about 2,000 searches a month.") }],
    ["tavily", "Tavily key", { type: "password", max: 200, note: keyNote("tavily", "From tavily.com. Free tier about 1,000 searches a month.") }]],
  { paid_first: pg.paid_first }, changed);
  for (const e of ["serper", "brave", "tavily"]) eng.inputs[e].autocomplete = "off";
  p.append(el("p", has === null ? "The online check helper is not running." :
    ["Sherlock", "Maigret", "GHunt", "user-scanner", "Holehe"].map((n) => `${n} ${has[n.toLowerCase().replace("-", "")] ? "✓" : "not installed"}`).join(" · "), "hint"));
  const tools = el("div", undefined, "inc-bar");
  p.save = async () => {
    const v = { ...fGen(), ...fUser(), ...fEmail() }, w = g(), e = eng(), search_keys = {};
    for (const name of ["serper", "brave", "tavily"]) if (e[name]) search_keys[name] = e[name];  // only what you typed; empty leaves a saved key as it is
    await post(incUrl("/settings"), { ...(Object.keys(search_keys).length ? { search_keys } : {}),
      pages: { region: w.region, paid_first: e.paid_first, podcasts: w.podcasts, profile: w.profile ?? true, names: rows(w.names), words: rows(w.words || ""), sites: rows(w.sites) }, auto: v.auto, hibp_key: v.hibp_key || null, tools: { sherlock: v.sherlock, maigret: v.maigret_depth !== "off", maigret_all: v.maigret_depth === "all", userscanner: v.userscanner, holehe: v.holehe, hudson: v.hudson } });
    fEmail.inputs.hibp_key.value = eng.inputs.serper.value = eng.inputs.brave.value = eng.inputs.tavily.value = "";
  };
  const doing = (fn, said) => async (ev) => { const b = ev.currentTarget; b.disabled = true; try { await fn(b); msg.textContent = said; msg.className = "inc-said"; } catch (err) { msg.textContent = err.message; msg.className = "error"; } b.disabled = false; };
  if (!changed) tools.append(incSmall("Save settings", doing(p.save, "Saved."), "main"));
  const drop = (label, body, field, gone) => tools.append(incSmall(label, doing(async (b) => { await post(incUrl("/settings"), body); gone(); b.remove(); field.parentNode.querySelector(".hint").textContent = "The key is removed."; }, "Removed.")));  // what you typed in the other fields stays
  for (const [name, label] of [["serper", "Serper"], ["brave", "Brave"], ["tavily", "Tavily"]]) if (sk[name]) {
    drop(`Remove ${label} key`, { search_keys: { [name]: "" } }, eng.inputs[name], () => { sk[name] = false; });
  }
  if (!changed) tools.append(incSmall("Restore default", incRestore));
  if (d.settings.hibp) drop("Remove the leak-check key", { hibp_key: "" }, fEmail.inputs.hibp_key, () => { d.settings.hibp = false; });
  p.append(tools, msg);
  return p;
}
