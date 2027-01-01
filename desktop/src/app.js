// Bubs Desktop page. Draws what Rust sends (squad, connection, mode, settings, display report) and asks
// Rust for changes. It holds no token and makes no network requests of its own.
import { normalize, eventsFor, fmtTokens, KIND_LABEL, foldActivity, teamColor } from "./squad.js";
import { bot, pip } from "./avatars.js";
import { buildChat, composerState, pendingChat, elapsed, taskPhase, shortTitle } from "./chat.js";
import { describeApproval, approvalCard } from "./approvals.js";
import { homeRows, progressText, ago, nextNote, whoDidWhat } from "./home.js";
import { animate, moodFor } from "./mascot.js";
import { groupChats, chatOf, followUpOf, historyMessages, when } from "./chats.js";
import { makeRender, copyMessage } from "./render.js";
import { aiSetup } from "./aisetup.js";
import { techCard, answerFor, firstPick, pickService } from "./techask.js";

const T = window.__TAURI__;
const invoke = (cmd, args) => T.core.invoke(cmd, args);
const listen = (ev, fn) => T.event.listen(ev, (e) => fn(e.payload));

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ui = {
  squad: null, project: null, conn: { state: "connecting", message: "" }, mode: "collapsed", anchor: null, settings: {},
  display: null, view: "chat", tab: "chat", agent: null, seen: new Set(), open: new Set(), chatKey: "", filter: "all", live: {}, about: {},
  // A request sent from the message box: { goal, at, id } until the app shows that run.
  pending: null, sending: false, askError: "", stopArmed: 0,
  // Every Bubs project found on this computer, as Rust reports them: { selected, auto, projects: [...] }.
  projects: { selected: null, auto: true, projects: [] },
  // What waits for a yes in the Bubs app, and what the mascot has already said.
  approvals: [], answering: new Set(), noted: new Set(), note: null, lastBusy: Date.now(), doneUntil: 0, wasWorking: false,
  // Chats in the Bubs app (chats.js). chatId: null follows the latest run, "new" is a chat not sent yet,
  // else the first run of the chat on screen. turns: earlier runs already fetched, by run id.
  runs: [], chats: [], chatId: null, turns: {}, loadingTurns: new Set(),
  // What the Bubs app said about its AI model ({ provider, model, key_missing, offline }), and its setup
  // as the Settings page shows it.
  appSetup: null, appCfg: null, appNote: "", appNoteErr: false, appBusyBtn: false,
};

// ------------------------------------------------------------------ theme and motion
const media = window.matchMedia("(prefers-color-scheme: dark)");
function applyLook() {
  const s = ui.settings;
  const dark = s.theme === "dark" || (s.theme !== "light" && media.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.dataset.motion = s.animations || "full";
  // The mascot's size, as Rust sizes its window (settings.rs mascot_size), for the note layout.
  document.documentElement.style.setProperty("--ms", ({ compact: 64, large: 80 }[s.widget_size] || 72) + "px");
}
media.addEventListener("change", applyLook);

// ------------------------------------------------------------------ mascot
const mascot = $("#mascot");
const life = animate(mascot, () => ui.settings.animations || "full");
// Moods that depend on time (a quiet spell, the end of a cheer) need a look now and then.
setInterval(() => drawMascot(), 15000);
function needsCount() {
  const sq = ui.squad;
  const here = sq ? sq.attention.count : 0;
  const elsewhere = projectList().filter((p) => p.id !== ui.project && p.state === "needs_you").length;
  return Math.max(here, ui.approvals.length) + elsewhere;
}
function drawMascot() {
  const sq = ui.squad;
  const cap = sq && sq.agents.find((a) => a.id === "manager");
  const st = ui.conn.state !== "online" ? "idle" : sq && sq.working ? "working" : cap ? cap.state : "idle";
  const online = ui.conn.state === "online";
  const busyAnywhere = !!((sq && sq.working) || projectList().some((p) => p.state === "running" && p.id !== ui.project));
  if (busyAnywhere) ui.lastBusy = Date.now();
  if (ui.wasWorking && !busyAnywhere && sq && sq.run && /ok|done|finished/.test(String(sq.run.status || ""))) ui.doneUntil = Date.now() + 4000;
  ui.wasWorking = busyAnywhere;
  life.setMood(moodFor({ online, working: busyAnywhere, needs: needsCount() > 0, justDone: Date.now() < ui.doneUntil, quietFor: Date.now() - ui.lastBusy }));
  void st;
  // Other projects count too: the mascot works while any of them runs, and its badge counts any that need you.
  const others = ((ui.projects && ui.projects.projects) || []).filter((p) => p.id !== ui.project);
  const busyElsewhere = others.filter((p) => p.state === "running").length;
  const waitingElsewhere = others.filter((p) => p.state === "needs_you").length;
  mascot.classList.toggle("busy", !!(ui.conn.state === "online" && ((sq && sq.working) || busyElsewhere)));
  for (const c of ["online", "offline", "error", "connecting"]) mascot.classList.toggle(c, ui.conn.state === c);
  const badge = mascot.querySelector(".badge");
  const n = Math.max((sq ? sq.attention.count : 0), ui.approvals.length) + waitingElsewhere;
  badge.hidden = !n;
  badge.textContent = n > 9 ? "9+" : String(n);
  const status = ui.conn.state !== "online" ? ui.conn.message || "not connected"
    : sq && sq.working ? `${sq.working} agent${sq.working === 1 ? "" : "s"} working` : "squad idle";
  const more = busyElsewhere ? `, ${busyElsewhere} more project${busyElsewhere === 1 ? "" : "s"} running` : "";
  mascot.setAttribute("aria-label", `Open the Bubs squad (${status}${more}${n ? `, ${n} need attention` : ""})`);
  mascot.title = `Bubs: ${status}${more}${n ? `, ${n} need${n === 1 ? "s" : ""} you` : ""}`;
}

// Drag to move, click to open. Once a drag starts the window manager takes the pointer, and WebKitGTK
// can miss both that drag's button release and the next press. So after a drag the next release alone
// counts as a click, once the move has ended (Rust says so with bubs://moved, or after a moment).
let press = null, dragging = false, armed = false, dragTimer = 0;
function endDrag() { clearTimeout(dragTimer); if (dragging) { dragging = false; armed = true; } }
mascot.addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  armed = false;
  press = { x: e.screenX, y: e.screenY };
});
mascot.addEventListener("pointermove", (e) => {
  if (!press || dragging) return;
  if (Math.hypot(e.screenX - press.x, e.screenY - press.y) > 4) {
    press = null;
    dragging = true;
    dragTimer = setTimeout(endDrag, 1500);
    invoke("start_drag");
  }
});
mascot.addEventListener("pointerup", (e) => {
  if (e.button !== 0 || dragging) return;
  if (press || armed) setMode("expanded");
  press = null;
  armed = false;
});
mascot.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setMode("expanded"); }
});

// ------------------------------------------------------------------ panel chrome
const panel = $("#panel");
$("#drag-handle").addEventListener("pointerdown", (e) => {
  if (e.button === 0 && !e.target.closest("button")) invoke("start_drag");
});
$("#btn-collapse").onclick = () => setMode("collapsed");
$("#btn-hide").onclick = () => setMode("hidden");
$("#btn-settings").onclick = () => show(ui.view === "settings" ? "back" : "settings");
$("#conn").onclick = () => (projectList().length > 1 ? show(ui.view === "home" ? "chat" : "home") : show("settings"));
document.querySelectorAll("[data-back]").forEach((b) => (b.onclick = () => show("back")));
document.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => show(b.dataset.tab)));
$("#grip").addEventListener("pointerdown", (e) => {
  if (e.button === 0) { e.preventDefault(); invoke("start_resize", { corner: $("#grip").dataset.corner || "se" }); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && ui.mode === "expanded") ui.view !== ui.tab ? show("back") : setMode("collapsed");
});

