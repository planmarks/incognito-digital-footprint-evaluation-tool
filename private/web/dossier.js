"use strict";
// Incognito's dossier: a map of how a person's details, accounts, leaks and pages hang together, the report of what to do,
// and the buttons that say if a finding is correct. Loaded after incognito.js and uses its helpers. Names start with dos.
const dos = { view: "map", sure: false, off: new Set(), pick: "", at: new Map(), who: null, d: null, box: null, types: new Set(), sites: new Set(), only: new Set(), by: { users: "", emails: "" }, find: "", pages: null, map: null, list: null, saved: 0, n: 0, turn: 0, shown: 0, held: false };
const dosClean = () => ({ sure: false, only: new Set(), by: { kind: "", piece: "" }, find: "", types: new Set(), sites: new Set() });  // what is chosen in Pages. For Platforms it is in dos itself
dos.pages = dosClean();
const dosNow = () => (dos.view === "pages" ? dos.pages : dos);
addEventListener("pointerdown", () => { dos.held = true; }, true);  // nothing is drawn anew under a click that is on its way
for (const k of ["pointerup", "pointercancel", "blur"]) addEventListener(k, (ev) => { if (k !== "blur" || ev.target === window) setTimeout(() => { dos.held = false; }, 0); }, true);
const DOS_KINDS = { name: "Names", email: "Emails", user: "Usernames", phone: "Phones", domain: "Domains", plate: "Number plates", stealer: "Infected computers", password: "Leaked passwords", google: "Google", leak: "Leaks", username: "Usernames found", address: "Emails found", account: "Accounts", sender: "Mail senders", page: "Pages", home: "Home network", device: "Device", broker: "Data broker" };
const DOS_ICON = { me: "M12 8m-4 0a4 4 0 1 0 8 0a4 4 0 1 0-8 0M4 21c0-4 4-6.500 8-6.500s8 2.500 8 6.500", name: "M4 5h16v14H4zM8 10h8M8 14h5", email: "M3 6h18v12H3zM3 7l9 6 9-6", phone: "M7 3h10v18H7zM11 18h2",
  domain: "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0-18 0M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18", plate: "M2 7h20v10H2zM6 10v4M10 10v4M14 10v4M18 10v4", leak: "M12 4 21 20H3zM12 10v4M12 17v.1", google: "M19 8a8 8 0 1 0 1 4h-7", page: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  account: "M4 4h16v16H4zM12 10m-2.500 0a2.500 2.500 0 1 0 5 0a2.500 2.500 0 1 0-5 0M7.500 17c.5-2.500 2.500-3.500 4.500-3.500s4 1 4.500 3.500",
  sender: "M4 20V5l8-3v18M12 20V9l8 3v8M3 20h18M7 8v2M7 13v2M15 13v2" };
DOS_ICON.user = DOS_ICON.username = INC_LIVE.usernames[1]; DOS_ICON.address = DOS_ICON.email; DOS_ICON.stealer = INC_LIVE.stealers[1]; DOS_ICON.password = INC_LIVE.passwords[1];
DOS_ICON.home = "M4 11l8-7 8 7M6 10v9h12v-9"; DOS_ICON.device = "M4 5h16v10H4zM3 19h18M10 15v4M14 15v4";
DOS_ICON.broker = "M5 21V4h9v17M14 21V9h5v12M3 21h18M8 7h2M8 11h2M8 15h2M17 13h0.1M17 16h0.1";

