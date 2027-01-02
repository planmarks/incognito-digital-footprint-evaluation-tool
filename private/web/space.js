"use strict";
// Helpers for the page, signing in, and going from one page to another.
const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const btn = (text, fn, cls) => { const b = el("button", text, cls); b.type = "button"; b.onclick = fn; return b; };
let token = "", tab = "dashboard";
try { token = sessionStorage.getItem("space") || ""; } catch { /* stays empty */ }

// ---------- dates: typed and shown as DD/MM/YYYY on every computer. A browser's own date box follows the computer's
// language (MM/DD/YYYY on US English), so each one is turned into a text box with a 📅 button for the browser's calendar.
// Its .value still speaks YYYY-MM-DD, so the code that reads and fills it does not change.
const NATIVE = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
function isoOf(text) {  // "24/12/2026", "24.12.26", "2026-12-24" -> "2026-12-24"; "" if it is not a real day
  const t = String(text).trim();
  let m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/), y, mo, d;
  if (m) [, y, mo, d] = m;
  else if ((m = t.match(/^(\d{1,2})[./ -](\d{1,2})[./ -](\d{2}|\d{4})$/))) { [, d, mo, y] = m; if (y.length === 2) y = "20" + y; }
  else return "";
  const day = new Date(Date.UTC(+y, +mo - 1, +d));
  return day.getUTCFullYear() === +y && day.getUTCMonth() === +mo - 1 && day.getUTCDate() === +d ? `${y}-${mo.padStart(2, "0")}-${d.padStart(2, "0")}` : "";
}
const dmyOf = (iso) => { const m = String(iso || "").match(/^(\d{4})-(\d\d)-(\d\d)$/); return m ? `${m[3]}/${m[2]}/${m[1]}` : ""; };
function dayField(i) {
  if (i.dataset.day) return;
  const start = NATIVE.get.call(i), wrap = el("span", undefined, "day-field"), pick = el("input"), cal = btn("📅", () => {
    NATIVE.set.call(pick, isoOf(NATIVE.get.call(i)));
    try { pick.showPicker(); } catch { pick.focus(); pick.click(); }
  }, "day-cal");
  i.dataset.day = "1";
  i.type = "text"; i.inputMode = "numeric"; i.maxLength = 10; i.autocomplete = "off";
  i.placeholder = "DD/MM/YYYY";
  if (!i.title) i.title = "Day as DD/MM/YYYY, such as 24/12/2026";
  cal.title = "Choose from a calendar"; cal.setAttribute("aria-label", "Choose " + (i.getAttribute("aria-label") || "the day") + " from a calendar");
  pick.type = "date"; pick.tabIndex = -1; pick.setAttribute("aria-hidden", "true"); pick.className = "day-pick";
  const check = () => {
    const t = NATIVE.get.call(i).trim();
    i.setCustomValidity(t && !isoOf(t) ? "Write the day as DD/MM/YYYY, such as 24/12/2026." : "");
  };
  Object.defineProperty(i, "value", {
    configurable: true,
    get() { const t = NATIVE.get.call(i).trim(); return t ? isoOf(t) || t : ""; },  // a wrong day goes on as typed, so it is refused, not lost
    set(v) { NATIVE.set.call(i, dmyOf(v) || String(v ?? "")); check(); },
  });
  pick.onchange = () => {
    NATIVE.set.call(i, dmyOf(NATIVE.get.call(pick))); check();
    i.dispatchEvent(new Event("input", { bubbles: true })); i.dispatchEvent(new Event("change", { bubbles: true }));
  };
  i.addEventListener("input", check);
  i.addEventListener("blur", () => { const iso = isoOf(NATIVE.get.call(i)); if (iso) NATIVE.set.call(i, dmyOf(iso)); check(); });
  i.replaceWith(wrap);
  wrap.append(i, cal, pick);
  i.value = start;
}
new MutationObserver(() => document.querySelectorAll("input[type=date]:not(.day-pick)").forEach(dayField))
  .observe(document.documentElement, { childList: true, subtree: true });

const say = (t, bad) => { $("msg").textContent = t; $("msg").className = bad ? "error" : ""; };

async function call(path, o = {}) {
  let r;
  try { r = await fetch(path, { ...o, headers: { ...(o.headers || {}), Authorization: "Bearer " + token } }); }
  catch { throw new Error("Incognito is not answering."); }
  if (r.ok) return r;
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "/api/login") signedOut();
  throw new Error(typeof d.detail === "string" ? d.detail : "That was not accepted.");
}
const get = async (path, q) => (await call(path + (q ? "?" + new URLSearchParams(q) : ""))).json();
const post = async (path, body) => (await call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })).json();

