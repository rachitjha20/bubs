// Bubs Desktop page. Draws what Rust sends (squad, connection, mode, settings, display report) and asks
// Rust for changes. It holds no token and makes no network requests of its own.
import { normalize, eventsFor, fmtTokens, KIND_LABEL, foldActivity, teamColor } from "./squad.js";
import { bot } from "./avatars.js";
import { buildChat, composerState, pendingChat, elapsed, taskPhase } from "./chat.js";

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
  projects: { selected: null, auto: true, projects: [] }, menuOpen: false,
};

// ------------------------------------------------------------------ theme and motion
const media = window.matchMedia("(prefers-color-scheme: dark)");
function applyLook() {
  const s = ui.settings;
  const dark = s.theme === "dark" || (s.theme !== "light" && media.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.dataset.motion = s.animations || "full";
}
media.addEventListener("change", applyLook);

// ------------------------------------------------------------------ mascot
const mascot = $("#mascot");
function drawMascot() {
  const sq = ui.squad;
  const cap = sq && sq.agents.find((a) => a.id === "manager");
  const st = ui.conn.state !== "online" ? "idle" : sq && sq.working ? "working" : cap ? cap.state : "idle";
  mascot.querySelector(".mascot-bot").innerHTML = bot("#FF7043", st === "done" ? "idle" : st, { size: 64 });
  // Other projects count too: the mascot works while any of them runs, and its badge counts any that need you.
  const others = ((ui.projects && ui.projects.projects) || []).filter((p) => p.id !== ui.project);
  const busyElsewhere = others.filter((p) => p.state === "running").length;
  const waitingElsewhere = others.filter((p) => p.state === "needs_you").length;
  mascot.classList.toggle("busy", !!(ui.conn.state === "online" && ((sq && sq.working) || busyElsewhere)));
  for (const c of ["online", "offline", "error", "connecting"]) mascot.classList.toggle(c, ui.conn.state === c);
  const badge = mascot.querySelector(".badge");
  const n = (sq ? sq.attention.count : 0) + waitingElsewhere;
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
$("#conn").onclick = () => (projectList().length > 1 ? setMenu(!ui.menuOpen) : show("settings"));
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

function applyMode(info) {
  ui.mode = info.mode;
  ui.anchor = info.anchor || null;
  const expanded = info.mode === "expanded";
  document.body.className = document.body.className.replace(/\bmode-\w+/g, "").trim() + " mode-" + info.mode;
  panel.classList.remove("closing");
  panel.hidden = !expanded;
  if (expanded) {
    const a = ui.anchor || { right: true, bottom: true };
    panel.style.setProperty("--origin", `${a.right ? "100%" : "0%"} ${a.bottom ? "100%" : "0%"}`);
    // The resize grip goes in the corner away from the screen edges the panel is anchored to.
    $("#grip").dataset.corner = (a.bottom ? "n" : "s") + (a.right ? "w" : "e");
    panel.style.animation = "none"; void panel.offsetWidth; panel.style.animation = "";
    drawPanel();
  }
}

function show(view, agentId) {
  if (view === "squad" || view === "chat") ui.tab = view;
  if (view === "back") view = ui.tab;
  ui.view = view;
  if (agentId) ui.agent = agentId;
  $("#tabs").hidden = view !== "chat" && view !== "squad";
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.classList.toggle("on", b.dataset.tab === view);
    b.setAttribute("aria-pressed", String(b.dataset.tab === view));
  }
  $("#view-chat").hidden = view !== "chat";
  $("#view-squad").hidden = view !== "squad";
  $("#view-agent").hidden = view !== "agent";
  $("#view-settings").hidden = view !== "settings";
  if (view === "settings") fillSettings();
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
  el.setAttribute("aria-expanded", String(ui.menuOpen));
  const state = c.state === "online" ? (c.live ? "connected, live" : "connected") : c.state;
  el.title = [proj && proj.path, `${kind}: ${state}`, c.kind === "app" && c.url, c.version && `version ${c.version}`, c.message].filter(Boolean).join("\n");
  el.setAttribute("aria-label", `${text}, ${state}${others > 0 ? `, ${others} more project${others === 1 ? "" : "s"}` : ""}`);
}
function drawProjectMenu() {
  const menu = $("#proj-menu"), list = projectList();
  menu.hidden = !ui.menuOpen;
  if (!ui.menuOpen) return;
  const sel = currentProject();
  const item = (p) => {
    const [cls, word] = PROJECT_STATE[p.state] || PROJECT_STATE.idle;
    const label = p.state === "running" && p.tasks_total ? `${p.tasks_done} of ${p.tasks_total}` : word;
    const sub = p.state === "finished" && p.ended_at ? `Finished ${ago(p.ended_at)}` : p.goal || p.path || "";
    return `<button type="button" role="menuitemradio" aria-checked="${sel && sel.id === p.id}" class="pm-item${sel && sel.id === p.id ? " on" : ""}" data-project="${esc(p.id)}">
      <b>${esc(p.name)}</b><small>${esc(sub)}</small><span class="st ${cls}">${esc(label)}</span></button>`;
  };
  const live = list.filter((p) => p.state !== "finished" && p.state !== "idle"), rest = list.filter((p) => !live.includes(p));
  menu.innerHTML = live.map(item).join("") + (live.length && rest.length ? `<hr>` : "") + rest.map(item).join("")
    + `<label class="pm-auto"><input type="checkbox" data-auto ${ui.projects.auto ? "checked" : ""}><span>Follow whichever project is working</span></label>`;
}
function ago(ms) {
  const s = Math.max(0, (Date.now() - ms) / 1000);
  return s < 90 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : new Date(ms).toLocaleDateString();
}
function setMenu(open) { ui.menuOpen = open && projectList().length > 1; drawConn(); drawProjectMenu(); }
$("#proj-menu").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-project]");
  if (b) {
    ui.projects = { ...ui.projects, selected: b.dataset.project, auto: false };
    ui.chatKey = ""; ui.seen = new Set(); ui.live = {};
    setMenu(false);
    try { await invoke("select_project", { id: b.dataset.project }); } catch (err) { ui.askError = String(err); }
    drawAll();
  }
});
$("#proj-menu").addEventListener("change", async (e) => {
  if (!e.target.matches("[data-auto]")) return;
  const auto = e.target.checked;
  ui.projects = { ...ui.projects, auto };
  try { await invoke("select_project", { id: auto ? null : (currentProject() || {}).id ?? null }); } catch (err) { ui.askError = String(err); }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ui.menuOpen) { setMenu(false); $("#conn").focus(); } });