// ---------- correct, false or removed, next to each finding
const dosWord = (v) => (v === "me" ? "Correct" : v === "not" ? "False" : v === "gone" ? "Removed" : "");
async function dosSay(keys, value) {
  await post(incUrl("/mark"), { keys, value });
  for (const k of keys) { const at = k.replace(/^page\//, ""); if (value) dos.d.marks[at] = value; else delete dos.d.marks[at]; if (value !== "me") { delete dos.d.state[k]; delete dos.d.wish[k]; } }
  document.querySelectorAll("#incognito [data-key]").forEach((x) => { if (keys.includes(x.dataset.key)) x.dataset.mark = value; });
  document.querySelectorAll("#incognito .dos-say").forEach((x) => { if (keys.includes(x.dataset.for)) x.show(value); });
  dosSoon();
}
async function dosMore(what, key, value) {  // more about what is marked correct. state: active (still reachable) or old (gone, locked or out of date). wish, for a page: ok (it may stay) or unwanted
  await post(incUrl("/" + what), { keys: [key], value });
  if (value) dos.d[what][key] = value; else delete dos.d[what][key];
  document.querySelectorAll("#incognito .dos-life." + what).forEach((x) => { if (x.dataset.for === key && x.show) x.show(value); });
  dosSoon();
}
const dosWait = (ms) => new Promise((r) => { setTimeout(r, ms); });
let dosBusy = false;
async function dosSoon() {  // after a click was saved: the numbers follow by themselves, once for several quick clicks, and nobody waits for them
  dos.saved = Date.now(); dos.n++;
  if (dosBusy) return;
  dosBusy = true;
  try {
    for (let bad = 0, n = -1; n !== dos.n && bad < 3;) {
      while (Date.now() - dos.saved < 400) await dosWait(100);
      n = dos.n;
      try { await dosFresh(() => n !== dos.n); } catch { bad++; n = -1; await dosWait(2000); }  // it is saved; only the numbers are late
    }
  } finally { dosBusy = false; }
}
async function dosFresh(late) {  // the numbers, charts and the dossier follow; the lists stay where they are. late: says if a newer click was saved meanwhile
  const who = incPerson, turn = ++dos.turn, d = await vwFresh();
  while (late && dos.held && !late()) await dosWait(30);
  if (who !== incPerson || tab === "settings" || turn < dos.shown || late?.()) return;  // an answer that is older than what is shown is not used
  dos.shown = turn;
  dos.d = d;
  document.querySelectorAll("#incognito .inc-tiles").forEach((x) => x.replaceWith(incTiles(d, x.dataset.page)));
  const old = $("inc-charts"), charts = incCharts(d);
  if (old && charts) old.replaceWith(charts); else if (old) old.remove(); else if (charts) $("inc-stats")?.after(charts);
  if ($("inc-stats")) $("inc-stats").hidden = !charts;
  dosDraw(true);
  document.querySelectorAll("#incognito .ltr-ask").forEach((x) => x.show());
  astShow();
  document.querySelectorAll("#incognito .fix-tip.head").forEach((x) => { x.hidden = !d.summary.passwords; });
  $("inc-letters")?.replaceWith(ltrPanel(d)); $("inc-delist")?.replaceWith(dlsPanel(d));  // a removed page closes its letter
  const at = document.activeElement?.id === "inc-req-find" && [document.activeElement.selectionStart, document.activeElement.selectionEnd];
  $("inc-removals")?.replaceWith(incRemovals(d));  // a sent request, or one marked removed, changes the tiles
  if (at) { $("inc-req-find").focus({ preventScroll: true }); $("inc-req-find").setSelectionRange(...at); }  // you were typing in its search
  if (hh.d && hh.box?.isConnected) hhDraw();
  for (const k of INC_ORDER) { const s = document.querySelector(`#inc-${k} .when`); if (s) s.textContent = incPartNote(k, d); }
}
function dosButtons(key, opts = {}) {
  const box = el("span", undefined, "dos-say");
  box.dataset.for = key;
  const make = (value, sign, title) => {
    const b = btn(sign, async () => {
      const next = b.getAttribute("aria-pressed") === "true" ? "" : value;
      box.querySelectorAll("button").forEach((x) => { x.disabled = true; });
      try { await dosSay([key], next); }
      catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
      box.querySelectorAll("button").forEach((x) => { x.disabled = false; });
    }, "small " + { me: "yes", not: "no", gone: "gone" }[value]);
    b.title = title; b.setAttribute("aria-label", title);
    return b;
  };
  const yes = make("me", "Correct", "Correct: it is yours. Keep it in the dossier and on the map"), no = make("not", "False", "False: it is not yours. Hide it and leave it out");
  const at = key.replace(/^page\//, ""), back = dos.d.back[at] && incBadge("note", (key.startsWith("password/") ? "Confirmed in a leak " : "Found again ") + dosDay(dos.d.back[at]));
  const gone = /^(account|google|page)\//.test(key) && make("gone", "Removed", "Removed: it was yours and has been taken down. Keep it on record, off the active list");  // what leaked cannot be taken back
  // two more that belong together, once it is marked correct. The first is green on the map, the second orange
  const isPage = /^page\//.test(key), extra = [];
  const pair = (what, ...both) => {
    const x = el("span", undefined, "dos-life " + what); x.dataset.for = key;
    const buttons = both.map(([value, sign, title], i) => {
      const b = btn(sign, async () => {
        const next = b.getAttribute("aria-pressed") === "true" ? "" : value;
        buttons.forEach((y) => { y.disabled = true; });
        try { await dosMore(what, key, next); }
        catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); }
        buttons.forEach((y) => { y.disabled = false; });
      }, "small " + ["live", "old"][i]);
      b.title = title; b.setAttribute("aria-label", title);
      return b;
    });
    x.show = (v) => { buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(v === both[i][0]))); okRemoval(); };
    x.append(...buttons); extra.push(x);
  };
  if (opts.life && isPage) {
    pair("wish", ["ok", "Acceptable", "Acceptable: this page may stay. Green on the map"], ["unwanted", "Unwanted", "Unwanted: this page has to go. Your assistant can ask the website to remove it. Orange on the map"]);
    pair("state", ["active", "Active", "Active: this page is still there and up to date. Green on the map"], ["old", "Old", "Old: this page is out of date or gone. Orange on the map"]);
  } else if (opts.life && /^account\//.test(key)) pair("state", ["active", "Active", "Active: you can still reach this profile. Green on the map"], ["old", "Old", "Old: this profile is gone or locked. Orange on the map"]);
  // request removal: a GDPR letter to the site. For a correct page unless it is acceptable, or a correct account that you marked Old (gone or locked)
  const url = isPage ? at : (/^account\//.test(key) ? key.slice("account/".length) : "");
  const removal = (isPage || (opts.life && /^account\//.test(key))) && url ? dosRemovalBtn(url, key, () => (dos.d.marks[at] || "") === "me" && (isPage ? dos.d.wish[key] !== "ok" : dos.d.state[key] === "old")) : null;
  function okRemoval() { removal?.show(); }
  for (const x of extra) x.show(dos.d[x.classList[1]][key] || "");
  box.show = (v) => { for (const [b, w] of [[yes, "me"], [no, "not"], [gone, "gone"]]) if (b) b.setAttribute("aria-pressed", String(v === w)); for (const x of extra) { x.hidden = v !== "me"; if (v !== "me") x.show(""); } okRemoval(); };
  if (back) box.append(back);
  box.append(yes, no, ...(gone ? [gone] : []), ...extra, ...(removal ? [removal] : []));
  box.show(dos.d.marks[at] || "");
  return box;
}
function dosRemovalBtn(url, key, when) {  // opens the removal-letter dialog (copy the text, open the site, "I sent it") and tracks the deadline
  let host = ""; try { host = new URL(url).hostname.replace(/^www\./, ""); } catch { host = url.replace(/^https?:\/\/(www\.)?/, "").split("/")[0]; }
  return ltrAsk("Request removal", () => ltrWrite("erase", null, { found: url, name: host, about: key }), (d) => ltrAsked(d, url),
    { cls: "main", when, title: "Open a GDPR removal request for this. The month the site has to answer starts when you send it." });
}
const dosDay = (t) => new Date(t * 1000).toLocaleDateString("en-GB");
function dosRow(row, key) {  // a finding's row: its buttons, and it fades when it is false or removed
  row.dataset.key = key; row.dataset.mark = dos.d.marks[key.replace(/^page\//, "")] || "";
  return row;
}
function dosAll(keys) {  // for a whole username or email at once
  const box = el("span", undefined, "inc-bar dos-all");
  const run = (value) => async (ev) => { const b = ev.currentTarget; b.disabled = true; try { await dosSay(keys, value); } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); } b.disabled = false; };
  box.append(incSmall(`All ${keys.length} correct`, run("me")), incSmall("All false", run("not")));
  return box;
}

// ---------- the panel
function dosPanel(d) {
  dos.d = d;
  if (dos.who !== incPerson) { dos.who = incPerson; dos.pick = ""; dos.at.clear(); dos.map = null; dos.by = { users: "", emails: "" }; dos.find = ""; dos.pages = dosClean(); }
  dos.box = el("section", undefined, "dos");
  dos.box.id = "inc-dossier";
  dosDraw();
  return dos.box;
}
const dosKeys = (w) => w.types.flatMap((k) => k.platforms.flatMap((x) => x.finds.map((f) => f.key)));
function dosStays(d) {  // you are going through what you have not looked at: the list stays, so that no row moves under your mouse. -> its new filters, or nothing if it has to be drawn anew
  const l = dos.list, now = dosNow();
  if (!DOS_LISTS[dos.view] || l?.view !== dos.view || !now.only.has("new") || !l.box.isConnected || dosKeys(d[dos.view]).some((k) => !l.keys.has(k))) return null;
  const x = document.createDocumentFragment(), was = JSON.stringify(now.by);
  dosWhere(x, d[dos.view]);
  return JSON.stringify(now.by) === was && [...x.children].filter((y) => y.matches(".dos-chips, .dos-by"));
}
function dosDraw(fresh) {
  const i = document.activeElement, at = i?.id === "dos-find" && [i.selectionStart, i.selectionEnd];
  dosDrawn(fresh); dosFold();
  if (at && $("dos-find")) { $("dos-find").focus({ preventScroll: true }); $("dos-find").setSelectionRange(...at); }  // you were typing in its search
}
function dosDrawn(fresh) {  // fresh: only the numbers changed, you did not choose anything
  const d = dos.d, box = el("div", undefined, "panel"), tabs = [];
  const n = d.dossier.nodes.filter((x) => x.id !== "me" && !(x.kind in { name: 1, email: 1, user: 1, phone: 1, domain: 1, plate: 1 })), sure = d.report.findings.length;
  const about = (n.length || sure ? `${sure} correct, ${d.report.unmarked} not looked at, ${d.report.false} false${d.report.removed.length ? `, ${d.report.removed.length} removed` : ""}` : "Run a scan first. What it finds is drawn here.");
  for (const [k, name] of [["map", "Map"], ["platforms", "Platforms"], ["pages", "Pages"], ["report", "Report"], ["advice", "Recommendations"]]) {
    const b = btn(name, () => { dos.view = k; dosDraw(); }, "pill"); b.setAttribute("aria-pressed", String(dos.view === k)); tabs.push(b);
  }
  const head = vwTitle(incPerson ? "Dossier of " + incFirst() : "Dossier", about, ...tabs), there = dos.view === "map" && dos.map?.el.parentNode;
  if (there && there.parentNode === dos.box) {  // the map stays as it is until you press Refresh; only what is around it follows
    const news = document.createDocumentFragment();
    dosNew(news, d.new); dos.box.firstChild.replaceWith(head); there.querySelector(":scope > .dos-new")?.remove(); there.prepend(news); dosMapOld();
    return;
  }
  const bars = fresh === true && dosStays(d);
  if (bars?.length) {
    const at = dos.list.box, news = document.createDocumentFragment(), old = at.querySelectorAll(":scope > .dos-chips, :scope > .dos-by");
    old[0].before(...bars); old.forEach((x) => x.remove());
    dosNew(news, d.new); dos.box.firstChild.replaceWith(head); at.querySelector(":scope > .dos-new")?.remove(); at.prepend(news);
    return;
  }
  dos.box.replaceChildren(head, box);
  if (dos.view === "advice") { recDraw(box, d); return; }
  if (dos.view !== "report") dosNew(box, d.new);
  if (n.length || sure || d.todo.length) { if (dos.view === "map") dosMap(box); else if (DOS_LISTS[dos.view]) { dosWhere(box, d[dos.view]); dos.list = { box, view: dos.view, keys: new Set(dosKeys(d[dos.view])) }; } else dosReport(box, d); }
  if (!box.childNodes.length) box.append(el("p", "Nothing here yet.", "hint"));
}

// ---------- usernames and emails that turned up at your accounts and are not in the settings: which are yours?
function dosNew(box, all) {
  const open = all.filter((x) => !x.mark);
  if (!open.length) return;
  const mine = incPerson ? "theirs" : "yours", part = el("div", undefined, "dos-new");
  const line = (x) => {
    const row = el("div", undefined, "item inc-row"), t = el("span", x.title), web = x.links.find(([k]) => /^account\/https?:/.test(k));
    t.append(el("small", `${x.kind === "address" ? "Email" : "Username"} · ${x.sub}${x.with.length ? " · together with " + x.with.join(", ") : ""}`));
    row.append(t, dosButtons(x.key)); if (web) row.append(incLink("Open", web[0].slice(8)));
    return dosRow(row, x.key);
  };
  part.append(el("h3", `New details to look at (${open.length})`),
    el("p", `An account is tied to each of these, but it is not in the settings. Open shows where it came from. Correct — it is, or was, ${mine}: it goes into the dossier and onto the map with its accounts. False — it is not ${mine}, so it is hidden and left out.`, "hint inc-src"),
    ...open.slice(0, 6).map(line));
  if (open.length > 6) part.append(incSmall(`Show all ${open.length}`, (ev) => ev.currentTarget.replaceWith(...open.slice(6).map(line))));
  box.append(part);
}

// ---------- the map: things that are connected pull together, everything else pushes apart
function dosPlace(nodes, edges) {
  const ix = new Map(nodes.map((x, i) => [x.id, i])), near = nodes.map(() => []);
  for (const e of edges) { const a = ix.get(e.a), b = ix.get(e.b); near[a].push(b); near[b].push(a); }
  const ids = nodes.filter((x) => x.id !== "me" && near[ix.get(x.id)].includes(ix.get("me")));
  let turn = 0;
  const total = ids.reduce((s, x) => s + 2 + near[ix.get(x.id)].length, 0) || 1, angle = new Map();
  for (const x of ids) { const w = 2 + near[ix.get(x.id)].length; angle.set(x.id, ((turn + w / 2) / total) * 2 * Math.PI); turn += w; }
  nodes.forEach((x, i) => {  // a place to start from
    const was = dos.at.get(x.id);
    if (was) { x.x = was.x; x.y = was.y; return; }
    if (x.id === "me") { x.x = 0; x.y = 0; return; }
    if (angle.has(x.id)) { x.x = 150 * Math.cos(angle.get(x.id)); x.y = 150 * Math.sin(angle.get(x.id)); return; }
    const up = near[i].map((j) => angle.get(nodes[j].id)).find((a) => a !== undefined) ?? i, spread = up + (((i * 7) % 11) - 5) * 0.09, r = 250 + ((i * 5) % 4) * 28;
    x.x = r * Math.cos(spread); x.y = r * Math.sin(spread);
  });
  const known = nodes.every((x) => dos.at.has(x.id));
  dosSettle(nodes, edges, ix, known ? 0 : 220);
  for (const x of nodes) dos.at.set(x.id, x);
  return ix;
}
function dosPush(nodes, mx, my) {  // everything pushes everything else away that is nearer than 300
  const n = nodes.length;
  if (n <= 150) {
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const dx = nodes[i].x - nodes[j].x || 0.1, dy = nodes[i].y - nodes[j].y || 0.1, q = dx * dx + dy * dy;
      if (q > 90000) continue;
      const f = 2600 / Math.max(q, 60), l = Math.sqrt(q);
      mx[i] += dx / l * f; my[i] += dy / l * f; mx[j] -= dx / l * f; my[j] -= dy / l * f;
    }
    return;
  }
  // many: put them in squares. A square next to yours counts circle by circle, one further away as a whole. That is nearly the same, and takes a second instead of ten
  const size = 50, squares = new Map(), mine = new Array(n);
  for (let i = 0; i < n; i++) {
    const cx = Math.floor(nodes[i].x / size), cy = Math.floor(nodes[i].y / size), k = cx * 100003 + cy;
    let c = squares.get(k);
    if (!c) squares.set(k, c = { cx, cy, x: 0, y: 0, all: [] });
    c.x += nodes[i].x; c.y += nodes[i].y; c.all.push(i); mine[i] = c;
  }
  const list = [...squares.values()];
  for (const c of list) { c.x /= c.all.length; c.y /= c.all.length; }
  for (const c of list) {
    const near = [], far = [];
    for (const o of list) { const a = Math.abs(o.cx - c.cx), b = Math.abs(o.cy - c.cy); if (a <= 1 && b <= 1) near.push(o); else if (a <= 6 && b <= 6) far.push(o); }
    for (const i of c.all) {
      const x = nodes[i].x, y = nodes[i].y;
      let fx = 0, fy = 0;
      for (const o of near) for (const j of o.all) {
        if (j === i) continue;
        const dx = x - nodes[j].x || (i < j ? 0.1 : -0.1), dy = y - nodes[j].y || (i < j ? 0.1 : -0.1), q = dx * dx + dy * dy, f = 2600 / Math.max(q, 60) / Math.sqrt(q);
        fx += dx * f; fy += dy * f;
      }
      for (const o of far) {
        const dx = x - o.x, dy = y - o.y, q = dx * dx + dy * dy;
        if (q > 90000) continue;
        const f = 2600 * o.all.length / Math.max(q, 60) / Math.sqrt(q);
        fx += dx * f; fy += dy * f;
      }
      mx[i] += fx; my[i] += fy;
    }
  }
}
function dosSettle(nodes, edges, ix, steps, held) {
  for (let s = 0; s < steps; s++) {
    const cool = 1 - s / steps, mx = new Float64Array(nodes.length), my = new Float64Array(nodes.length);
    dosPush(nodes, mx, my);
    for (const e of edges) {
      const a = ix.get(e.a), b = ix.get(e.b), dx = nodes[b].x - nodes[a].x, dy = nodes[b].y - nodes[a].y, l = Math.hypot(dx, dy) || 1, f = (l - (e.a === "me" ? 140 : 85)) * (e.why ? 0.02 : 0.06);
      mx[a] += dx / l * f; my[a] += dy / l * f; mx[b] -= dx / l * f; my[b] -= dy / l * f;
    }
    nodes.forEach((x, i) => {
      if (x.id === "me" || x.id === held) return;
      const l = Math.hypot(mx[i], my[i]) || 1, m = Math.min(l, 14 * cool + 1);
      x.x += mx[i] / l * m - x.x * 0.002; x.y += my[i] / l * m - x.y * 0.002;
    });
  }
}
function dosMap(box) {  // drawn when you first look at it, and then again only when you press Refresh
  if (dos.map) { box.append(dos.map.el); dosMapOld(); return; }
  const m = dos.map = { el: el("div", undefined, "dos-mapbox"), g: null };
  m.el.append(skMap()); box.append(m.el);
  if (tab === "dossier") dosOpen();
}
function dosOpen() {  // you are looking at the dossier now
  const m = dos.map;
  if (dos.view !== "map" || !m || m.g || m.wait) return;
  m.wait = setTimeout(() => { m.wait = 0; if (dos.map === m && !m.g) { m.g = dos.d.dossier; dosMapDraw(); } }, 30);  // the page itself is painted first
}
const dosSame = (a, b) => a === b || JSON.stringify([a.nodes, a.edges]) === JSON.stringify([b.nodes, b.edges]);
function dosMapOld() {  // something changed since it was drawn: say so at the button
  const m = dos.map, old = !!m?.g && !dosSame(m.g, dos.d.dossier);
  m?.fresh?.classList.toggle("main", old);
  if (m?.note) m.note.textContent = old ? "Something changed since this map was drawn" : "";
}
async function dosMapFresh() {
  const m = dos.map;
  m.fresh.disabled = true; m.note.textContent = "Refreshing…";
  try { await dosFresh(); if (dos.map !== m) return; m.g = dos.d.dossier; dosMapDraw(); }
  catch (e) { m.fresh.disabled = false; dosMapOld(); await question({ title: "Not refreshed", text: e.message, ok: "OK" }); }
}
function dosMapDraw() {
  const m = dos.map, g = m.g, box = document.createDocumentFragment(), bar = el("div", undefined, "chips dos-chips"), count = {};
  for (const x of g.nodes) count[x.kind] = (count[x.kind] || 0) + 1;
  for (const [k, name] of Object.entries(DOS_KINDS)) {
    if (!count[k]) continue;
    const b = btn(`${name} ${count[k]}`, () => { if (dos.off.has(k)) dos.off.delete(k); else dos.off.add(k); dosMapDraw(); }, "chip k-" + k);
    b.setAttribute("aria-pressed", String(!dos.off.has(k))); b.title = dos.off.has(k) ? "Show" : "Hide"; bar.append(b);
  }
  const only = btn("Only correct", () => { dos.sure = !dos.sure; dosMapDraw(); }, "chip"); only.setAttribute("aria-pressed", String(dos.sure)); bar.append(only);
  const turn = el("div", undefined, "inc-bar dos-fresh");
  m.fresh = incSmall("Refresh", dosMapFresh); m.fresh.title = "Draw the map again with everything you marked and found since"; m.note = el("span", "", "hint"); m.note.setAttribute("role", "status");
  turn.append(m.fresh, m.note);
  let nodes = g.nodes.filter((x) => !dos.off.has(x.kind) && (!dos.sure || x.mark === "me")).map((x) => ({ ...x }));
  const has = new Set(nodes.map((x) => x.id)), edges = g.edges.filter((e) => has.has(e.a) && has.has(e.b));
  const ix = dosPlace(nodes, edges), names = new Map(nodes.map((x) => [x.id, x]));
  if (!names.has(dos.pick)) dos.pick = "";
  const near = new Map(nodes.map((x) => [x.id, []]));
  for (const e of edges) { near.get(e.a).push([e.b, e.why]); near.get(e.b).push([e.a, e.why]); }
  // the picture
  const xs = nodes.map((x) => x.x), ys = nodes.map((x) => x.y), pad = 60;
  const all = [Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) - Math.min(...xs) + 2 * pad, Math.max(...ys) - Math.min(...ys) + 2 * pad];
  let view = [...all];
  const svg = incSvg("svg", { class: "dos-map", role: "group", "aria-label": "Map of connections" }), lines = incSvg("g", {}), dots = incSvg("g", {});
  const show = () => svg.setAttribute("viewBox", view.join(" "));
  show();
  if (nodes.length <= 45) svg.classList.add("names");
  const drawnE = edges.map((e) => { const leak = names.get(e.a)?.kind === "leak" || names.get(e.b)?.kind === "leak"; const l = incSvg("line", { class: (e.why ? "why" : "") + (leak ? " leak" : "") }); if (e.why) l.append(incSvg("title", {}, e.why)); lines.append(l); return l; });
  const drawn = nodes.map((x) => {
    const r = x.id === "me" ? 30 : x.kind in { name: 1, email: 1, user: 1, phone: 1, domain: 1, plate: 1 } ? 17 : 11;
    const c = incSvg("g", { class: `dos-n k-${x.kind}` + (x.mark === "me" ? "" : " open") + (x.state ? " life-" + x.state : "") + (x.hot ? " hot" : ""), tabindex: 0, role: "button", "aria-label": `${x.id === "me" ? "Person" : DOS_KINDS[x.kind]}: ${x.title}` });
    c.append(incSvg("circle", { r }));
    const photo = x.id === "me" && dos.d.details.photo;
    if (photo) c.append(incSvg("clipPath", { id: "dos-face" }, incSvg("circle", { r: r - 2 })), incSvg("image", { href: photo, x: -r, y: -r, width: 2 * r, height: 2 * r, "clip-path": "url(#dos-face)", preserveAspectRatio: "xMidYMid slice" }));
    else c.append(incSvg("svg", { x: -r * 0.6, y: -r * 0.6, width: r * 1.2, height: r * 1.2, viewBox: "0 0 24 24" }, incSvg("path", { d: DOS_ICON[x.kind] })));
    c.append(incSvg("text", { y: r + 13 }, x.title.length > 26 ? x.title.slice(0, 25) + "…" : x.title));
    c.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); pick(x.id); } });
    dots.append(c);
    return c;
  });
  const place = () => {
    edges.forEach((e, i) => { const a = names.get(e.a), b = names.get(e.b); for (const [k, v] of [["x1", a.x], ["y1", a.y], ["x2", b.x], ["y2", b.y]]) drawnE[i].setAttribute(k, v.toFixed(1)); });
    nodes.forEach((x, i) => drawn[i].setAttribute("transform", `translate(${x.x.toFixed(1)} ${x.y.toFixed(1)})`));
  };
  place();
  svg.append(lines, dots);
  const side = el("div", undefined, "dos-side");
  side.setAttribute("aria-live", "polite");
  const pick = (id) => {
    dos.pick = id;
    const lit = new Set([id, ...(near.get(id) || []).map(([k]) => k)]);
    svg.classList.toggle("picked", !!id);
    nodes.forEach((x, i) => { drawn[i].classList.toggle("lit", !!id && lit.has(x.id)); drawn[i].classList.toggle("sel", x.id === id); });
    edges.forEach((e, i) => drawnE[i].classList.toggle("lit", !!id && (e.a === id || e.b === id)));
    dosSide(side, names.get(id), near.get(id) || [], names, pick, g);
  };
  // drag a thing and its neighbours follow; drag the background to move; the buttons zoom
  const at = (ev) => { const m = svg.getScreenCTM().inverse(), p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m); return [p.x, p.y]; };
  let hold = null;
  svg.addEventListener("pointerdown", (ev) => {
    const i = drawn.findIndex((c) => c.contains(ev.target));
    hold = { i, from: at(ev), view: [...view], moved: false, sx: ev.clientX, sy: ev.clientY };
    svg.setPointerCapture(ev.pointerId);
  });
  svg.addEventListener("pointermove", (ev) => {
    if (!hold) return;
    if (!hold.moved && Math.hypot(ev.clientX - hold.sx, ev.clientY - hold.sy) < 5) return;
    hold.moved = true;
    const [x, y] = at(ev);
    if (hold.i < 0) { view[0] -= x - hold.from[0]; view[1] -= y - hold.from[1]; show(); return; }
    nodes[hold.i].x = x; nodes[hold.i].y = y;
    dosSettle(nodes, edges, ix, nodes.length > 120 ? 1 : 3, nodes[hold.i].id);
    place();
  });
  const drop = (ev) => { if (hold && !hold.moved && ev.type === "pointerup") pick(hold.i < 0 ? "" : nodes[hold.i].id); hold = null; };
  svg.addEventListener("pointerup", drop); svg.addEventListener("pointercancel", drop);
  const zoom = (k) => { const w = view[2] * k, h = view[3] * k; view = [view[0] + (view[2] - w) / 2, view[1] + (view[3] - h) / 2, w, h]; svg.classList.toggle("names", nodes.length <= 45 || view[2] < all[2] * 0.6); show(); };
  svg.addEventListener("wheel", (ev) => { if (!ev.ctrlKey) return; ev.preventDefault(); zoom(ev.deltaY > 0 ? 1.15 : 0.87); }, { passive: false });
  const tools = el("div", undefined, "dos-zoom");
  for (const [t, name, fn] of [["+", "Zoom in", () => zoom(0.75)], ["−", "Zoom out", () => zoom(1.33)], ["⤢", "Show everything", () => { view = [...all]; zoom(1); }]]) { const b = btn(t, fn, "small"); b.title = name; b.setAttribute("aria-label", name); tools.append(b); }
  const frame = el("div", undefined, "dos-frame"), grid = el("div", undefined, "dos-grid");
  frame.append(svg, tools); grid.append(frame, side);
  box.append(turn, bar, grid);
  if (g.more) box.append(el("p", `${g.more} more findings are not drawn. Mark the false ones to make room.`, "hint inc-src"));
  m.el.replaceChildren(box); dosMapOld();
  pick(dos.pick);
}
function dosSide(side, x, near, names, pick, g) {
  side.textContent = "";
  if (!x) {
    side.append(el("b", "How to read it"), el("p", "Click a circle to see what it is and what it is connected to. Drag to move things.", "hint"));
    const key = el("div", undefined, "dos-key");
    key.append(el("span", "Correct", "full"), el("span", "Not looked at yet", "open"), ...(g.nodes.some((x) => x.hot) ? [el("span", "Used with a leaked password", "hot")] : []), el("span", "A connection between findings", "why"));
    side.append(key);
    const ties = g.edges.filter((e) => e.why && names.has(e.a) && names.has(e.b));
    if (ties.length) side.append(el("b", `${ties.length} ${ties.length === 1 ? "connection" : "connections"} between findings`));
    for (const e of ties.slice(0, 8)) side.append(btn(`${dosName(names.get(e.a))} – ${dosName(names.get(e.b))}: ${e.why}`, () => pick(e.a), "link"));
    return;
  }
  side.append(el("small", x.id === "me" ? "Person" : DOS_KINDS[x.kind], "hint"), el("b", x.title));
  const say = (t) => t && side.append(el("p", t, "hint"));
  say([x.host, incDate(x.date) || String(x.date || "").slice(0, 4)].filter(Boolean).join(" · ")); say(x.sub && x.sub.length > 260 ? x.sub.slice(0, 259) + "…" : x.sub);
  if (x.hot) side.append(el("p", x.kind === "leak" ? "Held a password from the vault" : "Used with a leaked password", "error"));
  if (x.shows?.length) side.append(el("p", "Shows " + (incPerson ? incFirst() + "'s " : "your ") + x.shows.join(", "), "error"));
  if (x.kind in INC_FOUND) {
    const acts = el("div", undefined, "inc-bar"); acts.append(dosButtons(x.id)); if (x.kind === "leak") acts.append(...ltrLeak(x.title, x.host)); if (x.url) acts.append(incLink("Open", x.url)); side.append(acts);
  }
  if (!near.length) return;
  side.append(el("b", `Connected to ${near.length}`));
  const list = el("div", undefined, "dos-near");
  for (const [k, why] of near) list.append(btn(dosName(names.get(k)) + (why ? ": " + why : ""), () => pick(k), "link"));
  side.append(list);
}
const dosName = (x) => x.title + ({ leak: " (leak)", account: " (account)", sender: " (mail sender)", google: " (Google)", stealer: " (infected computer)", password: " (password)" }[x.kind] || "");
const INC_FOUND = { password: 1, username: 1, address: 1, stealer: 1, google: 1, leak: 1, account: 1, sender: 1, page: 1 };  // the kinds that are findings, not your own details