function setMode(mode) {
  if (ui.mode === "expanded" && mode !== "expanded") {
    panel.classList.add("closing");
    setTimeout(() => invoke("set_mode", { mode }), 120);
  } else {
    invoke("set_mode", { mode });
  }
}

let prevMode = "collapsed";
function applyMode(info) {
  ui.mode = info.mode;
  ui.anchor = info.anchor || null;
  const expanded = info.mode === "expanded";
  const opening = expanded && prevMode !== "expanded";
  prevMode = info.mode;
  if (info.mode === "peek") {
    const a = ui.anchor || { right: true, bottom: true };
    document.body.dataset.side = (a.right ? "r" : "l") + (a.bottom ? "b" : "t");
    drawNote();
  }
  document.body.className = document.body.className.replace(/\bmode-\w+/g, "").trim() + " mode-" + info.mode;
  panel.classList.remove("closing");
  panel.hidden = !expanded;
  if (expanded) {
    const a = ui.anchor || { right: true, bottom: true };
    panel.style.setProperty("--origin", `${a.right ? "100%" : "0%"} ${a.bottom ? "100%" : "0%"}`);
    // The resize grip goes in the corner away from the screen edges the panel is anchored to.
    $("#grip").dataset.corner = (a.bottom ? "n" : "s") + (a.right ? "w" : "e");
    panel.style.animation = "none"; void panel.offsetWidth; panel.style.animation = "";
    // With several projects, opening starts on all of them at once.
    maybeNote();
    if (opening && projectList().length > 1 && ui.view !== "settings") show("home"); else drawPanel();
  } else if (info.mode === "collapsed") {
    setTimeout(maybeNote, 400);
  }
}

function show(view, agentId) {
  if (view === "squad" || view === "chat" || view === "home" || view === "chats") ui.tab = view;
  if (view === "back") view = ui.tab;
  ui.view = view;
  if (agentId) ui.agent = agentId;
  $("#tabs").hidden = !["chat", "squad", "home", "chats"].includes(view);
  $("#tab-home").hidden = projectList().length < 2;
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.classList.toggle("on", b.dataset.tab === view);
    b.setAttribute("aria-pressed", String(b.dataset.tab === view));
  }
  $("#view-chat").hidden = view !== "chat";
  $("#view-squad").hidden = view !== "squad";
  $("#view-agent").hidden = view !== "agent";
  $("#view-settings").hidden = view !== "settings";
  $("#view-home").hidden = view !== "home";
  $("#view-chats").hidden = view !== "chats";
  $("#view-result").hidden = view !== "result";
  if (view === "settings") { fillSettings(); loadAppConfig(); }
  if (view === "chats") refreshRuns();
  drawPanel();
}

// ------------------------------------------------------------------ connection and projects
// The header button names the project the panel follows, with a dot for the connection. With more than
// one project on this computer it opens the list; otherwise it opens Settings.
const PROJECT_STATE = { running: ["run", "Running"], needs_you: ["wait", "Needs you"], finished: ["ok", "Finished"], idle: ["idle", "Idle"] };
function projectList() { return (ui.projects && Array.isArray(ui.projects.projects)) ? ui.projects.projects : []; }
function currentProject() {
  const list = projectList();
  const id = ui.projects.selected || ui.project;
  return list.find((p) => p.id === id) || list[0] || null;
}
function drawConn() {
  const c = ui.conn, el = $("#conn");
  el.className = "conn " + c.state + (c.live ? " live" : "");
  const kind = c.kind === "app" ? "Bubs app" : c.kind === "plugin" ? "Bubs plugin" : "Bubs";
  const proj = currentProject(), others = projectList().length - 1;
  const text = c.state === "online" ? (proj ? proj.name : kind)
    : c.state === "connecting" ? "Connecting…"
    : c.retry_in_ms ? `Offline, retrying in ${Math.round(c.retry_in_ms / 1000)} s` : "Offline";
  el.querySelector(".pn").textContent = text;
  const more = el.querySelector(".pm-count");
  more.hidden = !(others > 0);
  more.textContent = `+${others}`;
  el.querySelector(".chev").style.display = others > 0 ? "" : "none";
  el.setAttribute("aria-expanded", String(ui.view === "home"));
  const state = c.state === "online" ? (c.live ? "connected, live" : "connected") : c.state;
  el.title = [proj && proj.path, `${kind}: ${state}`, c.kind === "app" && c.url, c.version && `version ${c.version}`, c.message].filter(Boolean).join("\n");
  el.setAttribute("aria-label", `${text}, ${state}${others > 0 ? `, ${others} more project${others === 1 ? "" : "s"}` : ""}`);
}
// ------------------------------------------------------------------ home: every project at once
function drawHome() {
  const list = $("#home-list");
  const rows = homeRows(projectList(), ui.approvals);
  const agents = ui.squad ? ui.squad.agents : [];
  const running = rows.filter((r) => r.state === "running").length, needs = rows.filter((r) => r.state === "needs_you").length;
  $("#home-sum").textContent = [running && `${running} running`, needs && `${needs} need${needs === 1 ? "s" : ""} you`].filter(Boolean).join(", ") || "Nothing running";
  const html = rows.map((p) => {
    const [cls, word] = PROJECT_STATE[p.state] || PROJECT_STATE.idle;
    const label = p.state === "running" && p.tasks_total ? `${p.tasks_done} of ${p.tasks_total}` : p.state === "finished" ? "Ready" : word;
    const pct = p.tasks_total ? Math.round((100 * p.tasks_done) / p.tasks_total) : 0;
    const on = p.id === (currentProject() || {}).id;
    const asks = p.asks.map((a) => approvalCard(describeApproval(a, agents), esc, ui.answering.has(a.id))).join("");
    return `<li class="hrow ${esc(p.state)}${on ? " on" : ""}">
      <button type="button" class="hopen" data-open-project="${esc(p.id)}" title="${esc(p.path || "")}">
        <span class="hh"><b>${esc(p.name)}</b><span class="st ${cls}">${esc(label)}</span></span>
        ${p.goal ? `<span class="hg">${esc(p.goal)}</span>` : ""}
        <span class="hf">${esc(progressText(p))}${p.state === "finished" ? `<span class="hread">Read the result</span>` : ""}</span>
        ${p.state === "running" || p.state === "needs_you" ? `<span class="hbar"><i style="width:${pct}%"></i></span>` : ""}
      </button>
      ${asks}${p.note ? `<p class="hnote">${esc(p.note)}</p>` : ""}
    </li>`;
  }).join("") || `<li class="empty-note">${offlineHelp()}</li>`;
  if (list.dataset.html !== html) { list.innerHTML = html; list.dataset.html = html; }
  $("#home-auto").checked = !!ui.projects.auto;
}
// A request waiting for a yes, with the answers. Allow once lets this one request through; Skip says no.
async function answer(id, allow, forRun = false) {
  if (ui.answering.has(id)) return;
  ui.answering.add(id); drawPanel(); drawNote();
  try {
    await invoke("answer_approval", { id, allow, forRun });
    ui.approvals = ui.approvals.filter((a) => a.id !== id);
  } catch (err) { ui.askError = String(err); }
  ui.answering.delete(id);
  if (ui.note && ui.note.approval && ui.note.approval.id === id) closeNote();
  ui.chatKey = ""; drawAll(); pollApprovals();
}
document.addEventListener("click", (e) => {
  const r = e.target.closest("[data-show]");
  if (r) { show(r.dataset.show); return; }
  const b = e.target.closest("[data-answer]");
  if (b) { e.stopPropagation(); answer(b.dataset.id, b.dataset.answer !== "skip", b.dataset.answer === "run"); }
}, true);
async function openProject(id) {
  const p = projectList().find((x) => x.id === id);
  if (id !== ui.project) {
    ui.projects = { ...ui.projects, selected: id, auto: false };
    ui.chatKey = ""; ui.seen = new Set(); ui.live = {};
    try { await invoke("select_project", { id }); } catch (err) { ui.askError = String(err); }
  }
  ui.wantResult = !!(p && p.state === "finished");
  show(ui.wantResult && id === ui.project ? "result" : "chat");
}
$("#home-list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-open-project]");
  if (b) openProject(b.dataset.openProject);
});
$("#home-auto").addEventListener("change", async (e) => {
  const auto = e.target.checked;
  ui.projects = { ...ui.projects, auto };
  try { await invoke("select_project", { id: auto ? null : (currentProject() || {}).id ?? null }); } catch (err) { ui.askError = String(err); }
});