document.addEventListener("pointerdown", (e) => { if (ui.menuOpen && !e.target.closest("#proj-menu, #conn")) setMenu(false); });

// ------------------------------------------------------------------ the crew
// Everyone on this run (the Captain, then each task's owner, in plan order), with their state on the
// avatar: a turning ring while they work, a tick when done, a coral mark when they need you.
const CHECK = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M2 5.2 4.1 7.3 8 3" fill="none" stroke="#fff" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const BANG = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M5 2.2v3.4" stroke="#fff" stroke-width="1.7" stroke-linecap="round"/><circle cx="5" cy="7.7" r=".95" fill="#fff"/></svg>`;
const CROSS = `<svg viewBox="0 0 10 10" aria-hidden="true"><path d="M3 3l4 4M7 3 3 7" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></svg>`;
const PHASE_FACE = { active: "working", done: "done", failed: "error", waiting: "thinking", queued: "idle", stopped: "idle" };
function avatar(a, phase, size = 26) {
  const mark = phase === "done" ? `<span class="tick">${CHECK}</span>` : phase === "waiting" ? `<span class="tick wait">${BANG}</span>`
    : phase === "failed" ? `<span class="tick bad">${CROSS}</span>` : "";
  return `<span class="av" data-phase="${phase}" style="--c:${esc(a.color)}">${bot(a.color, PHASE_FACE[phase] || "idle", { size })}${mark}</span>`;
}
function agentPhase(a, sq) {
  const mine = sq.tasks.filter((t) => t.agent === a.id).map((t) => taskPhase(t.status));
  for (const p of ["active", "waiting", "failed", "queued", "done"]) if (mine.includes(p)) return p === "queued" && mine.includes("done") ? "active" : p;
  return a.state === "working" || a.state === "thinking" ? "active" : a.state === "done" ? "done" : a.state === "error" ? "failed" : "queued";
}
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

