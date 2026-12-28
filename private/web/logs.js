"use strict";
// Settings, System and Requests: what the programs did and what went over the internet, for finding out what went wrong.
// The details of you are taken out before anything is written down (private/log.py). Names start with lgs.
const LGS = {
  system: { title: "System", hint: "Scans, programs and problems on this computer.", none: "Nothing noted yet. Start a scan, then look here." },
  requests: { title: "Requests", hint: "Every request the online helper made, and how the website answered. What an answer said is not kept.", none: "No requests noted yet. Start a scan, then look here." },
};
const lgs = {};  // {system: {problems, find, most, seen}}

function lgsPanel(what) {
  const p = el("div", undefined, "panel lgs"), o = LGS[what], s = lgs[what] = { problems: false, find: "", most: 200, seen: "" };
  p.dataset.part = what;
  const find = el("input", undefined, "nws-find"), bad = btn("Problems only", () => { s.problems = !s.problems; bad.setAttribute("aria-pressed", String(s.problems)); lgsLoad(what); }, "chip");
  const msg = el("span", undefined, "hint"), bar = el("div", undefined, "inc-bar dos-tools"), acts = el("div", undefined, "inc-bar");
  find.type = "search"; find.placeholder = "Search"; find.maxLength = 100; find.setAttribute("aria-label", "Search the log"); bad.setAttribute("aria-pressed", "false"); msg.setAttribute("role", "status");
  let wait; find.oninput = () => { clearTimeout(wait); wait = setTimeout(() => { s.find = find.value; lgsLoad(what); }, 250); };
  const save = btn("Export", async () => {
    save.disabled = true; msg.className = "hint"; msg.textContent = "Making it…";
    try {
      const { name, text } = await get(`/api/log/${what}/export`), u = URL.createObjectURL(new Blob([text], { type: "text/plain" })), a = el("a");
      a.href = u; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(u), 120000);
      msg.textContent = "Saved to your downloads.";
    } catch (e) { msg.className = "error"; msg.textContent = e.message; }
    save.disabled = false;
  }, "main");
  acts.append(save, btn("Clear", async () => {
    if (!(await question({ title: `Clear the ${o.title} log?`, text: "This cannot be undone. Your results stay.", ok: "Clear", danger: true }))) return;
    try { await post("/api/log/clear", { what }); msg.textContent = ""; s.seen = ""; await lgsLoad(what); } catch (e) { msg.className = "error"; msg.textContent = e.message; }
  }), msg);
  bar.append(find, bad);
  const keep = el("p", "Your names, emails, phone numbers, usernames and address are replaced, for example by [email 1]. An export has no passwords or keys in it. It does name the websites where something was found, so read it before you send it to somebody.", "hint");
  p.append(el("h2", o.title), el("p", o.hint + (what === "requests" ? " Programs such as Sherlock make their own requests: they are in System, as one line per program." : ""), "hint"), keep);
  if (what === "system") p.append(el("div", undefined, "lgs-now"));
  p.append(bar, el("p", undefined, "hint lgs-sum"), skBox("lgs-rows", skWait(skRows(8))), acts);
  return p;
}

const lgsBox = (what) => $("settings").querySelector(`[data-part="${what}"]`);
const lgsTime = (t) => { const d = new Date(t * 1000), day = d.toLocaleDateString("en-GB"); return (day === new Date().toLocaleDateString("en-GB") ? "" : day.slice(0, 5) + " ") + d.toLocaleTimeString("en-GB"); };
const lgsSize = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + " MB" : n >= 1000 ? Math.round(n / 1000) + " kB" : n ? n + " bytes" : "");
const lgsTook = (ms) => (ms >= 10000 ? Math.round(ms / 1000) + " s" : ms >= 1000 ? (ms / 1000).toFixed(1) + " s" : ms + " ms");

async function lgsLoad(what) {
  const box = lgsBox(what), s = lgs[what]; if (!box) return;
  const turn = s.turn = (s.turn || 0) + 1, sum = box.querySelector(".lgs-sum");
  let d;
  s.busy = true;
  try { d = await get("/api/log/" + what, { problems: s.problems, find: s.find, most: s.most }); }
  catch (e) { sum.className = "error lgs-sum"; sum.textContent = e.message; box.querySelector(".lgs-rows > .wait")?.remove(); return; }
  finally { if (turn === s.turn) s.busy = false; }
  if (turn !== s.turn || !box.isConnected) return;  // a newer search is on its way
  sum.className = "hint lgs-sum";
  sum.textContent = d.total ? `${incNum(d.total)} ${d.total === 1 ? "line" : "lines"} from the last ${d.days} days, ${incNum(d.problems)} with a problem.` + (d.found < d.total ? ` ${incNum(d.found)} fit.` : "") : LGS[what].none;
  if (what === "system") lgsNow(box.querySelector(".lgs-now"), d);
  const seen = JSON.stringify([s.problems, s.find, s.most, d.found, d.rows[0] || 0]);
  if (seen === s.seen) return;  // nothing new: what you are reading or marking stays as it is
  s.seen = seen;
  const rows = box.querySelector(".lgs-rows");
  rows.replaceChildren(...d.rows.map((x) => lgsRow(what, x)));
  if (d.found > d.rows.length) rows.append(btn("Show more", () => { s.most += 500; lgsLoad(what); }, "small"));
}
function lgsNow(box, d) {  // which programs run and which are there
  const line = (name, on, yes, no) => { const x = el("span", undefined, "lgs-is"); x.append(el("i", undefined, "dot " + (on ? "good" : "off")), name + " ", el("small", on ? yes : no)); return x; };
  const a = el("div"), b = el("div"), have = Object.entries(d.programs);
  a.append(...d.services.map((x) => line(x.name, x.on, x.since ? `running since ${lgsTime(x.since)}` : "running", "not running")));
  if (have.length) b.append(...have.map(([n, on]) => line(n, on, "installed", "not installed")));
  box.replaceChildren(el("p", "Incognito " + d.version, "hint"), a, b);
}
function lgsRow(what, x) {
  const row = el("div", undefined, "lgs-row" + (x.bad ? " bad" : "")), main = el("div");
  row.append(el("time", lgsTime(x.t)));
  if (what === "system") { row.append(el("span", x.bad ? "problem" : x.kind, "lgs-tag")); main.append(el("span", x.text)); }
  else {
    row.append(el("span", x.status ? String(x.status) : "no answer", "lgs-tag"));
    main.append(el("span", `${x.method} ${x.url}`), el("small", [x.check, x.type, lgsSize(x.size), lgsTook(x.ms), x.to && "sent on to " + x.to, x.wait && `asks to wait ${x.wait}`, x.error].filter(Boolean).join(" · ")));
  }
  row.append(main);
  return row;
}
setInterval(() => { if (tab === "settings" && lgs[setShown] && !lgs[setShown].busy && !document.hidden) lgsLoad(setShown); }, 5000);  // new lines appear by themselves while you look. A slow answer is waited for: it is slow when the helper is off
