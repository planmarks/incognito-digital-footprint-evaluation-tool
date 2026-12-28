"use strict";
// Forms, and the Settings page: your details and companies, the password vault and notifications. Loaded after space.js.
let setDirty = false, dateNo = 0;
function clearSettings() {
  setDirty = vaultDirty = false;
  $("settings").textContent = ""; $("form-body").textContent = "";
}

// a set of labelled fields; returns a function that reads them
function fields(box, list, data = {}, onChange) {
  const grid = el("div", undefined, "grid"), got = {};
  for (const [key, label, o = {}] of list) {
    const cell = el("div", undefined, o.wide ? "wide" : ""), id = "f" + ++dateNo;
    const i = el(o.options ? "select" : o.rows ? "textarea" : "input");
    i.id = id;
    if (o.rows) i.rows = o.rows; else if (!o.options) i.type = o.type || "text";
    if (o.type === "number-text") { i.type = "text"; i.inputMode = "decimal"; }
    if (!o.options && o.type !== "date" && o.type !== "checkbox") { i.maxLength = o.max || 300; i.placeholder = o.hint || ""; i.autocomplete = "off"; }
    for (const [v, t] of o.options || []) { const x = el("option", t); x.value = v; i.append(x); }
    if (o.type === "checkbox") {
      i.checked = !!data[key];
      const l = el("label", undefined, "check");
      l.append(i, " " + label); cell.append(l);
    } else {
      const l = el("label", label);
      l.htmlFor = id; i.value = data[key] ?? o.value ?? "";
      cell.append(l, i);
    }
    if (o.required) i.required = true;
    if (o.note) cell.append(el("p", o.note, "hint"));
    i.oninput = () => onChange?.();
    got[key] = i;
    grid.append(cell);
  }
  box.append(grid);
  const read = () => Object.fromEntries(Object.entries(got).map(([k, i]) => [k, i.type === "checkbox" ? i.checked : i.value.trim()]));
  read.inputs = got;
  return read;
}

// a window with fields. save() may throw; the window then stays open
let formDirty = false;
function openForm(title, ok, build, save, danger) {
  $("form-title").textContent = title; $("form-ok").textContent = ok; $("form-ok").className = danger ? "danger" : "main"; $("form-msg").textContent = ""; $("form-body").textContent = "";
  formDirty = false;
  const read = build($("form-body"), () => { formDirty = true; });
  return new Promise((done) => {
    let result = null;
    $("form-form").onsubmit = async (ev) => {
      ev.preventDefault();
      $("form-ok").disabled = true;
      $("form-msg").textContent = ""; $("form-msg").className = "error";
      try { result = await save(read); formDirty = false; $("form").close(); }
      catch (e) { $("form-msg").textContent = e.message; }
      $("form-ok").disabled = false;
    };
    $("form").onclose = () => { if ($("form").open) return; $("form-body").textContent = ""; done(result); };
    $("form").showModal();
  });
}
function newPassword(box, label) {  // two fields; returns a function that gives the password, or says what is wrong
  const read = fields(box, [["a", label, { type: "password", max: 500, required: true, note: "At least 10 characters." }], ["b", "The same password again", { type: "password", max: 500, required: true }]]), { a, b } = read.inputs;
  a.autocomplete = b.autocomplete = "new-password";
  return () => {
    if (a.value.length < 10) throw new Error("Use at least 10 characters.");
    if (a.value !== b.value) throw new Error("The two passwords are not the same.");
    return a.value;
  };
}
async function closeForm() {
  if (formDirty && !(await question({ title: "Close without saving?", text: "What you typed will be lost.", ok: "Close", danger: true }))) return;
  formDirty = false;
  $("form").close();
}
$("form-close").onclick = closeForm;
$("form").addEventListener("cancel", (ev) => { if (formDirty) { ev.preventDefault(); closeForm(); } });
window.addEventListener("beforeunload", (ev) => { if (setDirty || vaultDirty || formDirty) ev.preventDefault(); });

// ---------- settings