function timeOf(at) {
  return at ? new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }) : "";
}

const TEAM_LABEL = { lead: "Lead", core: "Core", strategy: "Strategy", product: "Product", engineering: "Engineering",
  growth: "Growth", operations: "Operations", ops: "Operations", custom: "Your role" };
const roleLabel = (a) => TEAM_LABEL[a.team] || (a.team ? a.team[0].toUpperCase() + a.team.slice(1) : "");

// A little Markdown, escaped first: headings, bullets, **bold** and `code`. Nothing else is interpreted.
function md(text) {
  return esc(text).split("\n").map((line) => {
    let l = line.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
    const h = l.match(/^#{1,6}\s+(.*)$/);
    if (h) return `<span class="md-h">${h[1]}</span>`;
    const li = l.match(/^\s*[-*]\s+(.*)$/);
    if (li) return `<span class="md-li">${li[1]}</span>`;
    return l;
  }).join("\n");
}

// A result shows its first lines; "Show work" opens the rest.
function clampBlock(id, text, cls, lines, label = "Show work") {
  const open = ui.open.has(id);
  const long = text.length > lines * 52 || text.split("\n").length > lines;
  return `<div class="${cls}${long && !open ? " clamped" : ""}" style="--lines:${lines}">${md(text.trim())}</div>`
    + (long ? `<button type="button" class="more" data-more="${esc(id)}" aria-expanded="${open}">${open ? "Show less" : label}</button>` : "");
}

const agentOf = (id) => (ui.squad.agents.find((x) => x.id === id)) || { id, name: id, color: "#9C9381", state: "idle", team: "custom" };
const mention = (a) => `<button type="button" class="at" data-agent="${esc(a.id)}" style="--c:${esc(a.color)}">@${esc(a.name)}</button>`;
const tokText = (n, soFar) => (n ? `<span class="num">${fmtTokens(n)}</span> tokens${soFar ? " so far" : ""}` : "");
function foot(...parts) {
  const p = parts.filter(Boolean);
  return p.length ? `<div class="m-foot">${p.map((x) => `<span>${x}</span>`).join("")}</div>` : "";
}

function planBody(m) {
  const done = m.items.filter((it) => it.phase === "done").length;
  const owners = [...new Map(m.items.map((it) => [it.agent.id, it.agent])).values()];
  const right = (it) => {
    const t = ui.squad.tasks.find((x) => x.id === it.id) || {};
    if (it.phase === "done" && t.started && t.ended) return `<span class="num">${elapsed(t.started, t.ended)}</span>`;
    if (it.phase === "active" && t.started) return `<span class="num" data-since="${t.started}">${elapsed(t.started)}</span>`;
    return { waiting: "needs you", failed: "failed", stopped: "stopped", queued: "next" }[it.phase] || "";
  };
  return `<p>${esc(m.text)} Handing out to ${owners.map(mention).join(" ")}.</p>
    <div class="plan"><div class="plan-head"><span>Plan</span><span>${done} of ${m.items.length} done</span></div>
    <ol>${m.items.map((it) => `<li class="${it.phase}"><span class="mark" aria-label="${PHASE_LABEL[it.phase]}">${it.phase === "done" ? CHECK : it.phase === "waiting" ? BANG : it.phase === "failed" ? CROSS : ""}</span>
      <span class="p-title">${esc(it.title || it.id)}</span>
      <button type="button" class="p-who" data-agent="${esc(it.agent.id)}" title="${esc(it.agent.name)}" aria-label="${esc(it.agent.name)}">${bot(it.agent.color, PHASE_FACE[it.phase], { size: 16 })}</button>
      <span class="p-r">${right(it)}</span></li>`).join("")}</ol></div>`;
}

const PHASE_LABEL = { active: "working", done: "done", failed: "failed", waiting: "needs you", queued: "waiting", stopped: "stopped" };

function msgBody(m) {
  switch (m.kind) {
    case "request": return `<div class="bubble">${esc(m.text)}</div>`;
    case "plan": return planBody(m);
    case "start": return `<p class="event">Started <span class="task-ref">${esc(taskTitle(m.task))}</span>${/attempt/.test(m.text) ? `, ${esc(m.text.match(/attempt \d+/)[0])}` : ""}</p>`;
    case "progress": return `${m.tool ? `<p class="tool">Using ${esc(m.tool)}</p>` : ""}
        ${m.note ? `<p class="note">${esc(m.note)}</p>` : ""}
        ${m.text ? `<p class="stream">${esc(m.text.slice(-360))}<span class="caret"></span></p>` : `<div class="typing" aria-label="working"><i></i><i></i><i></i></div>`}
        ${foot(m.since ? `Working for <span data-since="${m.since}">${elapsed(m.since)}</span>` : "", tokText(m.tokens, true))}`;
    case "done": return `<p><span class="ok">Done</span>${m.title && !m.text ? `: ${esc(m.title)}` : ""}</p>
        ${m.text ? clampBlock(m.id, m.text, "work", 4) : ""}${foot(tokText(m.tokens))}`;
    case "failed": return `<p class="bad">${esc(m.text)}</p>${foot(tokText(m.tokens))}`;
    case "attention": return `<div class="ask"><p>${esc(m.text)}</p></div>`;
    case "stopped": return `<p class="muted">${esc(m.text)}</p>`;
    case "final": return `<div class="final-card ${esc(m.status)}"><p class="summary">${esc(m.summary)}</p>
        ${m.text ? clampBlock(m.id, m.text, "work", 10, "Show the whole answer") : m.reason ? `<p class="muted">${esc(m.reason)}</p>` : ""}</div>`;
    default: return `<p>${esc(m.text)}${m.typing ? ` <span class="typing inline"><i></i><i></i><i></i></span>` : ""}</p>`;
  }
}
function taskTitle(id) {
  const t = ui.squad && ui.squad.tasks.find((x) => x.id === id);
  return t && t.title ? t.title : id;
}

function msgHTML(m, prev) {
  if (m.from === "you") {
    return `<li class="msg you" data-id="${esc(m.id)}">${msgBody(m)}<div class="m-meta"><span class="num">${timeOf(m.at)}</span></div></li>`;
  }
  const a = agentOf(m.from);
  const cont = prev && prev.from === m.from && prev.kind !== "request";
  const phase = m.kind === "progress" ? "active" : m.kind === "failed" ? "failed" : m.kind === "done" ? "done"
    : m.kind === "attention" ? "waiting" : m.kind === "start" ? "active" : "queued";
  return `<li class="msg ${m.from === "manager" ? "captain" : "agent"} k-${m.kind}${cont ? " cont" : ""}" data-id="${esc(m.id)}">
    <button type="button" class="m-av" data-agent="${esc(a.id)}" aria-label="${esc(a.name)}" tabindex="-1">${cont ? "" : avatar(a, m.kind === "progress" ? "active" : m.kind === "done" ? "done" : m.kind === "failed" ? "failed" : "queued")}</button>
    <div class="m-main">
      ${cont ? "" : `<div class="m-head"><button type="button" class="m-name" data-agent="${esc(a.id)}">${esc(a.name)}</button>
        <span class="m-role">${esc(roleLabel(a))}</span><span class="m-at num">${timeOf(m.at)}</span></div>`}
      ${msgBody(m)}
    </div></li>`;
}

function drawChat() {
  const list = $("#chat");
  const sq = ui.squad;
  drawComposer();
  if (!sq) { list.innerHTML = `<li class="empty-note">${offlineHelp()}</li>`; ui.chatKey = ""; return; }
  if (ui.pending && ui.pending.id && sq.run && sq.run.id === ui.pending.id) ui.pending = null;
  const { messages } = ui.pending
    ? { messages: pendingChat(ui.pending.goal, ui.pending.at) }
    : buildChat(sq, ui.live);
  // The plan lists who has each task, so the Captain's one-by-one hand-offs aren't repeated.
  const shown = messages.filter((m) => m.kind !== "assign");
  if (!shown.length) {
    ui.chatKey = "";
    list.innerHTML = `<li class="empty-note"><b>Nothing to show yet.</b>${sq.kind === "app" ? "Type a request below. The Captain reads it, makes a plan and hands the tasks out, and the team's work shows up here as it happens."
      : "Ask Claude with /bubs and the team's conversation shows up here as it works."}</li>`;
    return;
  }
  const key = JSON.stringify(shown.map((m) => [m.id, m.kind, m.text, m.tool, m.tokens, m.at, m.status, m.items && m.items.map((i) => i.phase).join()])) + [...ui.open].join();
  if (key === ui.chatKey) return;          // nothing new: leave the DOM (and any text selection) alone
  ui.chatKey = key;
  const view = $("#view-chat");
  const atBottom = view.scrollHeight - view.scrollTop - view.clientHeight < 40;
  const fresh = shown.filter((m) => !ui.seen.has(m.id));
  list.innerHTML = shown.map((m, i) => msgHTML(m, shown[i - 1])).join("");
  if (ui.seen.size) for (const m of fresh) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("enter");
  for (const m of shown) ui.seen.add(m.id);
  if (atBottom || !ui.chatScrolled) { view.scrollTop = view.scrollHeight; $("#jump").hidden = true; }
  else if (fresh.length) $("#jump").hidden = false;
}

// ------------------------------------------------------------------ the message box
function drawComposer() {
  const c = composerState(ui.conn, ui.squad, ui.sending);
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
}

function growAsk() {
  const ask = $("#ask");
  ask.style.height = "auto";
  ask.style.height = Math.min(ask.scrollHeight, 110) + "px";
}

async function sendAsk() {
  const ask = $("#ask"), goal = ask.value.trim();
  if (!goal || ui.sending || !composerState(ui.conn, ui.squad).enabled) return;
  ui.sending = true;
  ui.askError = "";
  ui.pending = { goal, at: Date.now(), id: null };
  ui.chatScrolled = false;
  ask.value = "";
  growAsk();
  drawChat();
  try {
    const id = await invoke("start_run", { goal });
    if (ui.pending) ui.pending.id = id;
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
$("#btn-reset-pos").onclick = async () => {
  await save({ default_position: form.elements.default_position.value });
  await invoke("set_mode", { mode: "reset" });
};

// ------------------------------------------------------------------ drawing
let frame = 0;
function drawPanel() {
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    drawConn();
    $("#panel .brand-bot").innerHTML = bot("#FF7043", ui.squad && ui.squad.working ? "working" : "idle", { size: 20 });
    if (ui.mode !== "expanded") return;
    drawCrew();
    drawProjectMenu();
    drawTabMeta();
    if (ui.view === "chat") drawChat();
    else if (ui.view === "squad") drawSquad();
    else if (ui.view === "agent") drawAgent();
    else if (ui.view === "settings") fillSettings();
  });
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
  if (window.__BUBS_COMPOSITED__ === false || (snap.display && snap.display.composited === false)) document.body.classList.add("opaque");
  applyLook();
  applyMode({ mode: snap.mode, anchor: snap.anchor });
  drawAll();

  listen("bubs://projects", (p) => { ui.projects = p; if (!projectList().length) ui.menuOpen = false; drawPanel(); drawMascot(); });
  listen("bubs://squad", (p) => { takeSquad(p); drawAll(); });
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
}

start().catch((e) => {
  document.body.innerHTML = `<pre style="background:#fff;padding:8px;font:11px monospace">Bubs Desktop couldn't start: ${esc(e)}</pre>`;
});
