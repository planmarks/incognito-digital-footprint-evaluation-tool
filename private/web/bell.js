"use strict";
// ---------- the bell in the header: letters without an answer, things found again, news from the home network check
(() => {
  const root = document.getElementById("bell-root");
  let items = [], open = false, timer = 0, ring = false, shown = new Set();
  try { shown = new Set(JSON.parse(sessionStorage.getItem("bell-shown") || "[]")); } catch { /* none yet */ }
  const key = () => { try { return sessionStorage.getItem("space") || ""; } catch { return ""; } };
  const mk = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const button = (text, fn, cls) => { const b = mk("button", text, cls); b.type = "button"; b.onclick = fn; return b; };
  const ago = (t) => new Date(t * 1000).toLocaleString("en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });

  async function call(path, body) {
    const o = { headers: { Authorization: "Bearer " + key() } };
    if (body) { o.method = "POST"; o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(body); }
    const r = await fetch(path, o);
    if (r.status === 401) throw new Error("locked");
    if (!r.ok) throw new Error("failed");
    return r.json();
  }
  function draw(locked) {
    root.textContent = "";
    const b = button("", () => { open = !open; ring = false; draw(); }, "bell-btn" + (ring ? " ring" : ""));
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "bell-icon"); svg.setAttribute("aria-hidden", "true"); path.setAttribute("d", "M6 17V11a6 6 0 0 1 12 0v6l1.500 1.500h-15zM10 21a2.200 2.200 0 0 0 4 0"); svg.append(path); b.append(svg);
    if (locked) return;
    b.setAttribute("aria-label", items.length ? `Notifications: ${items.length}` : "Notifications: none");
    b.setAttribute("aria-expanded", open);
    if (items.length) b.append(mk("span", items.length > 99 ? "99+" : String(items.length), "badge"));
    root.append(b);
    if (open) {
      const p = mk("div", undefined, "bell-panel");
      p.setAttribute("role", "region"); p.setAttribute("aria-label", "Notifications");
      if (!items.length) p.append(mk("p", "Nothing new. Letters without an answer and things that were found again show here.", "hint"));
      for (const x of items) {
        const row = mk("div", undefined, "bell-item"), acts = mk("div", undefined, "bell-acts");
        row.append(mk("strong", x.title));
        for (const line of x.text.split("\n")) row.append(mk("p", line));
        row.append(mk("small", ago(Math.max(x.at, x.snooze))));
        acts.append(button("Done", () => act("/api/notification/done", { id: x.id }), "small main"),
          button("10 min", () => act("/api/notification/snooze", { id: x.id, minutes: 10 }), "small"),
          button("1 hour", () => act("/api/notification/snooze", { id: x.id, minutes: 60 }), "small"),
          button("Tomorrow", () => act("/api/notification/snooze", { id: x.id, tomorrow: true }), "small"));
        acts.append(button("Open", () => { open = false; draw(); go(x.kind === "back" ? "dossier" : /^(letter|home)/.test(x.kind) ? "tools" : "dashboard"); }, "small"));
        row.append(acts);
        p.append(row);
      }
      if (items.length > 1) p.append(button("Clear all", () => act("/api/notifications/done", {}), "small"));
      root.append(p);
    }
  }
  async function act(path, body) {
    try { items = (await call(path, body)).items; } catch (e) { if (e.message === "locked") { items = []; draw(true); return; } }
    draw();
  }
  function desktop(x) {
    if (!("Notification" in window) || Notification.permission !== "granted" || !document.hidden) return;
    try { new Notification(x.title, { body: x.text, tag: x.id }); } catch { /* not allowed here */ }
  }
  async function poll() {
    clearTimeout(timer);
    if (!key()) { items = []; open = false; draw(true); }
    else {
      try {
        const got = await call("/api/notifications");
        items = got.items;
        const fresh = items.filter((x) => !shown.has(x.id + ":" + x.snooze));
        for (const x of fresh) { shown.add(x.id + ":" + x.snooze); if (!got.desktop) desktop(x); }  // else the notifier shows it
        if (fresh.length) {
          ring = !open;
          try { sessionStorage.setItem("bell-shown", JSON.stringify([...shown].slice(-500))); } catch { /* shown again later */ }
        }
        draw();
      } catch (e) { draw(e.message === "locked"); }
    }
    timer = setTimeout(poll, 30000);
  }
  window.bellPoll = poll;  // space.js calls it after signing in or out
  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
  document.addEventListener("click", (ev) => { if (open && !ev.composedPath().includes(root)) { open = false; draw(); } });
  document.addEventListener("keydown", (ev) => { if (open && ev.key === "Escape") { open = false; draw(); root.querySelector("button")?.focus(); } });
  poll();
})();
