"use strict";
// First-run Quick Setup and a guided tour: on the first visit (once), the user fills in the few fields a quick scan needs, the
// scan starts, and a spotlight walks them around the page while it runs. Loaded last, so every helper it uses already exists.
// It can be opened again from the "?" button in the header. Names start with tour.
const TOUR_KEY = "incognito.tour.v1";
const tour = { on: false, step: 0, sel: "", el: null, timer: 0 };

const tourSeen = () => { try { return !!localStorage.getItem(TOUR_KEY); } catch { return false; } };
const tourMark = () => { try { localStorage.setItem(TOUR_KEY, "done"); } catch { /* a tour, not vital */ } };
const tourLines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean);

// the places the spotlight stops at, in order. Each: a selector, a title and a line. `scan` steps need the New Scan page.
const TOUR_STEPS = [
  { sel: ".inc-live", title: "Your scan runs here", text: "The live view: a radar with a dot for each check (blue working, green done, red skipped), the newest finding, a log, and a bar showing how far each check is." },
  { sel: '[data-view="scan"] .inc-tiles', title: "The headline numbers", text: "Leaked passwords, infected computers, accounts found and more. Each tile has a small graph of how it changed since the last scan. Click a tile to jump to its results." },
  { sel: '[data-view="scan"] .fold', title: "Review every result", text: "Findings are grouped in cards below. Each has Correct and False, and accounts and pages also have Removed. What you mark builds the dossier and the report." },
  { sel: "#inc-mailbox", title: "Find forgotten accounts", text: "Upload a copy of your mailbox and Incognito lists every site that ever wrote to you \u2014 old accounts you had long forgotten. Nothing leaves this computer." },
  { sel: 'nav [data-tab="tools"]', title: "Extra tools", text: "Your home network and devices, your business domains, 30 or more data brokers, and ready-made removal letters to send yourself." },
  { sel: 'nav [data-tab="dossier"]', title: "The dossier", text: "A map of everything tied to you, the platforms you are on, the pages that mention you, a printable report of what to do \u2014 most urgent first \u2014 and recommendations for staying private." },
  { sel: 'nav [data-tab="settings"]', title: "Settings", text: "Add more details, a password vault, family members you also check for, and choose which tools and searches each scan uses." },
  { sel: "#bell-root", title: "The bell", text: "Reminders live here: letters with no answer yet, removed pages that came back, and news from your home-network check." },
];

// ---------- the overlay: one backdrop that holds either a centered card, or a spotlight with a tooltip
function tourLayer() {
  let L = $("tour");
  if (L) return L;
  L = el("div"); L.id = "tour"; L.hidden = true;
  L.addEventListener("keydown", (e) => { if (e.key === "Escape") tourEnd(); });
  document.body.append(L);
  return L;
}
function tourClose() {
  clearInterval(tour.timer); tour.timer = 0; tour.on = false;
  const L = $("tour"); if (L) { L.hidden = true; L.replaceChildren(); L.className = ""; }
  removeEventListener("resize", tourPlace, true); removeEventListener("scroll", tourPlace, true);
}
function tourEnd() { tourMark(); tourClose(); }