// ------------------------------------------------------------------ approvals from the Bubs app
// Asked for every few seconds while the Bubs app is around. The plugin asks inside Claude instead.
function appAround() { return ui.conn.kind === "app" || projectList().some((p) => p.kind === "app"); }
let polling = false;
async function pollApprovals() {
  if (polling) return;
  polling = true;
  try {
    const list = appAround() ? await invoke("list_approvals") : [];
    const next = Array.isArray(list) ? list : [];
    const changed = next.map((a) => a.id).join() !== ui.approvals.map((a) => a.id).join();
    ui.approvals = next;
    if (changed) { ui.chatKey = ""; drawAll(); }
  } catch { /* the app went away; try again later */ }
  polling = false;
  maybeNote();
}
setInterval(pollApprovals, 3000);

// ------------------------------------------------------------------ the result of a finished run
function drawResult() {
  const sq = ui.squad, box = $("#result");
  if (!sq || !sq.run) { box.innerHTML = `<p class="empty-note">No finished run to show.</p>`; return; }
  const d = sq.detail || {}, m = sq.metrics;
  const done = sq.tasks.filter((t) => t.status === "done" || t.status === "verified" || t.status === "revised").length;
  const who = whoDidWhat(sq);
  const text = d.final_output || "";
  box.innerHTML = `<p class="rsum"><b>${sq.run.status === "failed" ? "Ended with problems." : "Ready."}</b> ${done} of ${sq.tasks.length} tasks done, ${esc(fmtTokens(m.tokensUsed))} tokens${sq.run.ended_at ? `, ${esc(ago(Date.parse(sq.run.ended_at) || sq.run.ended_at))}` : ""}</p>
    <h2 class="rgoal">${esc(sq.goal || "")}</h2>
    ${text ? `<div class="answer">${md(text)}</div>` : `<p class="muted">${sq.kind === "plugin" ? "The plugin keeps the full answer in Claude, where the job ran." : "The Captain's answer isn't in this run."}</p>`}
    ${who.length ? `<h3 class="sub">Who did what</h3><ul class="who">${who.map((w) => {
      const a = sq.agents.find((x) => x.id === w.agent) || { id: w.agent, name: w.name, color: teamColor("custom") };
      return `<li>${avatar(a, "done", 20)}<span><b>${esc(w.name)}</b> ${esc(w.title)}</span></li>`; }).join("")}</ul>` : ""}`;
  $("#btn-copy").hidden = !text;
  $("#btn-open-app").hidden = sq.kind !== "app";
}
$("#btn-copy").onclick = async () => {
  const text = (ui.squad && ui.squad.detail && ui.squad.detail.final_output) || "";
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch {
    const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select();
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    t.remove();
  }
  $("#btn-copy").textContent = ok ? "Copied" : "Couldn't copy";
  setTimeout(() => ($("#btn-copy").textContent = "Copy"), 1600);
};
$("#btn-open-app").onclick = () => invoke("open_app_page").catch((err) => { $("#result-note").textContent = String(err); });
$("#btn-see-chat").onclick = () => show("chat");

// ------------------------------------------------------------------ the mascot's note
// Closed, the mascot speaks up once for each new thing that needs you: a note beside it with the answer
// buttons. It goes away when answered, on "Not now", or after a minute.
let noteTimer = 0;
function maybeNote() {
  if (ui.mode === "expanded") {
    // Whatever the open panel shows has been seen: no note for it later.
    for (let n; (n = nextNote(ui.approvals, projectList(), ui.noted)); ) ui.noted.add(n.key);
    return;
  }
  if (ui.mode !== "collapsed") return;
  const n = nextNote(ui.approvals, projectList(), ui.noted, ui.squad ? ui.squad.agents : []);
  if (!n) return;
  ui.noted.add(n.key);
  ui.note = n;
  drawNote();
  invoke("set_mode", { mode: "peek" });
  clearTimeout(noteTimer);
  if (n.approval) {
    // A teammate is waiting for a yes: the note stays until it is answered (in the b30 cafe run a request
    // nobody saw waited ten minutes and the admin panel was never built), and the computer says so too.
    invoke("need_attention", { title: `Bubs: ${n.who || "a teammate"} needs your OK`, body: plainNote(n) }).catch(() => {});
    return;
  }
  noteTimer = setTimeout(() => { if (ui.mode === "peek" && !$("#note").matches(":hover")) closeNote(); }, 60000);
}
// The note's words without markup, for the system notification.
function plainNote(n) {
  const t = document.createElement("div");
  t.innerHTML = noteText(n);
  return (t.textContent || "").trim().slice(0, 200);
}
// "Not now" on a request that is still waiting: Pip asks again in two minutes.
const ASK_AGAIN_MS = 120000;
function askAgainLater(n) {
  if (!n || !n.approval) return;
  setTimeout(() => {
    if ((ui.approvals || []).some((a) => a.id === n.approval.id)) { ui.noted.delete(n.key); maybeNote(); }
  }, ASK_AGAIN_MS);
}
// The toast's words: for a tool, what it does in words, with the file and folder (never just "write_file").
function noteText(n) {
  const raw = n.approval && (ui.approvals || []).find((a) => a.id === n.approval.id);
  if (raw) {
    const d = describeApproval(raw, ui.squad ? ui.squad.agents : []);
    if (d.kind === "tool") return `<p><b>${esc(d.who)}</b> wants to: ${esc(d.title.toLowerCase())}${d.path ? ` <code>${esc(d.path)}</code>` : ""}${d.where ? ` in <b>${esc(d.where.split("/").pop())}</b>` : ""}.</p>`;
  }
  return `<p><b>${esc(n.who)}</b> ${esc(n.text)}${n.text.endsWith(".") ? "" : "."}</p>`;
}
function drawNote() {
  const n = ui.note, el = $("#note");
  if (!n) { el.innerHTML = ""; return; }
  const who = n.approval && ui.squad ? ui.squad.agents.find((a) => a.id === n.approval.role) : null;
  const av = who ? avatar(who, "waiting", 24) : `<span class="note-dot"></span>`;
  const busy = n.approval && ui.answering.has(n.approval.id);
  el.innerHTML = `<div class="nh">${av}<span>${esc(n.where)}</span>
      <button type="button" class="note-x" data-note="later" aria-label="Not now" title="Not now"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg></button></div>
    ${noteText(n)}
    <div class="acts">${n.approval ? `<button type="button" class="btn primary" data-answer="allow" data-id="${esc(n.approval.id)}" ${busy ? "disabled" : ""}>Allow once</button>
      <button type="button" class="btn" data-answer="skip" data-id="${esc(n.approval.id)}" ${busy ? "disabled" : ""}>Skip it</button>` : ""}
      <button type="button" class="btn quiet" data-note="open">Open</button></div>`;
}
function closeNote() { ui.note = null; clearTimeout(noteTimer); if (ui.mode === "peek") invoke("set_mode", { mode: "collapsed" }); }
$("#note").addEventListener("click", (e) => {
  const b = e.target.closest("[data-note]");
  if (!b) return;
  if (b.dataset.note === "later") { askAgainLater(ui.note); return closeNote(); }
  const n = ui.note;
  ui.note = null;
  setMode("expanded");
  if (n && n.project) setTimeout(() => openProject(n.project), 150);
});

