"use strict";
// The left-side table of contents (wide screens only), the scroll-to-top button, and keeping both in step with the page as it
// scrolls and re-renders. Loaded last, so the page helpers it uses already exist. Names start with toc.
const toc = { items: [], raf: 0, t: 0 };
const TOC_PAGES = ["dashboard", "scan", "tools", "dossier"];

// the sections of the page now on screen, in the order they appear: page titles, the live view, the numbers, each folding
// card, and (on the dossier) its headings. Anything not drawn (a hidden Statistics block) is left out.
function tocCollect(view) {
  const out = [];
  const add = (label, target, fold) => { label = (label || "").replace(/\s+/g, " ").trim(); if (label && target) out.push({ label, target, fold: !!fold }); };
  const sel = ".page-head, .inc-live, .inc-tiles, .fold" + (tab === "dossier" ? ", .panel > h3, .rep > h3" : "");
  view.querySelectorAll(sel).forEach((node) => {
    if (!node.getClientRects().length) return;  // not rendered (e.g. a hidden section)
    if (node.matches(".page-head")) add(node.querySelector("h1")?.textContent, node);
    else if (node.matches(".inc-live")) add("Live view", node);
    else if (node.matches(".inc-tiles")) add("Numbers", node);
    else if (node.matches(".fold")) add(node.querySelector(".fold-btn")?.textContent, node, true);
    else add(node.textContent, node);  // a dossier heading
  });
  return out;
}

function tocGo(item) {
  const t = item.target;
  if (item.fold && t.classList.contains("closed")) {  // open a folded card first, so the scroll lands on its contents
    if (t.id) vwFolds.set(t.id, true);
    vwFold(t, true);
  }
  const y = t.getBoundingClientRect().top + window.scrollY - 24;
  window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
}

function tocBuild() {
  const host = $("toc");
  if (!host) return;
  const view = document.querySelector("#incognito > [data-view]:not([hidden])");
  const ok = !$("space").hidden && !$("incognito").hidden && view && TOC_PAGES.includes(tab);
  if (!view && !$("space").hidden && tab !== "settings" && $("incognito").querySelector(".wait")) {  // still loading: keep its place, so that the page does not jump aside
    document.body.classList.add("has-toc");
    if (!host.querySelector(".wait")) host.replaceChildren(skWait(skBox("panel sk-meter", sk(100, 11), sk(70, 30), sk("100%", 6), sk(120, 11))));
    host.hidden = false; toc.items = [];
    return;
  }
  const items = ok ? tocCollect(view) : [];
  toc.items = items;
  const meter = ok ? secMeter() : "", many = items.length >= 2;
  document.body.classList.toggle("has-toc", many || !!meter);
  if (!many && !meter) { host.hidden = true; host.replaceChildren(); return; }
  const list = el("nav", undefined, "toc-list");
  list.setAttribute("aria-label", "On this page");
  for (const it of items) { it.link = btn(it.label, () => tocGo(it), "toc-link"); it.link.title = it.label; list.append(it.link); }
  host.replaceChildren(...(meter ? [meter] : []), ...(many ? [el("div", "On this page", "toc-head"), list] : []));
  host.hidden = false;
  tocSync();
}

// mark the section the reader is in: the last one whose top has passed a line a little below the top of the window
function tocSync() {
  toc.raf = 0;
  if ($("toc").hidden || !toc.items.length) return;
  const mark = 140;
  let cur = 0;
  toc.items.forEach((it, i) => { if (it.target.getBoundingClientRect().top <= mark) cur = i; });
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) cur = toc.items.length - 1;  // at the foot, the last section is the one in view
  toc.items.forEach((it, i) => { it.link?.classList.toggle("on", i === cur); it.link?.setAttribute("aria-current", i === cur ? "true" : "false"); });
}

function tocScroll() {
  const up = $("to-top");
  if (up) up.classList.toggle("on", !$("space").hidden && window.scrollY > 400);
  if (!toc.raf) toc.raf = requestAnimationFrame(tocSync);
}

function tocInit() {
  const up = $("to-top");
  if (up) up.onclick = () => window.scrollTo({ top: 0, behavior: "smooth" });
  addEventListener("scroll", tocScroll, { passive: true });
  addEventListener("resize", tocScroll);
  // the pages redraw as scans run and panels load, so rebuild shortly after any change settles
  new MutationObserver(() => { clearTimeout(toc.t); toc.t = setTimeout(tocBuild, 200); }).observe($("incognito"), { childList: true, subtree: true });
  tocBuild();
}
window.tocBuild = tocBuild;
window.addEventListener("DOMContentLoaded", tocInit);
