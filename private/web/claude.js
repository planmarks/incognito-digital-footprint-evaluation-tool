"use strict";
// Your own Claude, started from here (private/claude.py): the switch in New Scan, Advanced, and a button on four cards. It is off until
// you switch it on, and works only for you, not for your family. Loaded after assistant.js. Names start with cld.
const CLD_DOES = {  // on the button, what it says while it works, what Claude gets to see
  mail: ["Find usernames with Claude", "reading your mails: website", "Claude reads the saved mails about your accounts. Your own details and other email addresses in them are replaced."],
  pages: ["Judge these pages with Claude", "judging pages: page", "Claude reads your name, the words about you, and the pages found. You accept or refuse what it suggests."],
  letters: ["Prepare letters with Claude", "preparing letters: letter", "Claude reads which pages you marked Unwanted and which companies have your data. You read and send each letter yourself."],
  write: ["Write mails with Claude", "writing mails: sender", "Claude reads the names of these senders and the subject of their last mail. You read and send each mail yourself."],
};
const CLD_NEEDS = {
  helper: "The helper that starts Claude is not running. Sign out of your computer and in again, or run the installer again.",
  program: "Claude Code is not installed on this computer. The Claude app alone is not enough. Install Claude Code, then press Check again.",
  "sign-in": "Claude Code is installed but not signed in. Open a terminal, type claude, and sign in with your own account. Then press Check again.",
};
const cldBusy = (j) => !!j && j.state !== "done";

function cldBar(kind) {
  const box = el("div", undefined, "cld"), [name, doing, sees] = CLD_DOES[kind];
  box.dataset.cld = kind;
  const act = async (path, body) => {
    try { await post(path, body); } catch (e) { await question({ title: "Claude did not start", text: e.message, ok: "OK" }); }
    await cldFresh(); incPoll(false, true);
  };
  box.show = () => {
    const c = dos.d?.claude, j = c?.job, mine = j?.kind === kind;
    box.hidden = !c?.on || !!incPerson; box.replaceChildren();
    if (box.hidden) return;
    if (mine && cldBusy(j)) {
      const n = j.total - j.left, prog = el("progress"), said = el("span", `Claude is ${doing} ${incNum(Math.min(n + 1, j.total))} of ${incNum(j.total)}`); prog.max = j.total; prog.value = n; prog.setAttribute("aria-label", "How far Claude is"); said.setAttribute("role", "status");
      box.append(said, prog, incSmall("Stop", () => act("/api/claude/stop", {})));
      return;
    }
    const b = incSmall(name, () => act("/api/claude/start", { kind })); b.disabled = cldBusy(j); b.title = cldBusy(j) ? "Claude is still busy with another job" : sees;
    box.append(b);
    if (mine && j.note) { const s = el("span", j.note, j.bad ? "error" : "hint"); s.setAttribute("role", "status"); box.append(s); }
    else if (c.missing) box.append(el("span", "Claude is not ready. New Scan, Advanced shows what is missing.", "hint"));
    else box.append(el("span", sees, "hint"));
  };
  box.show();
  return box;
}
const cldShow = () => document.querySelectorAll("[data-cld]").forEach((x) => x.show?.());
async function cldFresh() { try { const c = await get("/api/claude"); if (dos.d) dos.d.claude = c; } catch { /* the next question tries again */ } cldShow(); }
async function cldLive(j) {  // the job as the page just heard of it
  const c = dos.d?.claude, was = c?.job;
  if (!c || JSON.stringify(j) === JSON.stringify(was)) return;
  c.job = j;
  if (was && cldBusy(was) && !cldBusy(j)) await cldFresh(); else cldShow();
}