// ------------------------------------------------------------------ the crew
// Everyone on this run (the Captain, then each task's owner, in plan order), with their state on the
// avatar: a turning ring while they work, a tick when done, a coral mark when they need you.
const { CHECK, BANG, CROSS, PHASE_FACE, avatar, agentPhase, timeOf, md, clampBlock, msgHTML } = makeRender(ui);
function drawCrew() {
  const el = $("#crew"), sq = ui.squad;
  if (!sq || ui.conn.state === "offline" || ui.conn.state === "error") { el.innerHTML = ""; el.hidden = true; return; }
  const ids = ["manager", ...new Set(sq.tasks.map((t) => t.agent))];
  for (const a of sq.agents) if (!ids.includes(a.id) && (a.state === "working" || a.state === "thinking")) ids.push(a.id);
  const crew = ids.map((id) => sq.agents.find((a) => a.id === id)).filter(Boolean);
  const runOver = sq.run ? !["running", "starting"].includes(sq.run.status) : !sq.working;
  if (!sq.goal && !sq.tasks.length) { el.hidden = true; el.innerHTML = ""; return; }
  el.hidden = false;
  const m = sq.metrics;
  const started = sq.run && sq.run.started_at ? Date.parse(sq.run.started_at) : null;
  const ended = sq.run && sq.run.ended_at ? Date.parse(sq.run.ended_at) : null;
  const head = m.tasksTotal ? `${m.tasksDone} of ${m.tasksTotal} done` : runOver ? "Finished" : "Planning";
  const time = started ? (runOver && ended ? `took ${elapsed(started, ended)}` : `<span data-since="${started}">${elapsed(started)}</span>`) : "";
  const shown = crew.slice(0, 8), extra = crew.length - shown.length;
  el.innerHTML = `<div class="avs">${shown.map((a) => `<button type="button" class="crew-av" data-agent="${esc(a.id)}" title="${esc(a.name)}: ${esc(a.task || a.state)}" aria-label="${esc(a.name)}, ${esc(a.state)}">${avatar(a, a.id === "manager" ? (runOver ? "done" : "active") : agentPhase(a, sq), 22)}</button>`).join("")}${extra > 0 ? `<span class="crew-more">+${extra}</span>` : ""}</div>
    <div class="crew-sum"><b>${esc(head)}</b><span>${time}${time ? ", " : ""}<span class="num">${fmtTokens(m.tokensUsed)}</span> tokens</span></div>`;
}

// ------------------------------------------------------------------ squad view
function stat(label, value, sub) {
  return `<div class="stat"><small>${esc(label)}</small><b>${esc(value)}</b><small>${esc(sub)}</small></div>`;
}

function drawSquad() {
  const sq = ui.squad;
  const goal = $("#goal"), runLine = $("#run-line");
  if (!sq) {
    runLine.textContent = "Squad";
    goal.className = "goal empty";
    goal.textContent = ui.conn.state === "online" ? "Waiting for the squad…" : "Not connected to Bubs yet.";
    $("#stats").innerHTML = "";
    $("#chips").innerHTML = "";
    $("#attention").hidden = true;
    $("#agents").innerHTML = `<li class="empty-note">${offlineHelp()}</li>`;
    $("#feed").innerHTML = "";
    return;
  }
  const stale = ui.conn.state !== "online" && ui.conn.state !== "connecting";
  $("#view-squad").classList.toggle("stale", stale);
  let note = $("#stale-note");
  if (stale && !note) {
    note = document.createElement("p");
    note.id = "stale-note";
    note.className = "stale-note";
    $(".goal-block").after(note);
  }
  if (note) {
    note.hidden = !stale;
    note.textContent = stale ? `Not live: showing what Bubs reported${ui.conn.last_ok ? " at " + clock(ui.conn.last_ok) : ""}. ${ui.conn.message || ""}` : "";
  }
  runLine.textContent = sq.run ? `Run ${sq.run.id}, ${sq.run.status}${sq.run.model ? ", " + sq.run.model : ""}`
    : sq.kind === "plugin" ? "Plugin squad" : "Squad";
  goal.className = "goal" + (sq.goal ? "" : " empty");
  goal.textContent = sq.goal || (sq.kind === "app" ? "No run yet. Start one in the Bubs app." : "No goal yet. Start a job with Bubs.");
  goal.title = sq.goal;

  const m = sq.metrics;
  const tokSub = m.budget ? `of ${fmtTokens(m.budget)}` : m.tokensKind ? (KIND_LABEL[m.tokensKind] || m.tokensKind) : "used";
  const pct = m.budgetPct == null ? null : Math.min(100, m.budgetPct);
  $("#stats").innerHTML = stat("Tokens", fmtTokens(m.tokensUsed), tokSub)
    + stat("Tasks", `${m.tasksDone}/${m.tasksTotal}`, "done")
    + stat("Efficiency", m.efficiency.toFixed(2), "tasks / 10k tok")
    + (pct == null ? "" : `<div class="budget ${esc(m.mode || "")}" title="${m.budgetPct}% of the budget${m.mode ? ", mode " + esc(m.mode) : ""}"><i style="width:${pct}%"></i></div>`);

  const att = $("#attention");
  att.hidden = !sq.attention.count;
  att.innerHTML = sq.attention.count ? `<b>Needs you:</b> ${sq.attention.reasons.slice(0, 3).map(esc).join("; ")}` : "";

  const counts = {};
  for (const a of sq.agents) counts[a.team] = (counts[a.team] || 0) + 1;
  const active = sq.agents.filter((a) => a.state !== "idle").length;
  if (ui.filter !== "all" && ui.filter !== "active" && !counts[ui.filter]) ui.filter = "all";
  $("#chips").innerHTML = [["all", "All", sq.agents.length], ["active", "Active", active],
    ...sq.categories.map((c) => [c, c, counts[c]])]
    .map(([id, label, n]) => `<button type="button" class="chip${ui.filter === id ? " on" : ""}" data-filter="${esc(id)}">`
      + (id !== "all" && id !== "active" ? `<i style="background:${esc(teamColor(id))}"></i>` : "")
      + `${esc(label)} <em>${n}</em></button>`).join("");

  const shown = sq.agents.filter((a) => ui.filter === "all" || (ui.filter === "active" ? a.state !== "idle" : a.team === ui.filter));
  let html = "", last = null;
  for (const a of shown) {
    if (a.team !== last) {
      last = a.team;
      html += `<li class="group" aria-hidden="true"><i style="background:${esc(teamColor(a.team))}"></i>${esc(a.team)}</li>`;
    }
    html += `<li class="agent ${a.state}" tabindex="0" data-agent="${esc(a.id)}">
      <span class="av">${bot(a.color, a.state, { size: 26 })}</span>
      <span class="who"><b>${esc(a.name)}</b><small>${esc(a.summary)}</small></span>
      <span class="task">${esc(a.task) || (a.state === "idle" ? "Idle" : "—")}</span>
      <span class="meta"><span class="pill ${a.state}">${a.state}</span><span class="tok" title="${esc(KIND_LABEL[a.tokensKind] || "")}">${fmtTokens(a.tokens)} tok</span></span>
    </li>`;
  }
  $("#agents").innerHTML = html || `<li class="empty-note">No agents ${ui.filter === "active" ? "are active right now" : "here"}.</li>`;

  const evs = sq.events.slice(-8).reverse();
  $("#feed").innerHTML = evs.length ? evs.map((e) => `<li><time>${esc(clock(e.t))}</time><span title="${esc(e.msg)}">${esc(e.msg)}</span></li>`).join("")
    : `<li><time></time><span>Nothing yet.</span></li>`;
}