const SETS = { about: "About me", vault: "Password vault", family: "Family", checks: "Scans", tell: "Notifications", assistant: "Assistant", system: "System", requests: "Requests" };
const SET_IN = { details: "about", firms: "about", google: "checks" };  // sections of a part, which can be gone to
let setTurn = 0, setShown = "about", setTo = "";  // one part of the settings shows at a time; what is typed in the others stays
async function showSettings() {
  if (setDirty || vaultDirty) { showSet(setShown); setJump(); return; }  // typed but not saved: keep it on the screen
  const box = $("settings"), bar = el("div", undefined, "seg"), turn = ++setTurn;
  bar.setAttribute("role", "tablist"); bar.setAttribute("aria-label", "Settings");
  for (const [k, name] of Object.entries(SETS)) { const t = btn(name, () => { setTo = ""; showSet(k); }); t.dataset.set = k; t.setAttribute("role", "tab"); bar.append(t); }
  // one part at a time from the start: the others are hidden, and what is still loading says so
  const later = (parts) => { const p = el("div", undefined, "panel"); p.dataset.part = parts; p.append(skWait(skForm(parts.length > 9 ? 5 : 3))); return p; };
  const lateSets = () => ["family", "checks"].map((k) => { const p = later(k); p.dataset.mine = "1"; return p; });
  box.replaceChildren(bar, later("about vault tell assistant system requests"), ...lateSets()); showSet(setShown);
  try {
    const [m, n, a, more] = await Promise.all([get("/api/me"), get("/api/notify/settings"), get("/api/assistant/settings"), get("/api/incognito/details")]);
    if (turn !== setTurn) return;  // opened again meanwhile
    const vault = vaultPanel(); vault.dataset.part = "vault";
    box.replaceChildren(bar, personal(m, more), vault, telling(n), astPanel(a), lgsPanel("system"), lgsPanel("requests"), ...lateSets()); showSet(setShown); setJump();
    await showScanSets();
  } catch (e) { box.querySelectorAll("[data-part] > .wait").forEach((x) => { x.className = "error"; x.textContent = e.message; }); }
}
async function showScanSets() {  // the parts that come from Incognito: the family and how scans are done
  const d = await get(incUrl("")), box = $("settings"), first = incPerson ? incFirst() : "";
  dos.d = d; incFamily = d.family; incSocial = d.social_names;
  box.querySelectorAll("[data-mine]").forEach((x) => x.remove());
  for (const [k, title, body] of [["family", "Family", incFamilyTab()], ["checks", first ? "Scans for " + first : "Scans", incSettingsTab(d)]]) {
    const p = el("div", undefined, "panel"); p.dataset.part = k; p.dataset.mine = "1"; p.append(el("h2", title), body); box.append(p);
  }
  showSet(setShown); setJump();
}
function openSettings(k) { setShown = SET_IN[k] || k; setTo = SET_IN[k] ? k : ""; go("settings"); }
function setJump() {  // to the section that was asked for
  const s = setTo && $("settings").querySelector(`[data-section="${setTo}"]`);
  if (s) { setTo = ""; s.scrollIntoView({ block: "start" }); }
}
const showAgain = () => (tab === "settings" ? showScanSets() : showIncognito());  // after something was saved
function showSet(k) {
  setShown = k;
  for (const t of $("settings").querySelectorAll("[data-set]")) t.setAttribute("aria-selected", t.dataset.set === k);
  for (const e of $("settings").querySelectorAll("[data-part]")) e.hidden = !e.dataset.part.split(" ").includes(k);
  if (LGS[k]) lgsLoad(k);
}