// ---------- the platforms: where the accounts are, by type. And in the same way the pages that mention you, by the type of website
function dosPlatforms(type) {  // from the statistics, with one type open
  if (type) { dos.types.add(type); dos.sure = false; dos.only.clear(); dos.by = { users: "", emails: "" }; dos.find = ""; }
  dos.view = "platforms"; dosDraw(); go("dossier");
}
const DOS_ONLY = {  // the filters: name, which accounts, what it says when you point at it
  new: ["Not looked at", (f) => !f.mark, "Accounts you have not marked yet. What you mark stays in the list until you choose a filter again"],
  active: ["Active", (f) => f.mark === "me" && dos.d.state[f.key] === "active", "Correct accounts and profile pages you marked Active"],
  old: ["Old", (f) => f.mark === "me" && dos.d.state[f.key] === "old", "Correct accounts and profile pages you marked Old"],
  asked: ["Requested removal", (f) => !!ltrAsked(dos.d, f.page ? f.key.replace(/^page\//, "") : f.key.replace(/^account\//, "")), "Accounts you asked a website to delete, still waiting for an answer"],
};
const DOS_PAGES = {
  new: ["Not looked at", (f) => !f.mark, "Pages you have not marked yet. What you mark stays in the list until you choose a filter again"],
  ok: ["Acceptable", (f) => f.mark === "me" && dos.d.wish[f.key] === "ok", "Correct pages you marked Acceptable"],
  unwanted: ["Unwanted", (f) => f.mark === "me" && dos.d.wish[f.key] === "unwanted", "Correct pages you marked Unwanted. Your assistant can ask the websites to remove them"],
  asked: ["Requested removal", (f) => !!ltrAsked(dos.d, f.key.replace(/^page\//, "")), "Pages you asked a website to remove, still waiting for an answer"],
};
const dosPiece = ([kind, value]) => kind + "\n" + value;  // one detail on a page, in the menu
const DOS_LISTS = {
  platforms: { only: DOS_ONLY, one: "platform", many: "platforms", thing: "account", things: "accounts", hint: "Search by platform, address, username or email",
    none: "No accounts were found yet. Run the checks of usernames and emails, or upload a mailbox under New Scan, Advanced.",
    say: (n) => `Accounts on ${incNum(n)} ${n === 1 ? "platform" : "platforms"}. Profiles that turned up as pages are here too, posts and articles are not. False and removed ones are left out.`,
    text: (f) => [f.url, ...f.users, ...f.emails, ...f.with], picks: dosPickOwn, of: (by) => [by.users, by.emails].filter(Boolean).join(" or "),
    fits: (f, by) => !(by.users || by.emails) || f.users.includes(by.users) || f.emails.includes(by.emails) },  // both chosen: accounts of either
  pages: { only: DOS_PAGES, one: "website", many: "websites", thing: "page", things: "pages", hint: "Search by website, title, address, text or detail",
    none: "No pages were found yet. Run the check Pages about you under New Scan.",
    say: (n, all) => incYou(`${incNum(all)} ${all === 1 ? "page that mentions" : "pages that mention"} you, on ${incNum(n)} ${n === 1 ? "website" : "websites"}. `) + "Under each one is what was found on it. False and removed ones are left out.",
    text: (f) => [f.url, f.title, f.sub, ...f.with, ...f.holds.flat()], picks: dosPickHolds, of: (by) => (by.piece ? by.piece.split("\n")[1] : by.kind),
    fits: (f, by) => (!by.kind || f.holds.some(([k]) => k === by.kind)) && (!by.piece || f.holds.some((x) => dosPiece(x) === by.piece)) },
};
function dosPick(k, name, every, groups) {  // a menu that filters the list. groups: [[title, [[value, text, how many]]]]
  const s = el("select"), by = dosNow().by; s.id = "dos-by-" + k; s.setAttribute("aria-label", name); s.append(Object.assign(el("option", every), { value: "" }));
  for (const [title, rows] of groups) {
    const into = title ? Object.assign(el("optgroup"), { label: title }) : s; if (title) s.append(into);
    for (const [value, text, n] of rows) into.append(Object.assign(el("option", `${text} (${incNum(n)})`), { value }));
  }
  s.value = by[k]; s.classList.toggle("on", !!by[k]);
  s.onchange = () => { by[k] = s.value; dosDraw(); $(s.id)?.focus(); };
  return s;
}
function dosPickOwn(all) {  // by username and by email: only those that have accounts, in the order of the settings
  const order = { users: dos.d.targets.usernames, emails: dos.d.targets.emails }, out = [];
  for (const [k, every, name] of [["users", "All usernames", "Username"], ["emails", "All emails", "Email"]]) {
    const n = new Map(), at = (v) => { const i = order[k].indexOf(v); return i < 0 ? 999 : i; };
    for (const f of all) for (const v of f[k]) n.set(v, (n.get(v) || 0) + 1);
    if (!n.has(dos.by[k])) dos.by[k] = "";
    if (n.size) out.push(dosPick(k, name, every, [["", [...n.keys()].sort((a, b) => at(a) - at(b) || a.localeCompare(b)).map((v) => [v, v, n.get(v)])]]));
  }
  return out;
}
function dosPickHolds(all) {  // by what is on the page: the kind of detail, and one of them, such as one phone number
  const by = dos.pages.by, kinds = new Map(), pieces = new Map(), out = [];
  for (const f of all) {
    for (const k of new Set(f.holds.map(([k]) => k))) kinds.set(k, (kinds.get(k) || 0) + 1);
    for (const x of f.holds) if (x[1]) { const p = dosPiece(x), was = pieces.get(p); if (was) was[2]++; else pieces.set(p, [p, x[1], 1, x[0]]); }
  }
  if (!kinds.has(by.kind)) by.kind = "";
  if (!pieces.has(by.piece) || by.kind && pieces.get(by.piece)[3] !== by.kind) by.piece = "";
  const order = Object.keys(DOS_HOLDS), names = [...kinds.keys()].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const groups = names.filter((k) => !by.kind || k === by.kind).map((k) => [by.kind ? "" : DOS_HOLDS[k], [...pieces.values()].filter((x) => x[3] === k).sort((a, b) => b[2] - a[2] || a[1].localeCompare(b[1]))]).filter(([, rows]) => rows.length);
  if (names.length) out.push(dosPick("kind", "Data found on the page", "Any data", [["", names.map((k) => [k, DOS_HOLDS[k], kinds.get(k)])]]));
  if (groups.length) out.push(dosPick("piece", "One detail found on the page", by.kind ? `Any ${by.kind === "Other words" ? "word" : by.kind.toLowerCase()}` : "Any detail", groups));
  return out;
}
const DOS_HOLDS = { Name: "Names", "Date of birth": "Date of birth", "Home address": "Home address", "Phone number": "Phone numbers", Email: "Emails", Username: "Usernames", Website: "Websites", "Number plate": "Number plates",
  "National ID number": "National ID number", "Device address (MAC)": "Device addresses (MAC)", "Other words": "Other words" };  // as in dossier.HOLDS
function dosWhere(box, w) {
  const l = DOS_LISTS[dos.view], now = dosNow(), what = dos.view;
  const bar = el("div", undefined, "chips dos-chips"), only = btn("Only correct", () => { now.sure = !now.sure; if (now.sure) now.only.delete("new"); dosDraw(); }, "chip"), all = w.types.flatMap((k) => k.platforms.flatMap((x) => x.finds));
  only.setAttribute("aria-pressed", String(now.sure)); only.title = `Only ${l.things} you marked Correct`; bar.append(only);
  for (const [k, [name, is, tip]] of Object.entries(l.only)) {  // more than one: those that fit any of them
    const n = all.filter(is).length, b = btn(name + (n ? " " + incNum(n) : ""), () => { if (!now.only.delete(k)) { now.only.add(k); if (k === "new") now.sure = false; } dosDraw(); }, "chip");
    b.setAttribute("aria-pressed", String(now.only.has(k))); b.title = tip; bar.append(b);
  }
  const pickers = el("div", undefined, "inc-bar dos-by"); pickers.append(...l.picks(all));
  const find = el("input", undefined, "nws-find"), fold = incSmall("Collapse all", () => {
    const rows = [...dos.box.querySelectorAll(".dos-type")], open = !rows.some((x) => x.open);
    for (const x of rows) { if (!open) x.querySelectorAll(".dos-site[open]").forEach((y) => { y.open = false; }); x.open = open; }
  }), save = incSmall("Export", async () => { if (await incFile(what, save)) { save.textContent = "Saved to your downloads"; setTimeout(() => { save.textContent = "Export"; }, 3000); } });
  find.type = "search"; find.id = "dos-find"; find.maxLength = 200; find.autocomplete = "off"; find.placeholder = "Search the " + what; find.value = now.find;
  find.setAttribute("aria-label", l.hint); find.title = l.hint;
  let wait = 0; fold.id = "dos-fold";
  find.oninput = () => { now.find = find.value; clearTimeout(wait); wait = setTimeout(() => { if (list.isConnected) draw(); else dosDraw(); }, 150); };
  save.title = `Save all ${what} as a .csv file for a spreadsheet, whatever the filters show`;
  const list = el("div", undefined, "dos-list"), draw = () => { list.replaceChildren(); dosList(list, w); dosFold(); };
  list.addEventListener("toggle", dosFold, true);
  pickers.prepend(find); pickers.append(fold, save);
  if (w.count) box.append(bar, pickers);
  box.append(list); draw();
}
function dosFold() {  // what the button that folds the types would do now
  const b = $("dos-fold"), rows = [...dos.box.querySelectorAll(".dos-type")];
  if (b) { b.hidden = !rows.length; b.textContent = rows.some((x) => x.open) ? "Collapse all" : "Expand all"; }
}
function dosList(box, w) {  // the platforms or websites that fit the filters and the search
  const l = DOS_LISTS[dos.view], now = dosNow(), by = now.by, any = l.of(by), words = now.find.toLowerCase().split(/\s+/).filter(Boolean);
  const said = (f, text) => { const t = [text, ...l.text(f)].join("\n").toLowerCase(); return words.every((x) => t.includes(x)); };
  const fits = (f) => (!now.sure || f.mark === "me") && l.fits(f, by) && (!now.only.size || [...now.only].some((k) => l.only[k][1](f)));
  const types = w.types.map((k) => ({ name: k.name, rows: k.platforms.map((x) => ({ name: x.name, finds: x.finds.filter((f) => fits(f) && (!words.length || said(f, k.name + "\n" + x.name))) })).filter((x) => x.finds.length) })).filter((k) => k.rows.length);
  const n = types.reduce((s, k) => s + k.rows.length, 0), max = Math.max(1, ...types.map((k) => k.rows.length));
  if (!n) { box.append(el("p", w.count ? (words.length ? `Nothing fits “${now.find.trim()}”${any || now.sure || now.only.size ? " with these filters" : ""}.` : any ? `No ${l.thing} with ${any} fits these filters.` : now.only.size === 1 && now.only.has("new") ? `You have looked at every ${l.thing}.` : now.only.size ? `No ${l.thing} fits this: ${[...now.only].map((k) => l.only[k][0]).join(" or ")}.` : `No ${l.thing} is marked correct yet.`) : l.none)); return; }
  box.append(el("p", l.say(n, types.reduce((s, k) => s + k.rows.reduce((m, x) => m + x.finds.length, 0), 0)), "hint inc-src"));
  for (const k of types) {
    const x = el("details", undefined, "dos-type"), s = el("summary"), track = el("span", undefined, "track"), fill = el("span", undefined, "fill"), names = k.rows.map((y) => y.name);
    fill.style.width = (k.rows.length / max) * 100 + "%"; track.append(fill);
    s.append(el("span", k.name, "name"), track, el("span", incNum(k.rows.length), "num"), el("small", names.slice(0, 8).join(", ") + (names.length > 8 ? ` and ${names.length - 8} more` : "")));
    x.append(s);
    let drawn = false;
    const draw = () => { if (drawn) return; drawn = true; x.append(...k.rows.map(dosSite)); };
    x.open = words.length && n <= 100 || now.types.has(k.name); if (x.open) draw();  // a search opens what it found, unless that is a lot
    x.ontoggle = () => { if (x.open) draw(); if (words.length) return; if (x.open) now.types.add(k.name); else now.types.delete(k.name); };
    box.append(x);
  }
}
function dosSite(x) {  // one row for each platform or website. With several accounts or pages it opens to show them
  const now = dosNow(), pages = dos.view === "pages", real = (f) => f.profile || dosHasPath(f.url), profiles = x.finds.filter(real), traces = x.finds.filter((f) => !real(f));  // an account of its own, or only a sign that your email is known there
  const alone = x.finds.length === 1, rows = pages ? x.finds.map((f) => dosPage(x, f)) : [...profiles.map((f) => dosFind(x, f, alone)), ...traces.map((f) => dosTrace(x, f, alone))];
  if (alone) return rows[0];
  const box = el("details", undefined, "dos-site"), s = el("summary", undefined, "item inc-row"), t = el("span", x.name), sure = x.finds.filter((f) => f.mark === "me").length;
  const many = (n, one, more) => n && `${n} ${n === 1 ? one : more}`;
  t.append(el("small", [...pages ? [many(x.finds.length, "page", "pages")] : [], !pages && many(profiles.length, "account", "accounts"), !pages && many(traces.length, "email trace", "email traces"), sure && `${sure} correct`].filter(Boolean).join(" · ")));
  s.append(t); box.append(s, ...rows);
  box.open = now.sites.has(x.name);
  box.ontoggle = () => { if (box.open) now.sites.add(x.name); else now.sites.delete(x.name); };
  return box;
}
function dosHasPath(url) { try { return new URL(url).pathname.replace(/\/+$/, "").length > 0; } catch { return /^https?:\/\/[^/]+\/[^/]/.test(url); } }
function dosFind(x, f, named) {  // a real profile: shown by its own address. named: with the name of the platform
  const at = f.url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 80), row = el("div", undefined, "item inc-row"), t = el("span", named || !at ? x.name : at);
  if (named || f.page) t.append(el("small", [named && at, f.page && (incPerson ? "found as a page that mentions them" : "found as a page that mentions you")].filter(Boolean).join(" · ")));
  row.append(t, dosButtons(f.key, { life: true })); if (f.url) row.append(incLink("Open", f.url));
  return dosRow(row, f.key);
}
function dosPage(x, f) {  // a page that mentions you, with what was found on it
  const row = el("div", undefined, "item inc-row dos-page"), t = el("span", f.title), at = f.url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/+$/, "").slice(0, 80), on = {};
  for (const [k, v] of f.holds) (on[k] ||= []).push(v);
  t.append(el("small", [at, incDate(f.date)].filter(Boolean).join(" · ")));
  if (f.sub) t.append(el("small", f.sub, "inc-quote"));
  if (f.holds.length) t.append(el("small", "On the page: " + Object.entries(on).map(([k, v]) => (v.join("") ? `${k.toLowerCase()} ${v.join(", ")}` : k.replace(/^\w/, (c) => c.toLowerCase()))).join(" · "), "inc-also"));
  row.append(t, dosButtons(f.key, { life: true }), incLink("Open", f.url));
  return dosRow(row, f.key);
}
function dosTrace(x, f, named) {  // an email trace: the platform merely showed your email, with a dropdown of exactly which addresses
  const row = el("div", undefined, "item inc-row"), t = el("span", named ? x.name : ""), host = f.url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/+$/, "").slice(0, 80);
  const drop = el("details", undefined, "dos-trace");
  drop.append(el("summary", ["email trace", f.with.length ? `${f.with.length} ${f.with.length === 1 ? "address" : "addresses"}` : "", host].filter(Boolean).join(" · ")), el("div", f.with.join(", ") || "—", "hint"));
  t.append(drop);
  row.append(t, dosButtons(f.key, { life: true })); if (f.url) row.append(incLink("Open", f.url));
  return dosRow(row, f.key);
}

// ---------- the report: only what is marked correct
const DOS_SUMS = [["given", "mail", "leaks", "ties"], [["found", "where", "social", "pulse"], ["brokers"], ["exposed", "emails"], ["score"]]];  // the groups side by side, then the columns under them
const DOS_TIPS = { ties: "On the map. Connected: tied to more than one of your details, or to another account. Connected to leaks: the same website has leaked. Stand-alone: hangs from one detail only",
  found: "What is not in Settings: emails, usernames, names and phone numbers that turned up at accounts of yours", leaks: "What leaked with your emails. The names are the leaks", emails: "Platforms that tell anyone that this email has an account there",
  exposed: "Which pages and leaks show it", pulse: "Accounts you marked Active or Old", where: "Platforms with an account you marked correct" };
function dosReport(box, d) {
  const r = d.report, sums = new Map(d.overview.map((x) => [x.key, x])), first = el("p", "Only findings marked correct are in the report. ", "hint");
  const part = (title, sub, ...inside) => { const x = el("section", undefined, "rep"); x.append(el("h3", title), el("p", sub, "hint"), ...inside); box.append(x); return x; };
  if (r.unmarked) first.append(`${incNum(r.unmarked)} ${r.unmarked === 1 ? "is" : "are"} not looked at yet. `, btn("Look through them", () => incOpen(INC_ORDER.find((k) => dosLeft(k, dos.d)) || INC_ORDER[1]), "link"));
  box.append(el("h2", "Report"), first);

  const top = el("div", undefined, "rep-sums"), under = el("div", undefined, "rep-sums");
  for (const k of DOS_SUMS[0]) top.append(dosSum(sums.get(k)));
  for (const keys of DOS_SUMS[1]) { const col = el("div"); col.append(...keys.map((k) => dosSum(sums.get(k))).filter(Boolean)); under.append(col); }
  part("Details", "A summary of discovered data", top, under);

  const asked = sums.get("requests"), waits = asked.rows[0][1];
  part("Removal requests", "A summary of ongoing data removal requests", dosSum(asked, true), ...(waits ? [btn("See the active ones", () => vwTo("dashboard", "inc-removals"), "link")] : []));

  part("To Do", "What you should do next", ...dosTodo(d));

  const files = el("div", undefined, "inc-bar");
  for (const [name, rows, about] of [["Removed", r.removed, "You marked these Removed. Undo puts one back among those not looked at."], ["False", r.hidden, "You marked these False. Undo puts one back among those not looked at."]]) {
    const b = btn(`${name} (${incNum(rows.length)})`, () => dosArchive(name, about, rows), "pill"); b.disabled = !rows.length; files.append(b);
  }
  part("Archive", "Findings that are hidden from dossier", files);
  dosExport(box, r);
}
function dosSum(x, bare) {  // one group of the summary: names and numbers. A long list opens with a click
  if (!x || !x.rows.length) return "";
  const box = el("div", undefined, "rep-sum"), dl = el("dl"), few = 8, most = 12;
  const line = ([name, v]) => {
    const dd = el("dd");
    if (!Array.isArray(v)) dd.textContent = typeof v === "number" ? incNum(v) : v;
    else {
      dd.textContent = v.slice(0, few).join("; ") || "–";
      if (v.length > few) dd.append(" ", btn(`and ${v.length - few} more`, () => { dd.textContent = v.join("; "); }, "link"));
    }
    return [el("dt", incYou(name)), dd];
  };
  dl.append(...x.rows.slice(0, most).flatMap(line));
  if (!bare) { const h = el("h4", x.title); if (DOS_TIPS[x.key]) h.title = incYou(DOS_TIPS[x.key]); box.append(h); }
  box.append(dl);
  if (x.rows.length > most) box.append(btn(`Show all ${x.rows.length}`, (ev) => { dl.append(...x.rows.slice(most).flatMap(line)); ev.currentTarget.remove(); }, "link"));
  return box;
}
function dosArchive(name, about, rows) {  // what is hidden from the dossier, in a window of its own
  return openForm(name, "Done", (box) => {
    const line = (y) => {
      const row = el("div", undefined, "item inc-row"), t = el("span", y.title), kind = DOS_KINDS[y.kind];
      t.append(el("small", [kind, y.time && "marked " + dosDay(y.time), dos.d.back[y.key.replace(/^page\//, "")] && "found again " + dosDay(dos.d.back[y.key.replace(/^page\//, "")]), y.url].filter(Boolean).join(" · ")));
      const undo = incSmall("Undo", async () => {
        undo.disabled = true; $("form-msg").textContent = "";
        try { await dosSay([y.key], ""); row.remove(); left--; $("form-title").textContent = `${name} (${incNum(left)})`; } catch (e) { $("form-msg").className = "error"; $("form-msg").textContent = e.message; undo.disabled = false; }
      });
      undo.setAttribute("aria-label", "Undo for " + y.title); row.append(t, undo); if (y.url) row.append(incLink("Open", y.url));
      return row;
    };
    let left = rows.length; const most = 50;
    $("form-title").textContent = `${name} (${incNum(left)})`;
    box.append(el("p", about, "hint"), ...rows.slice(0, most).map(line));
    if (rows.length > most) box.append(incSmall(`Show all ${incNum(rows.length)}`, (ev) => ev.currentTarget.replaceWith(...rows.slice(most).map(line))));
    return () => null;
  }, async () => true);
}
const DOS_FILES = [["all", "All (.zip)"], ["details", "Details"], ["requests", "Removal requests (.csv)"], ["todo", "To Do"], ["advice", "Recommendations"], ["links", "Links to findings (.csv)"]];
let dosSaved = "all";  // what was exported last
function dosExport(box, r) {
  const bar = el("div", undefined, "inc-bar rep-out"), msg = el("span", undefined, "hint"), hold = el("span", undefined, "rep-menu"), label = () => DOS_FILES.find(([k]) => k === dosSaved)[1];
  msg.setAttribute("role", "status");
  const save = async (what, name) => {
    dosSaved = what; open.lastChild.textContent = name; open.disabled = true; msg.className = "hint"; msg.textContent = "Making it…";
    try {
      if (what === "requests" || what === "links") { msg.textContent = await incFile(what, open) ? "Saved to your downloads." : ""; return; }
      const advice = what === "all" || what === "advice" ? recPaper(dos.d) : [];
      const u = URL.createObjectURL(await (await call(incUrl("/report"), { method: "POST", body: JSON.stringify({ what, advice }), headers: { "Content-Type": "application/json" } })).blob()), a = el("a");
      a.href = u; a.download = `${what === "all" ? "Digital footprint" : name} - ${(r.name || "me").replace(/[\\/:*?"<>|]/g, "")} - ${new Date().toLocaleDateString("en-CA")}.${what === "all" ? "zip" : "pdf"}`;
      a.click(); setTimeout(() => URL.revokeObjectURL(u), 120000);
      msg.textContent = "Saved to your downloads.";
    } catch (e) { msg.className = "error"; msg.textContent = e.message; } finally { open.disabled = false; }
  };
  const open = btn("", () => dosMenu(hold, open, save), "pill"); open.append(el("i", "▼"), el("span", label())); open.id = "dos-export"; open.setAttribute("aria-pressed", "true");
  open.setAttribute("aria-haspopup", "true"); open.setAttribute("aria-expanded", "false"); open.setAttribute("aria-label", "Export: choose what");
  hold.append(open); bar.append(el("span", "Export:"), hold, msg);
  const x = el("section", undefined, "rep last"); x.append(bar, el("p", "You can export: " + DOS_FILES.map(([, name]) => name).join("; ") + ". All puts the other five into one .zip, each as a file of its own. Details, To Do and Recommendations are PDF files (A4), ready to print.", "hint")); box.append(x);
}
function dosMenu(hold, open, pick) {
  const was = hold.querySelector(".menu");
  if (was) { was.shut(); return; }
  const m = el("div", undefined, "menu");
  m.shut = () => { m.remove(); open.setAttribute("aria-expanded", "false"); document.removeEventListener("click", away); document.removeEventListener("keydown", key); };
  const away = (ev) => { if (!hold.contains(ev.target)) m.shut(); }, key = (ev) => { if (ev.key === "Escape") { m.shut(); open.focus(); } };
  m.setAttribute("role", "menu");
  for (const [k, name] of DOS_FILES) { const b = btn(name, () => { m.shut(); pick(k, name); }); b.setAttribute("role", "menuitem"); m.append(b); }
  hold.append(m); open.setAttribute("aria-expanded", "true"); m.firstChild.focus();
  document.addEventListener("click", away); document.addEventListener("keydown", key);
}
function dosTask(a) {  // a task of the home network, in its card
  const x = el("details", undefined, "dos-task lv" + a.level), s = el("summary"), c = el("input"), ul = el("ul");
  c.type = "checkbox"; c.checked = !!a.done; c.setAttribute("aria-label", "Done: " + a.title);
  c.onclick = (ev) => ev.stopPropagation();
  c.onchange = async () => { c.disabled = true; if (!await dosTick(a.key, c.checked)) { c.checked = !c.checked; c.disabled = false; } };
  s.append(c, el("span", a.title));
  a.steps.forEach((t) => ul.append(el("li", t)));
  x.append(s, el("p", a.why, "hint"), ul);
  if (a.url) { const acts = el("div", undefined, "inc-bar"); acts.append(incLink("Open", a.url)); x.append(acts); }
  return x;
}
async function dosTick(key, yes) {
  try { await post(incUrl("/done"), { key, done: yes }); await dosFresh(); return true; } catch (e) { await question({ title: "Not saved", text: e.message, ok: "OK" }); return false; }
}

// ---------- what to do next: a few steps with buttons (private/todo.py), not one for each finding
const DOS_DO = {  // the buttons of each step
  emails: () => [incSmall("Ask what leaked", dosAskLeaks)],
  passwords: (x) => {
    const key = incLink("Buy a 2FAK security key", SEC_KEY), mine = x.rows.some(([name]) => name === "From your vault");
    key.title = "Opens store.muru.global in a new tab. 2FAK is made by MURU GLOBAL, the maker of Incognito";
    return [key, mine ? incSmall("See leaked passwords", () => incOpen("passwords")) : incSmall("See the leaks", () => incOpen("breaches"))];
  },
  brokers: () => [incSmall(incYou("Start removal requests"), () => ltrAll(dos.d.brokers.filter((b) => b.status === "found"))), incSmall("See data brokers", () => vwTo("tools", "inc-brokers"))],
  newsletters: () => [incSmall("Open Newsletters", () => vwTo("scan", "inc-subs"))],
  requests: () => [incSmall("Open Removal requests", () => vwTo("dashboard", "inc-removals"))],
  old: (x) => [...(x.rows.some(([name]) => name === "Old accounts") ? [incSmall("See old accounts", dosOld)] : []), ...(x.rows.some(([name]) => name === "Unwanted pages") ? [incSmall("See unwanted pages", dosUnwanted)] : []), ...(x.rows.some(([name]) => name === "Old pages") ? [incSmall("See the pages", () => incOpen("mentions"))] : []),
    ...(incPerson || x.rows.every(([name]) => name === "Old pages") ? [] : [incSmall("Use your assistant (MCP)", dosAssist)])],
};
function dosTodo(d) {
  const open = d.todo.filter((x) => !x.done), did = d.todo.filter((x) => x.done), out = [];
  if (!open.length) out.push(el("p", d.report.findings.length || did.length ? "Nothing to do right now." : "Nothing to do yet. Say Correct or False next to each finding first, under New Scan or on the map."));
  for (const x of open) {
    const box = el("div", undefined, "rep-do"), bar = el("div", undefined, "inc-bar"), few = 8;
    box.append(el("h4", incYou(x.title)), el("p", incYou(x.text), "hint"));
    for (const [name, about, url] of x.rows) {
      const row = el("div", undefined, "item inc-row"), t = el("span", incYou(name)), s = el("small", about.slice(0, few).join("; "));
      if (about.length > few) s.append(" ", btn(`and ${incNum(about.length - few)} more`, () => { s.textContent = about.join("; "); }, "link"));
      t.append(s); row.append(t); if (url) row.append(incLink("Open " + name, url)); box.append(row);
    }
    bar.append(...DOS_DO[x.key](x)); bar.firstChild.classList.add("main");
    if (x.key === "emails" || x.key === "passwords") { const b = incSmall("I did this", async () => { b.disabled = true; if (!await dosTick(x.key, true)) b.disabled = false; }); b.title = "Comes back when a new leak is found"; bar.append(b); }
    box.append(bar); out.push(box);
  }
  for (const x of did) {
    const row = el("div", undefined, "item inc-row"), t = el("span", "✓ " + incYou(x.title)), b = incSmall("Undo", async () => { b.disabled = true; if (!await dosTick(x.key, false)) b.disabled = false; });
    t.append(el("small", "Done " + dosDay(x.done))); row.append(t, b); out.push(row);
  }
  return out;
}
function dosAskLeaks() {  // the companies that lost the emails, each with its letter
  return openForm("Ask what leaked", "Done", (box) => {
    const all = dos.d.report.findings.filter((f) => f.kind === "leak"), firms = all.filter((f) => ltrLeak(f.title, f.host).length), rest = all.filter((f) => !firms.includes(f));
    box.append(el("p", "A company has to tell you what it lost about you. The letter is ready: read it and send it from your own mail.", "hint"));
    for (const f of firms) {
      const row = el("div", undefined, "item inc-row"), t = el("span", f.title), asked = dos.d.asks.find((b) => b.leak === f.title && b.status === "asked");
      t.append(el("small", [f.date.slice(0, 4), f.sub].filter(Boolean).join(" · "))); row.append(t);
      if (asked) row.append(el("span", "Asked " + dosDay(asked.letters[0]?.time || asked.time), "hint"));
      else { const b = incSmall("Write the letter", async () => { $("form").close(); await ltrWrite("access", null, { leak: f.title }); dosAskLeaks(); }); b.setAttribute("aria-label", "Write the letter to " + f.title); row.append(b); }
      box.append(row);
    }
    if (rest.length) box.append(el("p", `No company to ask: ${rest.map((f) => f.title).join("; ")}.`, "hint"));
    return () => null;
  }, async () => true);
}
function dosOld() {  // the platforms, with only the old accounts, all in sight
  dosPlatforms(); dos.sure = false; dos.only = new Set(["old"]); dos.by = { users: "", emails: "" }; dos.find = "";
  dos.d.platforms.types.forEach((k) => dos.types.add(k.name)); dosDraw(); scrollTo(0, 0);
}
function dosUnwanted() {  // the pages, with only the unwanted ones, all in sight
  dos.view = "pages"; Object.assign(dos.pages, dosClean(), { only: new Set(["unwanted"]), types: new Set(dos.d.pages.types.map((k) => k.name)) });
  dosDraw(); go("dossier"); scrollTo(0, 0);
}
async function dosAssist() {  // where it says what to tell an assistant, and where your own Claude can start
  await vwTo("tools", "inc-letters");
  const help = document.querySelector("#inc-letters .ltr-help"); if (help) help.open = true;
}
function dosLeft(k, d) {  // findings of one check that are not looked at
  const m = d.marks, items = incSince(d)[k]?.items || [], n = (rows) => rows.filter((x) => !m[x]).length;
  if (k === "passwords") return n(items.filter((x) => d.leaked[x.where]).map((x) => "password/" + x.where));
  if (k === "breaches") return n([...new Set(items.flatMap((x) => x.breaches.map((b) => "leak/" + b.name)))]);
  if (k === "stealers") return n(items.flatMap((x) => x.computers.map((c) => incComputer(x.email, c))));
  if (k === "copies") return 0;
  if (k === "google") return n(items.filter((x) => x.found).map((x) => "google/" + x.email));
  if (k === "accounts") return n(items.flatMap((x) => x.accounts.filter((a) => a.found === true).map((a) => "account/" + a.url)));
  if (k === "usernames") return n([...new Set(items.flatMap((x) => x.sites.filter((s) => s.found === true).map((s) => "account/" + s.url)))]);
  return n([...new Set(items.flatMap((x) => x.results.filter((y) => y.on === "yes" && !y.gone).map((y) => y.url)))]);
}

// ---------- more details about the person, in Incognito's settings
function dosDetails(box, v, name, changed) {  // the fields of More details, for you or the family member of this name; returns a function that reads them
  const lines = (t) => t.split("\n").map((x) => x.trim()).filter(Boolean), bad = el("p", undefined, "error");
  bad.setAttribute("role", "status");
  box.append(el("p", `More about ${name || "you"}, only for Incognito. Leave out what you do not want to keep here. They are saved on this computer, but not encrypted like the password vault.`, "hint"));
  const f = fields(box, [["born", "Date of birth", { type: "date", note: "Looked for on the pages found. Never sent to a search engine." }],
    ["birthplace", "Place of birth", { max: 60, note: "Counts as a word about the person, so it is sent to the search engines with the name." }],
    ["nationality", "Nationality", { max: 60, note: "Only for the report." }],
    ["national_id", "National ID number", { max: 30, note: "Looked for on the pages found. Never sent to a search engine." }],
    ["domains", "Domains", { rows: 3, max: 2000, hint: "One per line, such as example.ee", note: "Searched for on other websites." }],
    ["macs", "MAC addresses of devices", { rows: 3, max: 2000, hint: "One per line, such as 0A:1B:2C:3D:4E:5F", note: "Looked for on the pages found. Never sent to a search engine." }],
    ["plates", "Car number plates", { rows: 2, max: 200, hint: "One per line, such as 123 ABC", note: "Searched for on the web, so the search engines see them." }]],
  { ...v, domains: v.domains.join("\n"), macs: v.macs.join("\n"), plates: v.plates.join("\n") }, changed);
  const car = el("p", "What anyone can see about a car by its number: ", "hint"); car.append(incLink("Official vehicle check", "https://eteenindus.mnt.ee/public/soidukTaustakontroll.jsf")); box.append(car);
  let photo = v.photo;
  const row = el("div", undefined, "dos-photo"), file = el("input"), face = el("img");
  file.type = "file"; file.accept = "image/jpeg,image/png,image/webp"; file.setAttribute("aria-label", "Personal photo"); face.alt = "Photo";
  const drop = incSmall("Remove photo", () => { photo = ""; file.value = ""; see(); changed(); });
  const see = () => { face.hidden = drop.hidden = !photo; if (photo) face.src = photo; };
  file.onchange = async () => {  // made small here: a square of 320 dots
    bad.textContent = "";
    if (!file.files[0]) return;
    try {
      const b = await createImageBitmap(file.files[0]), s = Math.min(b.width, b.height), c = el("canvas");
      c.width = c.height = 320;
      const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, 320, 320);
      x.drawImage(b, (b.width - s) / 2, (b.height - s) / 3, s, s, 0, 0, 320, 320);
      photo = c.toDataURL("image/jpeg", 0.88); see(); changed();
    } catch { bad.textContent = "That picture could not be read. Choose a JPG, PNG or WebP photo."; }
  };
  row.append(face, file, drop); see();
  box.append(el("h3", "Personal photo"), el("p", "For the dossier and the report. It is not sent anywhere.", "hint"), row, bad);
  return () => { const w = f(); return { ...w, domains: lines(w.domains), macs: lines(w.macs), plates: lines(w.plates), photo }; };
}