function clock(t) {
  if (t == null) return "";
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
  return isNaN(d) ? "" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

function offlineHelp() {
  const c = ui.conn;
  return `${esc(c.message || "Looking for Bubs…")}<br><br>Bubs Desktop finds every Bubs plugin job on this computer by itself,
    in any folder, with nothing to start. It also shows the Bubs app (<code>bubs-app serve</code>) at
    <code>${esc(c.url || ui.settings.backend_url || "")}</code>. Change that address in Settings.`;
}

$("#chips").addEventListener("click", (e) => {
  const b = e.target.closest("[data-filter]");
  if (b) { ui.filter = b.dataset.filter; drawSquad(); }
});
$("#agents").addEventListener("click", (e) => {
  const li = e.target.closest("[data-agent]");
  if (li) show("agent", li.dataset.agent);
});
$("#agents").addEventListener("keydown", (e) => {
  const li = e.target.closest("[data-agent]");
  if (li && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); show("agent", li.dataset.agent); }
});

// ------------------------------------------------------------------ team chat
function drawTabMeta() {
  const sq = ui.squad, el = $("#tab-meta");
  if (!sq) { el.textContent = ""; return; }
  const busy = sq.agents.filter((a) => a.state === "working").length;
  const needs = sq.attention.count;
  el.innerHTML = needs ? `<span class="needs-count">${needs} need${needs === 1 ? "s" : ""} you</span>` : busy ? `${busy} working` : "";
}

// ------------------------------------------------------------------ chats
// The chat on screen: one picked from the list, a new one not sent yet, or (by default) the chat of the
// Bubs app's latest run. Plugin jobs have no chats: their conversation is in Claude.
function appView() { return !!(ui.squad && ui.squad.kind === "app"); }
function currentChat() {
  if (ui.chatId === "new") return null;
  if (ui.chatId) return ui.chats.find((c) => c.id === ui.chatId) || (ui.pending && ui.pending.chatId === ui.chatId ? { id: ui.chatId, title: ui.pending.goal, runs: [] } : null);
  return appView() && ui.squad.run ? chatOf(ui.chats, ui.squad.run.id) : null;
}
// The run the squad shows now, when it belongs to the chat on screen (it is drawn live, with the team).
function liveRunIn(chat) {
  const sq = ui.squad;
  if (!appView() || !sq.run || !sq.run.id) return null;
  if (ui.chatId === "new") return null;
  if (!ui.chatId) return sq.run.id;                      // following the latest run
  return chat && chat.runs.includes(sq.run.id) ? sq.run.id : null;
}
let runsBusy = false;
async function refreshRuns() {
  if (runsBusy || !appAround()) return;
  runsBusy = true;
  try {
    const runs = await invoke("list_runs");
    if (Array.isArray(runs)) {
      const sig = JSON.stringify(runs.map((r) => [r.id, r.status, r.after]));
      if (sig !== ui.runsSig) {
        ui.runsSig = sig;
        ui.runs = runs;
        ui.chats = groupChats(runs);
        ui.chatKey = "";
        drawPanel();
      }
    }
  } catch { /* the app went away; the list stays as it was */ }
  runsBusy = false;
}
setInterval(() => { if (ui.mode === "expanded" && appAround()) refreshRuns(); }, 4000);
// Earlier runs of a chat, fetched once each after they end (a finished run doesn't change).
async function loadTurns(chat, liveId) {
  const ended = new Set(ui.runs.filter((r) => !["running", "starting"].includes(r.status)).map((r) => r.id));
  const want = chat.runs.filter((id) => id !== liveId && !ui.turns[id] && !ui.loadingTurns.has(id) && ended.has(id));
  if (!want.length) return;
  want.forEach((id) => ui.loadingTurns.add(id));
  try {
    const turns = await invoke("chat_turns", { ids: want });
    for (const t of turns || []) if (t && t.id) ui.turns[t.id] = t;
  } catch (err) { ui.askError = String(err); }
  want.forEach((id) => ui.loadingTurns.delete(id));
  ui.chatKey = "";
  drawPanel();
}
function openChat(id) {
  ui.chatId = id;
  ui.chatKey = ""; ui.seen = new Set(); ui.chatScrolled = false; ui.askError = "";
  if (!appView()) {
    ui.projects = { ...ui.projects, selected: "app", auto: false };
    invoke("select_project", { id: "app" }).catch(() => {});
  }
  show("chat");
  setTimeout(() => $("#ask").focus(), 50);
}
$("#btn-new-chat").onclick = () => openChat("new");
$("#btn-new-chat-2").onclick = () => openChat("new");
$("#chat-title").onclick = () => show("chats");
$("#chat-list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-open-chat]");
  if (b) openChat(b.dataset.openChat);
});
const CHAT_STATE = { running: ["run", "Working"], starting: ["run", "Working"], done: ["ok", "Done"], ok: ["ok", "Done"],
  cancelled: ["idle", "Stopped"], failed: ["bad", "Problems"], error: ["bad", "Problems"], interrupted: ["bad", "Interrupted"] };
function drawChats() {
  const list = $("#chat-list"), chats = ui.chats;
  const cur = currentChat();
  $("#chats-sum").textContent = chats.length ? `${chats.length} chat${chats.length === 1 ? "" : "s"} with the Bubs app's team` : "";
  const html = chats.map((c) => {
    const [cls, word] = CHAT_STATE[c.status] || ["idle", c.status || ""];
    const n = c.runs.length;
    const last = ui.runs.find((r) => r.id === c.last);
    return `<li class="hrow${cur && cur.id === c.id ? " on" : ""}">
      <button type="button" class="hopen" data-open-chat="${esc(c.id)}">
        <span class="hh"><b>${esc(c.title)}</b><small>${esc(when(c.updated))}</small></span>
        ${n > 1 && last ? `<span class="hg">Last: ${esc(last.goal)}</span>` : ""}
        <span class="hf"><span class="st ${cls}">${esc(word)}</span>${n} message${n === 1 ? "" : "s"}</span>
      </button></li>`;
  }).join("") || `<li class="empty-note chat-empty">${appAround() ? "<b>No chats yet.</b>Start one with New chat. Each chat keeps what was said, so a follow-up can build on the answer before it."
    : "<b>The Bubs app isn't running.</b>Chats live in the Bubs app. Start it from the message box or in Settings."}</li>`;
  if (list.dataset.html !== html) { list.innerHTML = html; list.dataset.html = html; }
}
function drawChatBar(chat) {
  const bar = $("#chat-bar");
  bar.hidden = !(appView() || ui.chatId === "new") || !appAround();
  if (bar.hidden) return;
  const title = ui.chatId === "new" ? "New chat" : chat ? chat.title : "Chat";
  const n = chat ? chat.runs.length : 0;
  const t = $("#chat-title");
  const html = `${esc(title)}${n > 1 ? `<small>${n} messages</small>` : ""}`;
  if (t.dataset.html !== html) { t.innerHTML = html; t.dataset.html = html; }
}