// ---------- step 1: welcome, then the few fields a quick scan needs
function tourStart() {
  tour.on = true;
  get("/api/me").then((m) => tourWelcome(m), () => tourWelcome({ name: "", email: "", other_emails: [], usernames: [] }));
}
function tourWelcome(m) {
  const L = tourLayer(); L.className = "tour-dim"; L.hidden = false;
  const card = el("div", undefined, "tour-card"), acts = el("div", undefined, "tour-acts");
  card.append(el("h2", "Welcome to Incognito"),
    el("p", "Incognito shows where your details appear online \u2014 leaks, accounts, pages that mention you, data brokers and more \u2014 and helps you get them removed. Everything stays on this computer.", "hint"),
    el("p", "Let\u2019s fill in a few things and start your first quick scan. It takes about two minutes, and you can watch it work.", "hint"));
  acts.append(btn("Skip for now", tourEnd), btn("Get started", () => tourSetup(m), "main"));
  card.append(acts); L.replaceChildren(card);
  card.querySelector("button.main").focus();
}
function tourField(label, hint, value, rows) {
  const wrap = el("label", undefined, "tour-field"), i = el(rows ? "textarea" : "input");
  wrap.append(el("span", label)); if (rows) i.rows = rows; else i.type = "text";
  i.value = value || ""; i.autocomplete = "off"; i.maxLength = rows ? 6000 : 300; if (hint) i.placeholder = hint;
  wrap.append(i); wrap.field = i;
  return wrap;
}
function tourSetup(m) {
  const L = tourLayer(); L.className = "tour-dim"; L.hidden = false;
  const card = el("form", undefined, "tour-card"), msg = el("p", undefined, "error"), acts = el("div", undefined, "tour-acts");
  msg.setAttribute("role", "alert"); msg.hidden = true;
  const name = tourField("Your full name", "First and last name", m.name),
    emails = tourField("Your email addresses", "One per line", [m.email, ...(m.other_emails || [])].filter(Boolean).join("\n"), 3),
    users = tourField("Your usernames", "One per line: names you use on websites and apps", (m.usernames || []).join("\n"), 3);
  card.append(el("h2", "Quick setup"),
    el("p", "These are what a quick scan looks for. All are optional, but add at least one email or username so there is something to find. You can add passwords, phone numbers and more later in Settings.", "hint"),
    name, emails, users, msg);
  acts.append(btn("Back", () => tourWelcome(readBack())), btn("Start quick scan", undefined, "main"));
  acts.lastChild.type = "submit"; card.append(acts);
  function readBack() { return { name: name.field.value.trim(), email: tourLines(emails.field.value)[0] || "", other_emails: tourLines(emails.field.value).slice(1), usernames: tourLines(users.field.value) }; }
  card.onsubmit = async (ev) => {
    ev.preventDefault();
    const v = readBack(), mail = tourLines(emails.field.value), user = tourLines(users.field.value);
    if (!mail.length && !user.length) { msg.hidden = false; msg.textContent = "Add at least one email or username so the scan has something to look for."; return; }
    acts.lastChild.disabled = true; acts.lastChild.textContent = "Starting\u2026";
    try {
      await post("/api/me", { name: v.name, email: v.email, other_emails: v.other_emails, usernames: v.usernames });
      await showIncognito();
      try { const g = await post("/api/incognito/run", { parts: [], people: [incPerson], depth: "quick" }); if (tab !== "scan") go("scan"); incStarted(g); }
      catch { /* no targets or a scan already running: the tour still shows the page */ }
      tourSpotFrom(0);
    } catch (e) { acts.lastChild.disabled = false; acts.lastChild.textContent = "Start quick scan"; msg.hidden = false; msg.textContent = e.message; }
  };
  L.replaceChildren(card); name.field.focus();
}