function setToken(t) {
  token = t;
  try { if (t) sessionStorage.setItem("space", t); else sessionStorage.removeItem("space"); } catch { /* works until the tab closes */ }
}
function signedOut() {
  setToken("");
  for (const d of ["ask", "form"]) if ($(d).open) $(d).close();
  clearSettings(); clearInterval(incTimer); $("incognito").textContent = "";
  window.bellPoll?.();
  $("space").hidden = $("nav").hidden = $("site-footer").hidden = true; $("login").hidden = false; $("pw").focus();
  window.tocBuild?.();
}
$("login-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("login-error").textContent = "";
  try {
    const r = await post("/api/login", { password: $("pw").value });
    $("pw").value = "";
    setToken(r.token); opened();
  } catch (e) { $("login-error").textContent = e.message; }
});
$("reset").onclick = () => openForm("Reset Incognito?", "Delete everything", (box) => {
  box.append(el("p", "Everything Incognito saved on this computer is deleted for good: your details, your family, all results and marks, letters and removal requests, the password vault, settings and logs. Then you start over with a new password."),
    el("p", "You only want a new password and to keep your data? That works too, but not from this page. See “Forgot your password” in Incognito's guide.", "hint"),
    el("p", "A scan that is running is stopped. An AI assistant has to be connected again, and GHunt signed in to Google again. Websites you wrote to may still answer you by mail.", "hint"));
  const word = fields(box, [["sure", "Type RESET to confirm", { max: 10, required: true }]]).inputs.sure, read = newPassword(box, "New password for Incognito");
  return () => { if (word.value.trim().toUpperCase() !== "RESET") throw new Error("Type RESET to confirm."); return read(); };
}, (read) => startOver("/api/reset", { sure: "RESET", password: read() }), true);
async function startOver(path, body) {  // deletes everything, from a window that asked for it
  $("form-msg").className = ""; $("form-msg").textContent = "Deleting… This can take half a minute.";
  let r;
  try { r = await post(path, body); } catch (e) { $("form-msg").className = "error"; throw e; }
  try { localStorage.clear(); sessionStorage.clear(); } catch { /* the tour may not show again */ }
  setToken(r.token);
  if (r.left) await question({ title: "One thing may be left", text: r.left, ok: "OK" });
  setDirty = vaultDirty = formDirty = false; location.replace("/");  // a fresh page: nothing on it still knows what was there
}
$("lock").onclick = async () => { await post("/api/logout", {}).catch(() => {}); signedOut(); };

let offWhere = "the Start menu";
$("power").onclick = async () => {
  const run = await get("/api/incognito/progress").catch(() => ({}));
  if (!await question({ title: "Shut down Incognito?", text: `${run.running ? "A scan is running and will be cut off. " : ""}${setDirty || vaultDirty ? "What you typed in Settings and did not save is lost. " : ""}Checks and notifications stop. Your details stay on this computer. It stays off until you open Incognito in ${offWhere} or restart the computer.`, ok: "Shut down" })) return;
  try { await post("/api/power/off", {}); } catch (e) { await question({ title: "Not shut down", text: e.message, ok: "OK" }); return; }
  signedOut(); $("login").hidden = true; $("off").hidden = false;
  for (let n = setTimeout(() => {}); n > 0; n--) { clearTimeout(n); clearInterval(n); }  // nothing is there to ask any more
};

function opened() {
  get("/api/power").then((p) => { $("power").hidden = !p.can; offWhere = p.where || offWhere; $("off-where").textContent = offWhere; }).catch(() => {});
  $("login").hidden = true; $("space").hidden = $("nav").hidden = $("site-footer").hidden = false;
  window.bellPoll?.();
  if (location.hash.length > 1) window.history.replaceState(null, "", "/");
  if (!window.incArrived?.()) go("dashboard");  // else: search results sent by the bookmark
  window.tourMaybeStart?.();  // first-run Quick Setup and guided tour, once
}

// small question window; answers with text, or null for cancel
function question({ title, text = "", label = "", value = "", ok, options, danger, empty }) {
  $("ask-title").textContent = title; $("ask-text").textContent = text;
  $("ask-label").textContent = label; $("ask-label").hidden = !label;
  $("ask-input").hidden = !label || !!options; $("ask-input").required = !!label && !options && !empty; $("ask-input").value = value;
  $("ask-select").hidden = !options; $("ask-select").textContent = "";
  for (const o of options || []) { const x = el("option", o.label); x.value = o.value; $("ask-select").append(x); }
  if (options) $("ask-select").value = value;
  $("ask-ok").textContent = ok; $("ask-ok").className = danger ? "danger" : "main";
  $("ask").showModal();
  if (label && !options) {
    $("ask-input").focus();
    const dot = value.lastIndexOf(".");
    $("ask-input").setSelectionRange(0, dot > 0 ? dot : value.length);
  }
  return new Promise((done) => {
    let answer = null;
    $("ask-form").onsubmit = (ev) => { ev.preventDefault(); answer = options ? $("ask-select").value : label ? $("ask-input").value.trim() : "yes"; $("ask").close(); };
    $("ask-no").onclick = () => $("ask").close();
    $("ask").onclose = () => done(answer);
  });
}