function drawChat() {
  const list = $("#chat");
  const sq = ui.squad;
  const chat = currentChat();
  drawChatBar(chat);
  drawComposer();
  if (!sq && ui.chatId !== "new") { list.innerHTML = `<li class="empty-note">${offlineHelp()}</li>`; ui.chatKey = ""; return; }
  if (ui.pending && ui.pending.id && sq && sq.run && sq.run.id === ui.pending.id) ui.pending = null;
  const liveId = liveRunIn(chat);
  if (chat) loadTurns(chat, liveId);
  const earlier = chat ? historyMessages(chat.runs.map((id) => ui.turns[id] || (id === liveId ? null : { id, loading: true })).filter((t) => t && !t.loading), liveId) : [];
  const mine = ui.pending && (ui.pending.chatId || null) === (ui.chatId === "new" ? "new" : chat ? chat.id : ui.chatId || null);
  const asking = !!(ui.pending && ui.techAsk && ui.techAsk.pendingAt === ui.pending.at);
  const now = ui.pending && (mine || !appAround())
    ? pendingChat(ui.pending.goal, ui.pending.at).slice(0, asking ? 1 : 2)
    : liveId || (!appView() && sq) ? buildChat(sq, ui.live).messages : [];
  const messages = [...earlier, ...now];
  // The plan lists who has each task, so the Captain's one-by-one hand-offs aren't repeated.
  const shown = messages.filter((m) => m.kind !== "assign");
  if (!shown.length) {
    ui.chatKey = "";
    const loading = chat && chat.runs.some((id) => !ui.turns[id] && id !== liveId);
    list.innerHTML = `<li class="empty-note">${loading ? "Opening the chat…"
      : ui.chatId === "new" || (sq && sq.kind === "app") || appAround() ? "<b>New chat.</b>Type a request below. The Captain reads it, makes a plan and hands the tasks out, and the team's work shows up here as it happens. Follow-ups in the same chat build on the answers before them."
      : "<b>Nothing to show yet.</b>Ask Claude with /bubs and the team's conversation shows up here as it works."}</li>`;
    return;
  }
  const key = JSON.stringify([asking && ui.techAsk.state]) + JSON.stringify(shown.map((m) => [m.id, m.kind, m.text, m.tool, m.tokens, m.at, m.status, m.items && m.items.map((i) => i.phase).join()])) + [...ui.open].join() + ui.approvals.map((a) => a.id).join() + [...ui.answering].join();
  if (key === ui.chatKey) return;          // nothing new: leave the DOM (and any text selection) alone
  ui.chatKey = key;
  const view = $("#view-chat");
  const atBottom = view.scrollHeight - view.scrollTop - view.clientHeight < 40;
  const fresh = shown.filter((m) => !ui.seen.has(m.id));
  list.innerHTML = shown.map((m, i) => msgHTML(m, shown[i - 1])).join("")
    + (asking ? `<li class="msg captain tq-li" data-id="tech-ask"><span class="m-av">${pip("awake", { size: 28 })}</span><div class="m-main"><div class="m-head"><b class="m-name">Pip</b><span class="m-role">before the team starts</span></div>${techCard(ui.techAsk.q, ui.techAsk.state, esc)}</div></li>` : "");
  for (const m of shown) if (m.history) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("history");
  if (ui.seen.size) for (const m of fresh) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("enter");
  for (const m of shown) ui.seen.add(m.id);
  if (atBottom || !ui.chatScrolled) { view.scrollTop = view.scrollHeight; $("#jump").hidden = true; }
  else if (fresh.length) $("#jump").hidden = false;
}

// ------------------------------------------------------------------ the message box
function composerCtx() {
  const app = projectList().find((p) => p.kind === "app");
  const sq = ui.squad, chat = currentChat();
  const appRun = appView() && sq.run && ["running", "starting"].includes(sq.run.status) ? sq.run.id : null;
  return { appOnline: !!app, appBusy: app ? app.state === "running" || app.state === "needs_you" : false,
    setup: ui.appSetup, engine: ui.settings.engine === "builtin" ? ui.engine : null, otherChat: !!(appRun && (ui.chatId === "new" || (ui.chatId && !(chat && chat.runs.includes(appRun))))) };
}
function drawComposer() {
  const c = composerState(ui.conn, ui.squad, ui.sending, composerCtx());
  const ask = $("#ask"), form = $("#composer");
  form.dataset.mode = c.mode;
  ask.disabled = !c.enabled;
  ask.placeholder = c.placeholder;
  $("#send").disabled = !c.enabled || !ask.value.trim();
  $("#ask-note").textContent = ui.askError || c.note;
  $("#ask-note").classList.toggle("err", !!ui.askError);
  const stop = $("#stop");
  stop.hidden = !c.canStop;
  const armed = c.canStop && Date.now() < ui.stopArmed;
  stop.textContent = armed ? "Stop it? Click again" : "Stop run";
  stop.classList.toggle("armed", armed);
  const act = $("#ask-action");
  act.hidden = !c.action || !!ui.askError && c.action !== "start";
  act.textContent = c.action === "start" ? (ui.appBusyBtn ? "Starting…" : "Start the Bubs app") : "Set up";
  act.disabled = ui.appBusyBtn;
}
$("#ask-action").onclick = async () => {
  const c = composerState(ui.conn, ui.squad, ui.sending, composerCtx());
  if (c.action === "setup") { show("settings"); return; }
  if (c.action !== "start" || ui.appBusyBtn) return;
  ui.appBusyBtn = true; ui.askError = ""; drawComposer();
  try { $("#ask-note").textContent = await invoke("start_app"); }
  catch (err) { ui.askError = String(err); }
  setTimeout(() => { ui.appBusyBtn = false; drawComposer(); }, 6000);
  drawComposer();
};

function growAsk() {
  const ask = $("#ask");
  ask.style.height = "auto";
  ask.style.height = Math.min(ask.scrollHeight, 110) + "px";
}