// ---------- the switch, in New Scan, Advanced
function cldSetup(box) {
  const part = el("div"), l = el("label", undefined, "ast-can"), i = el("input"), t = el("span"), state = el("div", undefined, "inc-bar"); let c = dos.d.claude, timer;
  i.type = "checkbox"; state.setAttribute("role", "status");
  const draw = () => {
    i.checked = c.on; state.replaceChildren();
    if (!c.on) return;
    state.append(el("span", c.missing ? CLD_NEEDS[c.missing] : `Ready: Claude Code ${c.version.split(" ")[0]} is signed in. The buttons are on the cards.`, c.missing ? "error" : "hh-said"));
    if (c.missing === "program") state.append(incLink("How to install it", "https://code.claude.com/docs/en/setup"));
    if (c.missing) state.append(incSmall("Check again", async () => { try { await post("/api/claude/look", {}); } catch { /* shown below */ } watch(10); }));
  };
  const watch = (times) => {  // the helper needs a few seconds to look
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!part.isConnected) return;
      try { c = await get("/api/claude"); } catch { return; }
      dos.d.claude = c; draw(); cldShow();
      if (c.on && c.missing && times > 1) watch(times - 1);
    }, 2000);
  };
  i.onchange = async () => {
    const want = i.checked;
    if (want && !await question({ title: "Let Claude help here?", ok: "Switch on", text: "When you press one of its buttons, Incognito starts the Claude Code program on this computer with your own account. What it reads then goes to Anthropic, the company that makes Claude, and counts towards your Claude plan: your name, the words about you, found pages, saved mails about your accounts, and the names of newsletter senders. Your emails, phone numbers, usernames and address are replaced. In mails, passwords that were recognised are hidden, but other private things can stay. It gets no files and sends nothing." })) { i.checked = false; return; }
    try { c = await post("/api/claude/settings", { on: want }); dos.d.claude = c; draw(); cldShow(); if (want) watch(10); }
    catch (e) { i.checked = !want; await question({ title: "Not saved", text: e.message, ok: "OK" }); }
  };
  t.append(el("b", "Use my own Claude"), el("small", "Adds buttons that let Claude find usernames in mails, judge pages, prepare letters and write to newsletters. It suggests and prepares; you decide and send."),
    el("small", "Needs Claude Code on this computer, signed in with your own account.", "ast-sees"));
  l.append(i, t); part.append(l, state); draw();
  if (c.on && c.missing) watch(3);
  box.append(el("h3", "Claude (optional)"), part);
}

// ---------- the mails it wrote: one after another, each read and sent by you
async function cldSend(rows) {
  let sent = 0;
  for (const [n, x] of rows.entries()) {
    let thrown = false;
    const ok = await openForm(rows.length > 1 ? `Mail ${n + 1} of ${rows.length}` : "Mail to a sender", "I sent it", (box) => {
      const f = fields(box, [["to", "To", { max: 320 }], ["subject", "Subject", { max: 200 }], ["text", "Text", { rows: 9, max: 3000, wide: true }]], { to: x.sender, subject: x.wrote.subject, text: x.wrote.text });
      const bar = el("div", undefined, "inc-bar"), a = el("a", "Open in my mail app", "inc-pill small"), v = () => f();
      const link = () => { a.href = `mailto:${encodeURIComponent(v().to.trim()).replace("%40", "@")}?subject=${encodeURIComponent(v().subject)}&body=${encodeURIComponent(v().text.replace(/\n/g, "\r\n"))}`; };
      a.onclick = link; link();
      bar.append(a, incSmall("Copy the text", async (ev) => { const b = ev.currentTarget; await navigator.clipboard.writeText(v().text); b.textContent = "Copied"; }),
        incSmall("Throw away", async () => { try { await post("/api/incognito/subs/unwrite", { id: x.id }); thrown = true; $("form").close(); } catch (e) { $("form-msg").textContent = e.message; } }));
      box.append(bar, el("p", `Read it first. Send it from ${x.to}, the address that gets these mails. Then press “I sent it”.`, "hint"));
      return () => null;
    }, async () => { await post("/api/incognito/subs/done", { ids: [x.id], outcome: "sent" }); return true; });
    if (ok) sent++; else if (!thrown) break;
  }
  if (sent) nws.note = `${sent === 1 ? "1 sender was" : sent + " senders were"} asked by mail. They have 10 days to stop.`;
  await nwsLoad();
}