// ---------- skeletons: grey shapes where something is about to stand. They show only when it takes a moment
const sk = (w, h, cls = "") => { const x = el("span", undefined, "sk " + cls); x.style.width = typeof w === "number" ? w + "px" : w; x.style.height = h + "px"; return x; };
const skBox = (cls, ...inside) => { const x = el("div", undefined, cls); x.append(...inside); return x; };
const skMany = (n, make) => Array.from({ length: n }, (_, i) => make(i));
function skWait(...shapes) {  // a screen reader hears "Loading…" instead of the shapes
  const x = skBox("wait", el("span", "Loading…", "sk-say"), ...shapes);
  x.setAttribute("role", "status"); shapes.forEach((s) => s.setAttribute("aria-hidden", "true"));
  return x;
}
const skRows = (n) => skBox("sk-rows", ...skMany(n, (i) => skBox("sk-row", sk([46, 34, 52, 40, 30][i % 5] + "%", 14), sk(150, 26, "round"))));
const skForm = (n) => skBox("sk-form", sk(190, 24), sk("58%", 13), ...skMany(n, () => skBox("sk-field", sk(120, 13), sk("100%", 44, "field"))));
const skLine = () => skWait(sk(260, 14));  // under the name of a card
const skMap = () => skWait(sk(79, 30, "round sk-fresh"), skBox("sk-pills sk-kinds", ...[84, 82, 122, 106, 146, 90].map((w) => sk(w, 30, "round"))), skBox("dos-grid", skBox("dos-frame sk-map", ...skMany(13, (i) => {  // circles around one in the middle
  const c = sk(i ? 16 : 34, i ? 16 : 34, "dot"), a = i * 2.4, r = i ? 10 + i * 2.4 : 0;
  c.style.left = 50 + r * Math.cos(a) + "%"; c.style.top = 50 + r * Math.sin(a) + "%"; return c;
})), skBox("sk-rows", sk(130, 18), sk("90%", 13), sk("70%", 13), sk("80%", 13))));
function skPage(k) {  // a page of Incognito, about as large as it will be
  const name = { dashboard: "Dashboard", scan: "Scan", tools: "Extra tools", dossier: "Dossier" }[k], pills = { dashboard: [122, 118], scan: [122, 118, 116], tools: [], dossier: [60, 95, 76, 160] }[k];
  const head = vwTitle(name, "\u00a0"), title = head.querySelector(".page-title"), folds = (n) => skMany(n, (i) => skBox("panel sk-fold", sk([210, 150, 180, 240, 130][i % 5], 18), sk([300, 380, 260][i % 3], 13)));
  if (pills.length) title.append(skBox("wait sk-pills", ...pills.map((w) => sk(w, 38, "round")))), title.lastChild.setAttribute("aria-hidden", "true");
  const who = () => skBox("sk-who", skBox("who-card", sk("75%", 22), sk("60%", 16), sk("45%", 16)), skBox("who-counts", ...skMany(4, (i) => sk([130, 165, 120, 150][i], 50, "round"))));
  const tiles = () => skBox("sk-tiles", ...skMany(4, () => skBox("panel sk-tile", sk("55%", 16), sk(80, 54), sk("80%", 13), sk("65%", 13))));
  const live = () => skBox("panel sk-live", sk(170, 22), sk("40%", 14), sk("100%", 8), skRows(4));
  const body = { dashboard: () => [who(), el("hr"), tiles(), tiles()], scan: () => [who(), skBox("sk-pills sk-kinds", ...[80, 88, 112, 112, 134, 97, 77, 112].map((w) => sk(w, 30, "round"))), live(), tiles(), tiles(), ...folds(5)], tools: () => folds(6),
    dossier: () => [skBox("dos", skBox("panel", dos.view === "map" ? skMap() : skRows(8)))] }[k]();
  return [head, skWait(...body)];
}


async function go(k) {  // the four pages of Incognito are drawn together and stay as they are; Settings is its own
  const from = tab;
  tab = k; say("");
  for (const b of document.querySelectorAll("nav [data-tab]")) { if (b.dataset.tab === k) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); }
  $("settings").hidden = k !== "settings"; $("incognito").hidden = k === "settings";
  document.querySelectorAll("#incognito > [data-view]").forEach((x) => { x.hidden = x.dataset.view !== k; });
  if (k !== "settings" && !$("incognito").querySelector("[data-view]")) $("incognito").replaceChildren(...skPage(k));  // also when you go to another page while it loads
  if (from !== k) window.scrollTo(0, 0);
  window.tocBuild?.();  // the list on the left and the room for it come and go with the page, not only once everything has loaded
  if (k === "dossier") window.dosOpen?.();
  try { if (k === "settings") await showSettings(); else if (from === "settings" || incWaiting || !$("incognito").querySelector("[data-view]")) await showIncognito(); } catch (e) { say(e.message, true); }
  window.tocBuild?.();
}
for (const b of document.querySelectorAll("nav [data-tab]")) b.onclick = () => go(b.dataset.tab);
$("brand").onclick = () => { if (!$("space").hidden) go("dashboard"); };

// the other scripts are loaded after this file
window.addEventListener("DOMContentLoaded", () => {
  if (token) get("/api/me").then(opened, signedOut); else signedOut();
});