async function sendAsk() {
  const ask = $("#ask"), goal = ask.value.trim();
  if (!goal || ui.sending || !composerState(ui.conn, ui.squad, false, composerCtx()).enabled) return;
  // In a chat, the request follows up on the chat's last answer; from a plugin job or "New chat" it starts one.
  const chat = appView() ? currentChat() : null;
  const after = ui.chatId === "new" ? null : followUpOf(chat, ui.runs);
  const chatId = ui.chatId === "new" || !chat ? "new" : chat.id;
  ui.sending = true;
  ui.askError = "";
  ui.pending = { goal, at: Date.now(), id: null, chatId };
  ui.chatScrolled = false;
  ask.value = "";
  growAsk();
  drawChat();
  try {
    const res = await invoke("start_run", { goal, after });
    if (res && res.ask) {               // a build: Pip asks which technology first (app 2.0.0b33)
      ui.techAsk = { q: res.ask, args: { goal, after }, chatId, pendingAt: ui.pending && ui.pending.at,
        state: { pick: res.ask.kind === "learn" ? null : firstPick(res.ask), text: "", learn: true, more: false, busy: false } };
      return;
    }
    panelStarted(res.id, chatId);
  } catch (e) {
    ui.pending = null;
    ask.value = goal;                 // give the words back, so nothing typed is lost
    growAsk();
    ui.askError = String(e);
  } finally {
    ui.sending = false;
    ui.chatKey = "";
    drawChat();
  }
}
function panelStarted(id, chatId) {
  if (ui.pending) {
    ui.pending.id = id;
    if (chatId === "new") { ui.pending.chatId = id; ui.chatId = id; } else ui.chatId = chatId;
  }
  {
    if (!appView()) {                    // asked from a plugin job: follow the Bubs app, where it went
      ui.projects = { ...ui.projects, selected: "app", auto: false };
      invoke("select_project", { id: "app" }).catch(() => {});
    }
    refreshRuns();
  }
}
async function answerTech(pick) {
  const t = ui.techAsk;
  if (!t || t.state.busy) return;
  if (pick === "cancel") {
    const goal = ui.pending && ui.pending.goal;
    ui.techAsk = null; ui.pending = null; ui.chatKey = "";
    if (goal) { $("#ask").value = goal; growAsk(); }
    drawChat();
    return;
  }
  const answer = t.q.kind === "learn" ? answerFor(t.q, pick) : answerFor(t.q, t.state.pick, t.state);
  if (t.state.pick === "other" && !answer.text) { $("#tq-text")?.focus(); return; }
  t.state.busy = true; ui.chatKey = ""; drawChat();
  try {
    const res = await invoke("start_run", { ...t.args, place: { tech: answer } });
    if (!res || !res.id) throw new Error("The Bubs app didn't start the run.");
    ui.techAsk = null;
    panelStarted(res.id, t.chatId);
  } catch (e) { t.state.busy = false; ui.askError = String(e); }
  ui.chatKey = "";
  drawChat();
}
document.addEventListener("click", (e) => {
  if (!ui.techAsk) return;
  const st = ui.techAsk.state;
  const pk = e.target.closest("[data-tech-pick]");
  if (pk) { st.pick = pk.dataset.techPick; ui.chatKey = ""; drawChat(); if (st.pick === "other") setTimeout(() => $("#tq-text")?.focus(), 20); return; }
  const sk = e.target.closest("[data-tech-style]");
  if (sk) { st.style = sk.dataset.techStyle; ui.chatKey = ""; drawChat(); return; }
  const sv = e.target.closest("[data-tech-svc]");
  if (sv) { pickService(st, sv.dataset.techSvc); ui.chatKey = ""; drawChat(); return; }
  const sd = e.target.closest("[data-tech-db]");
  if (sd) { st.db = sd.dataset.techDb; ui.chatKey = ""; drawChat(); return; }
  const sc = e.target.closest("[data-tech-cache]");
  if (sc) { st.cache = sc.dataset.techCache; ui.chatKey = ""; drawChat(); return; }
  if (e.target.closest("[data-tech-more]")) { st.more = true; ui.chatKey = ""; drawChat(); return; }
  const go = e.target.closest("[data-tech]");
  if (go) answerTech(go.dataset.tech === "go" ? st.pick : go.dataset.tech);
});
document.addEventListener("change", (e) => { if (ui.techAsk && e.target.matches("[data-tech-learn]")) ui.techAsk.state.learn = e.target.checked; });
document.addEventListener("input", (e) => {
  if (e.target.id !== "tq-text" || !ui.techAsk) return;
  ui.techAsk.state.text = e.target.value;
  const go = document.querySelector('[data-tech="go"]');
  if (go) go.disabled = !e.target.value.trim();
});

$("#composer").addEventListener("submit", (e) => { e.preventDefault(); sendAsk(); });
$("#ask").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendAsk(); }
});
$("#ask").addEventListener("input", () => {
  growAsk();
  if (ui.askError) ui.askError = "";
  drawComposer();
});
$("#stop").onclick = async () => {
  const run = ui.squad && ui.squad.run;
  if (!run || !run.id) return;
  if (Date.now() >= ui.stopArmed) {           // two clicks, so a stray one doesn't stop the team
    ui.stopArmed = Date.now() + 4000;
    drawComposer();
    setTimeout(drawComposer, 4100);
    return;
  }
  ui.stopArmed = 0;
  try {
    ui.askError = "";
    $("#ask-note").textContent = await invoke("stop_run", { runId: run.id });
  } catch (e) {
    ui.askError = String(e);
    drawComposer();
  }
};

$("#view-chat").addEventListener("scroll", () => {
  const v = $("#view-chat");
  const atBottom = v.scrollHeight - v.scrollTop - v.clientHeight < 40;
  ui.chatScrolled = !atBottom;
  if (atBottom) $("#jump").hidden = true;
});
$("#jump").onclick = () => { const v = $("#view-chat"); v.scrollTop = v.scrollHeight; $("#jump").hidden = true; };
$("#panel").addEventListener("click", (e) => {
  const cp = e.target.closest("[data-copy]");
  if (cp) { copyMessage(ui, cp); return; }
  const more = e.target.closest("[data-more]");
  if (more) {
    const id = more.dataset.more;
    ui.open.has(id) ? ui.open.delete(id) : ui.open.add(id);
    ui.chatScrolled = true;
    drawChat();
    return;
  }
  const ag = e.target.closest("#view-chat [data-agent], #crew [data-agent]");
  if (ag) show("agent", ag.dataset.agent);
});
// Elapsed times tick without redrawing the chat.
setInterval(() => {
  if (ui.mode !== "expanded") return;
  const now = Date.now();
  for (const el of document.querySelectorAll("[data-since]")) el.textContent = elapsed(Number(el.dataset.since), now);
}, 1000);

// ------------------------------------------------------------------ agent detail
function drawAgent() {
  const sq = ui.squad, box = $("#agent-detail");
  const a = sq && sq.agents.find((x) => x.id === ui.agent);
  if (!a) { box.innerHTML = `<p class="empty-note">This agent isn't in the squad any more.</p>`; return; }
  const tasks = sq.tasks.filter((t) => t.agent === a.id);
  const evs = eventsFor(sq, a).slice(-10).reverse();
  const live = Object.entries(ui.live).filter(([, v]) => v.role === a.id && v.text);
  box.innerHTML = `
    <div class="detail-head">${bot(a.color, a.state, { size: 48, label: a.name })}
      <div><h2>${esc(a.name)}</h2><p>${esc(a.summary || a.id)}</p></div></div>
    <dl class="kv">
      <dt>Status</dt><dd><span class="pill ${a.state}">${a.state}</span></dd>
      <dt>Current task</dt><dd>${esc(a.task) || "—"}</dd>
      <dt>Category</dt><dd style="text-transform:capitalize">${esc(a.team)}</dd>
      <dt>Tokens</dt><dd class="mono">${(a.tokens || 0).toLocaleString()} <span style="font-family:var(--sans);color:var(--muted)">${esc(KIND_LABEL[a.tokensKind] || "")}</span></dd>
      <dt>Share</dt><dd class="mono">${sq.metrics.tokensUsed ? ((100 * a.tokens) / sq.metrics.tokensUsed).toFixed(1) + "% of the run" : "—"}</dd>
      <dt>Role id</dt><dd class="mono">${esc(a.id)}</dd>
      ${a.updated ? `<dt>Updated</dt><dd class="mono">${esc(clock(a.updated))}</dd>` : ""}
    </dl>
    ${live.length ? `<div class="sub">Live output</div>${live.map(([id, v]) => `<pre class="live" aria-label="${esc(id)}">${esc(v.text)}</pre>`).join("")}` : ""}
    <div class="sub">Tasks</div>
    ${tasks.length ? `<ul class="tasks">${tasks.map((t) => `<li><code>${esc(t.id)}</code><span>${esc(t.title) || "—"}</span><span class="pill ${pillFor(t.status)}">${esc(t.status || "?")}</span>${t.reason ? `<span class="why">${esc(t.reason)}</span>` : ""}</li>`).join("")}</ul>`
      : `<p class="empty-note">No tasks for ${esc(a.name)} in this ${sq.kind === "app" ? "run" : "job"}.</p>`}
    <div class="sub">Activity</div>
    ${evs.length ? `<div class="feed" style="margin:0;border:0;padding:0"><ol>${evs.map((e) => `<li><time>${esc(clock(e.t))}</time><span title="${esc(e.msg)}">${esc(e.msg)}</span></li>`).join("")}</ol></div>`
      : `<p class="empty-note">Nothing recorded for ${esc(a.name)} yet.</p>`}`;
}