function personal(m, more) {
  const p = el("div"), msg = el("p"), about = el("section", undefined, "panel"), mine = el("section", undefined, "panel"), firms = el("section", undefined, "panel"), cards = el("div"), all = [];  // three sections, one button saves them all
  msg.setAttribute("role", "status");
  p.dataset.part = "about"; mine.dataset.section = "details"; firms.dataset.section = "firms";
  const dirty = () => { setDirty = true; msg.textContent = "Not saved yet."; msg.className = ""; };
  const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean), text = (k) => [k, m[k].join("\n")];
  about.append(el("h2", "About me"), el("p", "What Incognito looks for online. Everything is optional, and stays on this computer until you start a check.", "hint"));
  const read = fields(about, [["name", "Full name", { hint: "First and last name" }], ["email", "Email", { type: "email" }], ["phone", "Phone number", { type: "tel" }], ["address", "Address"]], m, dirty);
  const long = fields(about, [["other_emails", "Other emails", { rows: 3, max: 6000, hint: "One per line" }],
    ["other_phones", "Other phone numbers", { rows: 3, max: 6000, hint: "One per line, such as +372 5123 4567" }],
    ["usernames", "Usernames", { rows: 3, max: 6000, hint: "One per line: names you use on websites and apps" }],
    ["known", "Work, projects and schools", { rows: 3, max: 6000, hint: "One per line", note: "They tell pages about you from pages about others with your name. The first ten are used." }]],
  Object.fromEntries(["other_emails", "other_phones", "usernames", "known"].map(text)), dirty);
  about.append(el("h3", "Social media"), el("p", "Links to your profiles. Leave empty what you do not use.", "hint"));
  const social = fields(about, Object.entries(m.social_names).map(([k, n]) => [k, n, { max: 300, hint: "https://" }]), m.social, dirty);
  const others = fields(about, [["other_links", "Other profiles and links", { rows: 3, wide: true, max: 9000, hint: "One per line" }]], Object.fromEntries([text("other_links")]), dirty);
  mine.append(el("h2", "More details"));
  const details = dosDetails(mine, more, "", dirty);
  const add = (data = {}, fresh) => {
    const card = el("div", undefined, "cardrow"), r = fields(card, [["name", "Company"], ["website", "Website", { hint: "https://" }], ["email", "Email", { type: "email" }],
      ["registration", "Registration nr", { max: 100 }], ["vat", "VAT nr", { max: 100 }], ["phone", "Business phone", { type: "tel", max: 100 }], ["address", "Address"], ["industry", "Industry", { max: 200 }]], data, dirty);
    card.append(btn("Remove", () => { all.splice(all.indexOf(r), 1); card.remove(); dirty(); }));
    all.push(r); cards.append(card);
    if (fresh) r.inputs.name.focus();
  };
  m.companies.forEach((x) => add(x));
  firms.append(el("h2", "Companies"), el("p", "Your own companies. Incognito can show what public lists tell about the domains of their websites and emails.", "hint"), cards, btn("Add a company", () => add({}, true)));
  const tools = el("div", undefined, "tools savebar");
  tools.append(btn("Save", async () => {
    try {
      const v = long(), rows = all.map((r) => r());
      if (rows.some((r) => !r.name && (r.website || r.email))) throw new Error("Write the name of each company.");
      await post("/api/me", { ...read(), ...Object.fromEntries(Object.entries(v).map(([k, x]) => [k, lines(x)])), other_links: lines(others().other_links), social: social(), companies: rows });
      await post("/api/incognito/details", details());
      setDirty = false; msg.textContent = "Saved."; msg.className = "";
    } catch (e) { msg.textContent = e.message; msg.className = "error"; }
  }, "main"), msg);
  p.append(about, mine, firms, tools, wiping());
  return p;
}
function wiping() {  // everything goes, the password stays
  const p = el("section", undefined, "panel");
  p.append(el("h2", "Wipe all data"), el("p", "Deletes everything Incognito saved on this computer, and starts over. Your password for Incognito stays the same.", "hint"), btn("Wipe all data", () => openForm("Wipe all data?", "Delete everything", (box) => {
    box.append(el("p", "Everything is deleted for good: your details, your family, all results and marks, letters and removal requests, the password vault, settings and logs."),
      el("p", "A scan that is running is stopped. An AI assistant has to be connected again, and GHunt signed in to Google again. Websites you wrote to may still answer you by mail.", "hint"));
    return fields(box, [["sure", "Type DELETE to confirm", { max: 10, required: true }]]);
  }, async (read) => {
    if (read().sure.toUpperCase() !== "DELETE") throw new Error("Type DELETE to confirm.");
    await startOver("/api/wipe", { sure: "DELETE" });
  }, true), "danger"));
  return p;
}