// ---------- step 2: the spotlight tour of the page
function tourResolve(sel) { return document.querySelector(sel); }
function tourSpotFrom(i) {
  const L = tourLayer(); L.className = "tour-spot-on"; L.hidden = false;
  L.replaceChildren();
  tour.spot = el("div", undefined, "tour-spot"); tour.pop = el("div", undefined, "tour-pop");
  L.append(tour.spot, tour.pop);
  addEventListener("resize", tourPlace, true); addEventListener("scroll", tourPlace, true);
  clearInterval(tour.timer); tour.timer = setInterval(tourPlace, 250);  // the live view keeps growing, so keep the spot glued
  tourSpot(i);
}
function tourSpot(i) {
  // skip steps whose target is not on the page (e.g. no mailbox panel), end if none are left
  let n = i;
  while (n < TOUR_STEPS.length && !tourResolve(TOUR_STEPS[n].sel)) n++;
  if (n >= TOUR_STEPS.length) return tourFinish();
  tour.step = n; tour.sel = TOUR_STEPS[n].sel; tour.el = tourResolve(tour.sel);
  const s = TOUR_STEPS[n], pop = tour.pop;
  pop.replaceChildren();
  const bar = el("div", undefined, "tour-bar"), acts = el("div", undefined, "tour-acts");
  bar.append(el("span", `${n + 1} of ${TOUR_STEPS.length}`, "tour-count"), btn("Skip tour", tourEnd, "tour-skip"));
  const back = btn("Back", () => tourSpot(prevStep(n)));
  back.disabled = n === 0 || prevStep(n) < 0;
  acts.append(back, btn(n === TOUR_STEPS.length - 1 ? "Finish" : "Next", () => (n === TOUR_STEPS.length - 1 ? tourFinish() : tourSpot(nextStep(n))), "main"));
  pop.append(bar, el("h3", s.title), el("p", s.text, "hint"), acts);
  tour.el.scrollIntoView({ block: "center", behavior: "smooth" });
  tourPlace(); setTimeout(tourPlace, 360);
}
function nextStep(i) { let n = i + 1; while (n < TOUR_STEPS.length && !tourResolve(TOUR_STEPS[n].sel)) n++; return n; }
function prevStep(i) { let n = i - 1; while (n >= 0 && !tourResolve(TOUR_STEPS[n].sel)) n--; return n; }
function tourPlace() {
  if (!tour.pop) return;
  if (!tour.el || !tour.el.isConnected) { tour.el = tourResolve(tour.sel); if (!tour.el) return; }
  const t = tour.el.getBoundingClientRect(), pad = 6, vw = innerWidth, vh = innerHeight;
  Object.assign(tour.spot.style, { left: `${t.left - pad}px`, top: `${t.top - pad}px`, width: `${t.width + pad * 2}px`, height: `${t.height + pad * 2}px` });
  const pw = tour.pop.offsetWidth || 340, ph = tour.pop.offsetHeight || 170;
  let top = t.bottom + 14;
  if (top + ph > vh - 12) { const above = t.top - 14 - ph; top = above >= 12 ? above : Math.max(12, vh - ph - 12); }
  const left = Math.min(vw - pw - 12, Math.max(12, t.left + t.width / 2 - pw / 2));
  Object.assign(tour.pop.style, { left: `${left}px`, top: `${Math.max(12, top)}px` });
}
function tourFinish() {
  tourMark();
  const L = tourLayer(); L.className = "tour-dim"; L.hidden = false; L.replaceChildren();
  clearInterval(tour.timer); removeEventListener("resize", tourPlace, true); removeEventListener("scroll", tourPlace, true);
  const card = el("div", undefined, "tour-card"), acts = el("div", undefined, "tour-acts");
  card.append(el("h2", "You\u2019re all set"),
    el("p", "Your scan keeps running \u2014 results fill in below as they are confirmed. Mark each finding Correct or False to build your dossier and report.", "hint"),
    el("p", "Open this tour again any time from the \u2018?\u2019 in the top bar.", "hint"));
  acts.append(btn("Done", tourClose, "main")); card.append(acts);
  L.replaceChildren(card); card.querySelector("button").focus();
}

// ---------- the "?" button in the header, and the first-run trigger
function tourHelpButton() {
  if ($("tour-help")) return;
  const b = btn("?", tourStart, "cog tour-help");
  b.id = "tour-help"; b.setAttribute("aria-label", "Guided tour"); b.title = "Guided tour";
  const lock = $("lock"); lock ? lock.before(b) : $("nav")?.append(b);
}
function tourMaybeStart() {  // called after sign-in; shows once per browser
  tourHelpButton();
  if (!tourSeen()) setTimeout(tourStart, 500);
}
window.tourStart = tourStart;
window.tourMaybeStart = tourMaybeStart;