function pillFor(s) {
  if (/run|working/.test(s)) return "working";
  if (/queue|pending|ready|wait|approval|blocked/.test(s)) return "thinking";
  if (/fail|error/.test(s)) return "error";
  if (/done|verified|revised|succeeded|closed/.test(s)) return "done";
  return "idle";
}

// ------------------------------------------------------------------ settings
const form = $("#settings");
function fillSettings() {
  const s = ui.settings;
  for (const el of form.elements) {
    if (!el.name || !(el.name in s)) continue;
    if (el.type === "checkbox") el.checked = !!s[el.name];
    else if (document.activeElement !== el) el.value = s[el.name] ?? "";
  }
  form.elements.token_file.placeholder = ui.about.token_file_default || "";
  const feats = (ui.display && ui.display.features) || [];
  $("#features").innerHTML = (ui.display ? `<li class="ok"><i style="background:transparent"></i><div><b>Session</b><p>${esc(ui.display.session)}${ui.display.desktop ? ", " + esc(ui.display.desktop) : ""}, window via ${esc(ui.display.backend)}${ui.display.xwayland ? " (XWayland)" : ""}</p></div></li>` : "")
    + feats.map((f) => `<li class="${esc(f.status)}"><i></i><div><b>${esc(f.name)}</b>: ${esc(f.status)}<p>${esc(f.note)}</p></div></li>`).join("");
  $("#about").textContent = `Bubs Desktop ${ui.about.version || ""}. Settings in ${ui.about.settings_file || ""}`;
}

async function save(patch) {
  const err = $("#settings-error");
  try {
    ui.settings = await invoke("update_settings", { patch });
    err.hidden = true;
    applyLook();
  } catch (e) {
    err.textContent = String(e);
    err.hidden = false;
  }
  fillSettings();
}

form.addEventListener("change", (e) => {
  const el = e.target;
  if (!el.name) return;
  save({ [el.name]: el.type === "checkbox" ? el.checked : el.value.trim() });
});
form.addEventListener("submit", (e) => e.preventDefault());
$("#btn-reconnect").onclick = () => invoke("restart_connection");
$("#btn-quit").onclick = () => invoke("quit_app");
$("#btn-window").onclick = () => invoke("show_window");
$("#btn-reset-pos").onclick = async () => {
  await save({ default_position: form.elements.default_position.value });
  await invoke("set_mode", { mode: "reset" });
};

// ------------------------------------------------------------------ setting the Bubs app up
// Start or stop it, start it at login, pick the AI provider, model and spending limit, save a key. The
// key goes to Rust once, on Save, and is never shown again: the page only hears where a key comes from.
const { loadAppConfig, drawAppSetup } = aiSetup({ ui, $, invoke, redraw: () => drawAll() });

// ------------------------------------------------------------------ drawing
let frame = 0;
function drawPanel() {
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    drawConn();
    $("#panel .brand-bot").innerHTML = pip(ui.squad && ui.squad.working ? "working" : "awake", { size: 24 });
    if (ui.mode !== "expanded") return;
    drawCrew();
    drawTabMeta();
    drawTabHome();
    if (ui.view === "home") drawHome();
    else if (ui.view === "chats") drawChats();
    else if (ui.view === "result") drawResult();
    else if (ui.view === "chat") drawChat();
    else if (ui.view === "squad") drawSquad();
    else if (ui.view === "agent") drawAgent();
    else if (ui.view === "settings") fillSettings();
  });
}

function drawTabHome() {
  $("#tab-chats").hidden = !appAround();
  if (!appAround() && ui.view === "chats") { show("chat"); return; }
  const t = $("#tab-home"), many = projectList().length > 1;
  t.hidden = !many;
  const n = homeRows(projectList(), ui.approvals).filter((r) => r.state === "needs_you").length;
  t.querySelector(".cnt").textContent = n ? String(n) : "";
  if (!many && ui.view === "home") show("chat");
}

function drawAll() {
  drawMascot();
  drawPanel();
}

function takeSquad(p) {
  if (p.project !== ui.project) { ui.live = {}; ui.open = new Set(); ui.project = p.project; }
  ui.squad = normalize(p.kind, p.data);
}

// ------------------------------------------------------------------ wiring
async function start() {
  const snap = await invoke("snapshot");
  ui.settings = snap.settings;
  ui.display = snap.display;
  ui.about = { version: snap.version, token_file_default: snap.token_file_default, settings_file: snap.settings_file };
  if (snap.connection && snap.connection.state) ui.conn = snap.connection;
  if (snap.squad) takeSquad(snap.squad);
  if (snap.projects && Array.isArray(snap.projects.projects)) ui.projects = snap.projects;
  ui.appSetup = snap.app_setup || null;
  ui.engine = snap.engine || null;
  if (window.__BUBS_COMPOSITED__ === false || (snap.display && snap.display.composited === false)) document.body.classList.add("opaque");
  applyLook();
  applyMode({ mode: snap.mode, anchor: snap.anchor });
  drawAll();

  listen("bubs://projects", (p) => {
    const had = appAround();
    ui.projects = p;
    if (appAround() !== had) { refreshRuns(); if (ui.view === "settings") loadAppConfig(); }
    drawPanel(); drawMascot(); maybeNote();
  });
  listen("bubs://engine", (v) => { ui.engine = v; drawPanel(); if (ui.view === "settings") drawAppSetup(); });
  listen("bubs://app-setup", (v) => { ui.appSetup = v || null; ui.chatKey = ""; drawPanel(); });
  listen("bubs://squad", (p) => {
    takeSquad(p);
    if (ui.wantResult && ui.squad && ui.squad.run && ui.squad.run.ended_at) { ui.wantResult = false; if (ui.view === "chat") show("result"); }
    drawAll();
  });
  listen("bubs://connection", (c) => {
    ui.conn = c;
    if (c.state !== "online" && c.state !== "connecting") ui.live = {};
    drawAll();
  });
  listen("bubs://activity", (ev) => {
    ui.live = foldActivity(ui.live, ev);
    if (ev.type === "run_start") ui.live = {};
    if (ui.view === "agent" || ui.view === "chat") drawPanel();
  });
  listen("bubs://mode", (m) => { applyMode(m); drawMascot(); });
  listen("bubs://settings", (s) => { ui.settings = s; applyLook(); if (ui.view === "settings") fillSettings(); });
  listen("bubs://display", (d) => {
    ui.display = d;
    document.body.classList.toggle("opaque", d.composited === false);
    if (ui.view === "settings") fillSettings();
  });
  listen("bubs://open", (v) => show(v));
  listen("bubs://moved", endDrag);
  pollApprovals();
  refreshRuns();
}

start().catch((e) => {
  document.body.innerHTML = `<pre style="background:#fff;padding:8px;font:11px monospace">Bubs Desktop couldn't start: ${esc(e)}</pre>`;
});