function telling(s) {
  const p = el("div", undefined, "panel"), msg = el("p"), save = async () => {
    try { await post("/api/notify/settings", f()); msg.textContent = "Saved."; msg.className = ""; } catch (e) { msg.textContent = e.message; msg.className = "error"; }
  };
  p.dataset.part = "tell"; msg.setAttribute("role", "status");
  p.append(el("h2", "Notifications"), el("p", "The bell shows letters without an answer, removed pages that were found again, news from the check of your home network, and what your AI assistant did.", "hint"));
  const f = fields(p, [["desktop", "On the desktop, also with the browser closed", { options: [["titles", "Show the title"], ["plain", "Show only what kind it is"], ["off", "Do not show"]] }]], s, save);
  p.append(el("p", s.running ? "The desktop notifier is running." : "The desktop notifier is not running. It starts when you sign in to the computer, after the installer has set it up.", "hint"));
  if (!s.running && "Notification" in window && Notification.permission === "default") p.append(btn("Show them as pop-ups of this browser", async (ev) => { const b = ev.currentTarget; await Notification.requestPermission(); b.remove(); }));
  p.append(msg);
  return p;
}

// ---------- password vault: its own password, and it locks by itself
let vaultDirty = false;
function vaultPanel() {
  const p = el("div", undefined, "panel"), body = el("div"), msg = el("p");
  msg.setAttribute("role", "status");
  p.append(el("h2", "Password vault"), el("p", "Your passwords, locked with a vault password of their own. They are never sent anywhere. " +
    "Incognito can check them against leaked passwords: it sends only the first 5 letters of a fingerprint, never the password.", "hint"),
    el("p", "Under “Where”, write what the password is for, with commas between: websites, apps, emails, usernames. For example: shop.ee, Canva, me@mail.com, myname. If one of them was in a leak together with passwords, the password counts as leaked. " +
      "Name the website as well as the email: with an email alone, every leak of that email counts. What you write there is saved with the results, so do not write the password in it.", "hint"), body, msg);
  const say = (t, bad) => { msg.textContent = t; msg.className = bad ? "error" : ""; };
  const pw = (label, auto) => { const i = el("input"); i.type = "password"; i.maxLength = 500; i.autocomplete = auto; i.setAttribute("aria-label", label); i.placeholder = label; return i; };
  const show = async () => {
    body.replaceChildren(skWait(skRows(3))); vaultDirty = false;
    let s;
    try { s = await get("/api/vault"); } catch (e) { body.textContent = ""; say(e.message, true); return; }
    if (!s.exists) return start("Create a vault", "Choose a vault password, at least 10 characters. If you forget it, nobody can open the vault.", "/api/vault/create", true);
    if (!s.open) return start("Unlock", `The vault locks after ${s.idle_minutes} minutes without use, and when you sign out.`, "/api/vault/unlock", false);
    try { open((await get("/api/vault/entries")).entries); } catch { start("Unlock", "", "/api/vault/unlock", false); }
  };
  const start = (ok, hint, path, twice) => {
    const f = el("form", undefined, "tools"), a = pw("Vault password", twice ? "new-password" : "current-password"), b = pw("Vault password again", "new-password");
    f.append(a);
    if (twice) f.append(b);
    f.append(btn(ok, undefined, "main"));
    f.lastChild.type = "submit";
    f.onsubmit = async (ev) => {
      ev.preventDefault();
      if (twice && a.value !== b.value) return say("The two passwords are not the same.", true);
      say("Opening…");
      try { const r = await post(path, { password: a.value }); a.value = b.value = ""; say(""); open(r.entries); } catch (e) { say(e.message, true); }
    };
    if (!twice) f.append(reset());
    body.replaceChildren(el("p", hint, "hint"), f);
    a.focus();
  };
  const reset = () => btn("Reset vault", () => openForm("Reset the password vault?", "Delete and reset", (box) => {  // for a forgotten vault password
    box.append(el("p", "All passwords in the vault are deleted for good. Nobody can bring them back, not even we. You start with an empty vault and a new vault password."),
      el("p", "What the last check said about these passwords is deleted too. Your other results stay.", "hint"));
    return newPassword(box, "New vault password");
  }, async (read) => { const { entries } = await post("/api/vault/reset", { password: read() }); vaultDirty = false; say("The vault is empty and has a new password."); open(entries); }, true));
  const open = (entries) => {
    body.textContent = "";
    const list = el("div"), rows = [], total = el("p", undefined, "vault-total"), names = {};
    let known = { time: 0, leaked: {} }, wait = 0;
    const grade = () => {  // the score of every password: one that is used twice changes both lines
      const used = {}, sum = { all: 0, n: 0, weak: 0, leaked: 0, twice: 0 };
      for (const r of rows) if (r.secret.value) used[" " + r.secret.value] = (used[" " + r.secret.value] || 0) + 1;
      for (const r of rows) {
        r.meter.textContent = r.why.textContent = "";
        if (!r.secret.value) continue;
        const twice = used[" " + r.secret.value], leak = r.secret.value === r.was && r.changed <= known.time ? known.leaked[r.key] : null, s = secPassword(r.secret.value, { where: r.where.value, twice, leak });
        r.meter.append(el("span", `${s.score} ${s.word}`), secBar(s.score, s.tone)); r.meter.title = "Security score of this password, from 0 to 100"; r.why.textContent = s.why;
        sum.all += s.score; sum.n++; sum.weak += s.score < 50 && s.word !== "Leaked"; sum.leaked += s.word === "Leaked"; sum.twice += twice > 1;
      }
      total.textContent = sum.n ? [`Security score of the vault: ${Math.round(sum.all / sum.n)} of 100`, sum.leaked && `${sum.leaked} leaked`, sum.weak && `${sum.weak} weak`, sum.twice && `${sum.twice} used more than once`].filter(Boolean).join(" · ") : "";
    };
    const later = () => { clearTimeout(wait); wait = setTimeout(grade, 150); };
    const add = (e = {}, fresh) => {
      const row = el("div", undefined, "vaultrow"), where = el("input"), secret = pw("Password", "off");
      where.maxLength = 500; where.placeholder = "Where: websites, apps, emails, usernames"; where.title = "Separate them with commas"; where.autocomplete = "off"; where.setAttribute("aria-label", "Where");
      where.value = e.where || ""; secret.value = e.password || "";
      where.oninput = secret.oninput = () => { vaultDirty = true; say("Not saved yet."); later(); };
      const eye = btn("Show", () => { const hid = secret.type === "password"; secret.type = hid ? "text" : "password"; eye.textContent = hid ? "Hide" : "Show"; });
      const r = { where, secret, was: e.password || "", changed: e.changed || 0, key: "", meter: el("span", undefined, "pw-score"), why: el("small", undefined, "pw-why hint") };
      if (e.password) { const w = e.where || `Line ${rows.length + 1}`; names[w] = (names[w] || 0) + 1; r.key = names[w] > 1 ? `${w} (${names[w]})` : w; }  // as the check names them
      row.append(where, secret, r.meter, eye, btn("Remove", () => { rows.splice(rows.indexOf(r), 1); row.remove(); vaultDirty = true; say("Not saved yet."); grade(); }), r.why);
      rows.push(r); list.append(row);
      if (fresh) where.focus();
    };
    entries.forEach((e) => add(e));
    if (!entries.length) add();
    grade();
    get("/api/vault/leaked").then((x) => { known = x; grade(); }, () => {});  // the scores are there without it too
    const tools = el("div", undefined, "tools");
    tools.append(btn("Add a line", () => add({}, true)), btn("Save vault", async () => {
      for (const r of rows) if (r.secret.value !== r.was) { if (r.was) r.changed = Date.now() / 1000; r.was = r.secret.value; }  // a new password: leaks from before it no longer count
      try { const r = await post("/api/vault/save", { entries: rows.map((r) => ({ where: r.where.value, password: r.secret.value, changed: r.changed })) }); vaultDirty = false; say(`Saved ${r.entries.length} ${r.entries.length === 1 ? "password" : "passwords"}.`); grade(); }
      catch (e) { say(e.message, true); }
    }, "main"), btn("Change vault password", async () => {
      await openForm("Change vault password", "Change", (box) => {
        const g = fields(box, [["old", "Old vault password", { type: "password" }], ["new", "New vault password", { type: "password", note: "At least 10 characters." }], ["again", "New password again", { type: "password" }]]);
        for (const i of Object.values(g.inputs)) i.autocomplete = "new-password";
        return g;
      }, async (get) => { const v = get(); if (v.new !== v.again) throw new Error("The two new passwords are not the same."); await post("/api/vault/password", { old: v.old, new: v.new }); });
    }), reset(), btn("Lock", async () => {
      if (vaultDirty && !(await question({ title: "Lock without saving?", text: "Changes since the last save will be lost.", ok: "Lock", danger: true }))) return;
      try { await post("/api/vault/lock", {}); } catch { /* it locks by itself too */ }
      say("Locked."); show();
    }));
    body.append(total, list, tools);
  };
  show();
  return p;
}
