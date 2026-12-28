// The full Bubs window: chats at the side, the conversation in the middle, the team on the right. It draws
// what Rust sends (the same events and commands as Pip's panel) and asks Rust for changes. It holds no
// token and makes no network requests of its own. Requests go to Desktop's own engine.
import { normalize, fmtTokens, foldActivity } from "./squad.js";
import { bot, pip } from "./avatars.js";
import { buildChat, composerState, pendingChat, elapsed, taskPhase, shortTitle } from "./chat.js";
import { describeApproval, approvalCard } from "./approvals.js";
import { groupChats, chatOf, followUpOf, historyMessages, when } from "./chats.js";
import { makeRender, copyMessage, esc } from "./render.js";
import { aiSetup } from "./aisetup.js";
import { chatGroups, chatLine, teamRows, aiLabel, progressOf } from "./fullwin.js";
import { folderName } from "./approvals.js";
import { START_PROVIDERS, moreProviders, needsSetup, chatModels, pickModel, modelNote } from "./firstrun.js";
import { workspace } from "./workspace.js";

const T = window.__TAURI__;
const invoke = (cmd, args) => T.core.invoke(cmd, args);
const listen = (ev, fn) => T.event.listen(ev, (e) => fn(e.payload));
const $ = (s) => document.querySelector(s);

const ui = {
  squad: null, project: null, conn: { state: "connecting" }, settings: {}, projects: { projects: [] }, engine: null,
  appSetup: null, appCfg: null, appNote: "", appNoteErr: false, appOnline: false,
  runs: [], chats: [], chatId: null, turns: {}, loadingTurns: new Set(), runsSig: "",
  live: {}, open: new Set(), seen: new Set(), chatKey: "", chatScrolled: false,
  pending: null, sending: false, askError: "", stopArmed: 0, approvals: [], answering: new Set(),
  search: "", view: "chat", about: {},
  folderNew: "", folderFor: {}, picking: false,
  setup: { step: 1, provider: "", models: null, model: "", busy: false },
};
const R = makeRender(ui);
const { loadAppConfig, drawAppSetup } = aiSetup({ ui, $, invoke, redraw: () => drawAll() });
// Files and Preview: the chat on screen decides the folder (its last run's) and which files count as changed.
const chatRuns = () => { const c = currentChat(); return c ? c.runs.map((id) => ui.runs.find((r) => r.id === id)).filter(Boolean) : []; };
const ws = workspace({
  invoke, $,
  since: () => { const r = chatRuns()[0]; return r ? r.started_at || 0 : 0; },
  run: () => { const rs = chatRuns(); return rs.length ? rs[rs.length - 1].id : null; },
  onTab: () => {},
  dark: () => document.documentElement.dataset.theme === "dark",
});

// ------------------------------------------------------------------ look
const media = window.matchMedia("(prefers-color-scheme: dark)");
function applyLook() {
  const s = ui.settings;
  const dark = s.theme === "dark" || (s.theme !== "light" && media.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.documentElement.dataset.motion = s.animations || "full";
  ws.retheme();
}
media.addEventListener("change", applyLook);

// ------------------------------------------------------------------ which chat is on screen
const appProject = () => (ui.projects.projects || []).find((p) => p.kind === "app") || null;
const appSquad = () => (ui.squad && ui.squad.kind === "app" ? ui.squad : null);
function currentChat() {
  if (ui.chatId === "new") return null;
  if (ui.chatId) return ui.chats.find((c) => c.id === ui.chatId) || (ui.pending && ui.pending.chatId === ui.chatId ? { id: ui.chatId, title: ui.pending.goal, runs: [] } : null);
  const sq = appSquad();
  return sq && sq.run ? chatOf(ui.chats, sq.run.id) : ui.chats[0] || null;
}
function liveRunIn(chat) {
  const sq = appSquad();
  if (!sq || !sq.run || !sq.run.id || ui.chatId === "new") return null;
  return chat && chat.runs.includes(sq.run.id) ? sq.run.id : !ui.chatId && !chat ? sq.run.id : null;
}

// ------------------------------------------------------------------ runs and chats
let runsBusy = false;
async function refreshRuns() {
  if (runsBusy || !ui.appOnline) return;
  runsBusy = true;
  try {
    const runs = await invoke("list_runs");
    if (Array.isArray(runs)) {
      const sig = JSON.stringify(runs.map((r) => [r.id, r.status, r.after]));
      if (sig !== ui.runsSig) { ui.runsSig = sig; ui.runs = runs; ui.chats = groupChats(runs); ui.chatKey = ""; drawAll(); ws.refresh(); }
    }
  } catch { /* the engine went away for a moment; the list stays */ }
  runsBusy = false;
}
setInterval(refreshRuns, 3000);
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
  drawAll();
}
function followApp() {
  if (ui.projects.selected !== "app") invoke("select_project", { id: "app" }).catch(() => {});
}
function openChat(id) {
  ui.chatId = id;
  ui.chatKey = ""; ui.seen = new Set(); ui.chatScrolled = false; ui.askError = "";
  showView("chat");
  followApp();
  ws.refresh();
  setTimeout(() => $("#ask").focus(), 30);
}

const askedBefore = new Set();
async function pollApprovals() {
  try { ui.approvals = ui.appOnline ? (await invoke("list_approvals")) || [] : []; } catch { /* keep the last */ }
  // A new request for your OK: the taskbar marks the window, and the title says so, so it isn't missed.
  const fresh = ui.approvals.filter((a) => !askedBefore.has(a.id));
  for (const a of fresh) askedBefore.add(a.id);
  if (fresh.length) { invoke("need_attention").catch(() => {}); ui.chatKey = ""; drawAll(); }
  document.title = ui.approvals.length ? `(${ui.approvals.length}) Waiting for your OK · Bubs` : "Bubs";
  drawTeam();
}
setInterval(pollApprovals, 2000);

// ------------------------------------------------------------------ drawing: side
function drawSide() {
  $("#brand-pip").innerHTML = pip(appSquad() && appSquad().working ? "working" : "awake", { size: 30 });
  const cur = currentChat();
  const groups = chatGroups(ui.chats, ui.runs, ui.search, Date.now());
  const html = groups.map((g) => `<div class="group">${esc(g.label)}</div>` + g.chats.map((c) => {
    const l = chatLine(c, ui.runs, ui.approvals);
    return `<button type="button" class="c${cur && cur.id === c.id && ui.chatId !== "new" ? " on" : ""}" data-chat="${esc(c.id)}" title="${esc(c.title)}">
      <b>${esc(c.title)}</b><time>${esc(when(c.updated))}</time><small><i class="dot ${l.dot}"></i>${esc(l.text)}</small></button>`;
  }).join("")).join("") || `<p class="none">${ui.search ? "No chat matches that." : ui.appOnline ? "Your chats show up here. Each one keeps what was said, so a follow-up builds on the answer before it." : "Your chats show up here once Bubs is ready."}</p>`;
  const box = $("#chats");
  if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  const ai = aiLabel(ui.appSetup, ui.appCfg, ui.appOnline, ui.engine);
  const chip = $("#ai-chip");
  chip.className = "ai " + ai.cls;
  $("#ai-name").textContent = ai.name;
  $("#ai-limit").textContent = ai.limit;
  $("#chip-model-text").textContent = ai.short;
  $("#btn-settings").classList.toggle("on", ui.view === "settings");
}

// ------------------------------------------------------------------ drawing: the conversation
function drawBar(chat) {
  const sq = appSquad(), live = liveRunIn(chat);
  const title = ui.chatId === "new" || !chat ? "New chat" : chat.title;
  let meta = "";
  if (live && sq) {
    const m = sq.metrics, started = sq.run.started_at ? Date.parse(sq.run.started_at) : null;
    const over = !["running", "starting"].includes(sq.run.status);
    const parts = [];
    if (started) parts.push(over ? `Took ${elapsed(started, Date.parse(sq.run.ended_at) || Date.now())}` : `Started ${new Date(started).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })}, <span data-since="${started}">${elapsed(started)}</span> so far`);
    if (m.tokensUsed) parts.push(`${fmtTokens(m.tokensUsed)} tokens`);
    if (sq.run.cost_usd) parts.push(`$${Number(sq.run.cost_usd).toFixed(2)}`);
    meta = parts.join(", ");
  } else if (chat && chat.runs.length) {
    meta = `${chat.runs.length} message${chat.runs.length === 1 ? "" : "s"}, last ${when(chat.updated)}`;
  }
  const html = `${esc(title)}${meta ? `<small>${meta}</small>` : ""}`;
  const h = $("#title");
  if (h.dataset.html !== html) { h.innerHTML = html; h.dataset.html = html; }
  const faces = live && sq ? teamRows(sq).slice(0, 6).map((r) => `<span title="${esc(r.name)}">${r.id === "manager" ? pip(r.face, { size: 26 }) : bot(r.color, r.face, { size: 24 })}</span>`).join("") : "";
  if ($("#faces").dataset.html !== faces) { $("#faces").innerHTML = faces; $("#faces").dataset.html = faces; }
}

const IDEAS = ["Write a launch plan for my bakery", "Check this plan for mistakes", "Draft a landing page for a cafe"];
function welcome() {
  const ready = ui.appOnline;
  return `<li class="empty-note welcome"><div class="wpip">${pip("awake", { size: 84 })}</div>
    <b>${ready ? "What should the team work on?" : "Bubs is getting ready"}</b>
    ${ready ? "Pip, the Captain, reads your request, makes a plan and hands the tasks to the team. Their work shows up here as it happens, and follow-ups in the same chat build on the answers before them."
      : esc((ui.engine && ui.engine.note) || "Bubs is starting its engine. This takes a few seconds.")}
    ${ready ? `<div class="ideas">${IDEAS.map((t) => `<button type="button" data-idea="${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}</li>`;
}

function drawChat() {
  const list = $("#chat");
  const chat = currentChat();
  drawBar(chat);
  drawComposer();
  const sq = appSquad();
  if (ui.pending && ui.pending.id && sq && sq.run && sq.run.id === ui.pending.id) ui.pending = null;
  const liveId = liveRunIn(chat);
  if (chat) loadTurns(chat, liveId);
  const earlier = chat ? historyMessages(chat.runs.map((id) => ui.turns[id] || null).filter((t) => t && t.id !== liveId), liveId) : [];
  const mine = ui.pending && (ui.pending.chatId || null) === (ui.chatId === "new" ? "new" : chat ? chat.id : ui.chatId || null);
  const now = mine ? pendingChat(ui.pending.goal, ui.pending.at) : liveId && sq ? buildChat(sq, ui.live).messages : [];
  const shown = [...earlier, ...now].filter((m) => m.kind !== "assign");
  if (!shown.length) {
    const loading = chat && chat.runs.some((id) => !ui.turns[id] && id !== liveId);
    const html = loading ? `<li class="empty-note">Opening the chat…</li>` : welcome();
    if (list.dataset.html !== html) { list.innerHTML = html; list.dataset.html = html; }
    ui.chatKey = "";
    return;
  }
  const key = JSON.stringify(shown.map((m) => [m.id, m.kind, m.text, m.tool, m.tokens, m.at, m.status, m.items && m.items.map((i) => i.phase).join()])) + [...ui.open].join() + ui.approvals.map((a) => a.id).join() + [...ui.answering].join();
  if (key === ui.chatKey) return;
  ui.chatKey = key;
  list.dataset.html = "";
  const view = $("#conv");
  const atBottom = view.scrollHeight - view.scrollTop - view.clientHeight < 60;
  const fresh = shown.filter((m) => !ui.seen.has(m.id));
  list.innerHTML = shown.map((m, i) => R.msgHTML(m, shown[i - 1])).join("");
  for (const m of shown) if (m.history) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("history");
  if (ui.seen.size) for (const m of fresh) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("enter");
  for (const m of shown) ui.seen.add(m.id);
  if (atBottom || !ui.chatScrolled) { view.scrollTop = view.scrollHeight; $("#jump").hidden = true; }
  else if (fresh.length) $("#jump").hidden = false;
}

// ------------------------------------------------------------------ the folder a chat works in
// Every chat saves its files in one folder you pick. A new chat asks on its first message (or when you
// click the folder chip); follow-ups keep the chat's folder. The page only ever holds the path.
function chatFolder() {
  const chat = ui.chatId === "new" ? null : currentChat();
  if (!chat) return ui.folderNew || "";
  return ui.folderFor[chat.id] || chat.folder || "";
}
async function pickFolder() {
  if (ui.picking) return "";
  ui.picking = true;
  try {
    const start = chatFolder() || ui.settings.last_folder || null;
    const got = await invoke("pick_folder", { start });
    if (!got) return "";
    const chat = ui.chatId === "new" ? null : currentChat();
    if (chat) ui.folderFor[chat.id] = got; else ui.folderNew = got;
    if (got !== ui.settings.last_folder) invoke("update_settings", { patch: { last_folder: got } }).then((v) => { ui.settings = v; }).catch(() => {});
    ui.askError = "";
    return got;
  } catch (e) { ui.askError = String(e); return ""; }
  finally { ui.picking = false; drawComposer(); }
}
function drawFolder() {
  const f = chatFolder(), chip = $("#chip-folder");
  chip.classList.toggle("unset", !f);
  const html = f ? `Saves in <b>${esc(folderName(f))}</b>` : "Choose a folder";
  const t = $("#chip-folder-text");
  if (t.dataset.html !== html) { t.innerHTML = html; t.dataset.html = html; }
  chip.title = f ? `The team saves this chat's files in ${f}. Click to pick another folder.` : "Pick the folder where the team saves this chat's files.";
}

// ------------------------------------------------------------------ the message box
function ctx() {
  const app = appProject(), sq = appSquad(), chat = currentChat();
  const appRun = sq && sq.run && ["running", "starting"].includes(sq.run.status) ? sq.run.id : null;
  return { appOnline: ui.appOnline, appBusy: app ? app.state === "running" || app.state === "needs_you" : !!appRun,
    setup: ui.appSetup, engine: ui.settings.engine === "builtin" ? (ui.engine || { state: "starting" }) : null,
    otherChat: !!(appRun && (ui.chatId === "new" || !(chat && chat.runs.includes(appRun)))) };
}
// Pip's panel speaks of "the Bubs app"; here it's all Bubs.
const plain = (t) => String(t || "").replace(/The Bubs app/g, "Bubs").replace(/the Bubs app/g, "Bubs");
function drawComposer() {
  const c = composerState({ state: ui.appOnline ? "online" : "offline", kind: "app" }, appSquad(), ui.sending, ctx());
  const ask = $("#ask");
  ask.disabled = !c.enabled;
  ask.placeholder = plain(c.placeholder);
  $("#send").disabled = !c.enabled || !ask.value.trim();
  const note = $("#ask-note");
  note.textContent = ui.askError || plain(c.mode === "ready" && !c.action ? "Enter sends it to the Captain. Shift+Enter starts a new line." : c.note);
  note.classList.toggle("err", !!ui.askError);
  const stop = $("#stop");
  stop.hidden = !c.canStop;
  const armed = c.canStop && Date.now() < ui.stopArmed;
  stop.textContent = armed ? "Stop it? Click again" : "Stop";
  stop.classList.toggle("armed", armed);
  const act = $("#ask-action");
  act.hidden = c.action !== "setup";
  act.textContent = "Set up the AI";
  const lim = ui.appCfg && Number(ui.appCfg.run_cost_limit);
  $("#chip-limit").hidden = !lim;
  $("#chip-limit").textContent = lim ? `Up to $${lim.toFixed(2)} a request` : "";
  drawFolder();
}
function growAsk() {
  const ask = $("#ask");
  ask.style.height = "auto";
  ask.style.height = Math.min(ask.scrollHeight, 220) + "px";
}
async function sendAsk() {
  const ask = $("#ask"), goal = ask.value.trim();
  if (!goal || ui.sending || !composerState({ state: "online", kind: "app" }, appSquad(), false, ctx()).enabled) return;
  const chat = currentChat();
  const after = ui.chatId === "new" ? null : followUpOf(chat, ui.runs);
  const chatId = ui.chatId === "new" || !chat ? "new" : chat.id;
  // Ask where the files go before the first message of a chat; the words stay in the box meanwhile.
  let folder = chatFolder();
  if (!folder) {
    folder = await pickFolder();
    if (!folder) { ui.askError = "Pick a folder where the team can save this chat's work, then send again."; drawComposer(); return; }
  }
  ui.sending = true; ui.askError = "";
  ui.pending = { goal, at: Date.now(), id: null, chatId };
  ui.chatScrolled = false;
  ask.value = ""; growAsk();
  drawAll();
  followApp();
  try {
    const id = await invoke("start_run", { goal, after, folder });
    if (ui.pending) {
      ui.pending.id = id;
      if (chatId === "new") { ui.pending.chatId = id; ui.chatId = id; ui.folderFor[id] = folder; ui.folderNew = ""; } else ui.chatId = chatId;
    }
    refreshRuns();
  } catch (e) {
    ui.pending = null;
    ask.value = goal; growAsk();       // give the words back, so nothing typed is lost
    ui.askError = plain(String(e));
  } finally {
    ui.sending = false; ui.chatKey = "";
    drawAll();
  }
}

// ------------------------------------------------------------------ drawing: the team
function drawTeam() {
  const sq = appSquad(), chat = currentChat(), live = liveRunIn(chat);
  const p = progressOf(live ? sq : null);
  const prog = p ? `<b>${esc(p.head)}</b><span>${esc(p.sub)}</span><div class="pbar ${p.cls}"><i style="width:${p.pct}%"></i></div>`
    : `<p class="quiet">${ui.appOnline ? "Send a request, and the plan and who's on each part show up here." : "Waiting for Bubs to be ready."}</p>`;
  if ($("#prog").dataset.html !== prog) { $("#prog").innerHTML = prog; $("#prog").dataset.html = prog; }
  const rows = live && sq ? teamRows(sq) : [];
  const mates = rows.map((r) => `<div class="mate ${r.cls}"><span>${r.id === "manager" ? pip(r.face, { size: 28 }) : bot(r.color, r.face, { size: 26 })}</span><div><b>${esc(r.name)}</b><small>${esc(r.line)}</small></div></div>`).join("")
    || `<p class="quiet">Pip picks the teammates for each request.</p>`;
  if ($("#mates").dataset.html !== mates) { $("#mates").innerHTML = mates; $("#mates").dataset.html = mates; }
  const asks = ui.approvals.map((a) => approvalCard(describeApproval(a, sq ? sq.agents : []), esc, ui.answering.has(a.id))).join("");
  if ($("#asks").dataset.html !== asks) { $("#asks").innerHTML = asks; $("#asks").dataset.html = asks; }
  $("#pip-card").innerHTML = $("#pip-card").innerHTML || pip("awake", { size: 34 });
}
async function answer(id, allow, forRun = false) {
  ui.answering.add(id); drawTeam();
  try { await invoke("answer_approval", { id, allow, forRun }); ui.approvals = ui.approvals.filter((a) => a.id !== id); }
  catch (err) { ui.askError = String(err); }
  ui.answering.delete(id); ui.chatKey = "";
  drawAll();
}

// ------------------------------------------------------------------ first start: AI, key, model
// Opens by itself while the AI isn't set up (the demo model, or a provider with no key) until it's done
// or skipped. Every step is one choice; the model comes from the list the key can use.
const su = ui.setup;
function wantSetup() {
  return ui.appOnline && !ui.settings.welcomed && needsSetup(ui.appCfg);
}
function provOf(name) { return ((ui.appCfg && ui.appCfg.providers) || []).find((p) => p.name === name) || null; }
function drawSetup() {
  const show = ui.view === "setup";
  $("#setup-view").hidden = !show;
  document.body.classList.toggle("setup", show);
  if (!show) return;
  $("#setup-pip").innerHTML = $("#setup-pip").innerHTML || pip("awake", { size: 64 });
  const p = provOf(su.provider);
  const keyStep = !!(p && p.needs_key);
  for (const li of document.querySelectorAll("#setup-steps li")) {
    const n = Number(li.dataset.s);
    li.hidden = n === 2 && su.provider && !keyStep;
    li.className = n === su.step ? "on" : n < su.step ? "done" : "";
  }
  for (const el of document.querySelectorAll(".setup-card .step")) el.hidden = Number(el.dataset.step) !== su.step;
  const provs = (ui.appCfg && ui.appCfg.providers) || [];
  const tile = (name, label, line) => {
    const pp = provs.find((x) => x.name === name);
    if (!pp) return "";
    const has = pp.needs_key && pp.key !== "missing" ? `<span class="has">Key saved</span>` : "";
    return `<button type="button" class="tile${su.provider === name ? " on" : ""}" data-prov="${esc(name)}"><b>${esc(label)}</b><small>${esc(line)}</small>${has}</button>`;
  };
  const tiles = START_PROVIDERS.map(([n, l, d]) => tile(n, l, d)).join("");
  if ($("#setup-providers").dataset.html !== tiles) { $("#setup-providers").innerHTML = tiles; $("#setup-providers").dataset.html = tiles; }
  const more = moreProviders(provs).map((x) => tile(x.name, x.name, x.needs_key ? "Needs its key." : "No key needed.")).join("")
    + tile("mock", "Offline demo", "No AI: shows how Bubs works.");
  if ($("#setup-more").dataset.html !== more) { $("#setup-more").innerHTML = more; $("#setup-more").dataset.html = more; }
  $("#setup-prov-name").textContent = START_PROVIDERS.find(([n]) => n === su.provider)?.[1] || su.provider;
  $("#setup-key-page").innerHTML = p && p.key_page ? `Get one at <code>${esc(p.key_page)}</code>.` : "";
  if (p && p.key !== "missing" && su.step === 2) $("#setup-key").placeholder = "A key is saved. Paste a new one, or press Continue to keep it.";
  else $("#setup-key").placeholder = "Paste the key here";
  // models
  const sel = $("#setup-model"), typed = $("#setup-model-typed");
  const list = su.models && su.models.ok ? chatModels(su.models.models) : [];
  const opts = list.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  if (sel.dataset.html !== opts) { sel.innerHTML = opts; sel.dataset.html = opts; if (su.model) sel.value = su.model; }
  sel.hidden = !list.length;
  typed.hidden = !(su.models && !list.length);
  $("#setup-model-note").textContent = su.step === 3 ? modelNote(su.models && su.models.ok ? { ...su.models, models: list } : su.models) : "";
  const lim = $("#setup-limit");
  if (!lim.dataset.touched) lim.value = String(Number(ui.appCfg && ui.appCfg.run_cost_limit) || 0.5);
  $("#setup-back").hidden = su.step === 1;
  const next = $("#setup-next");
  next.hidden = su.step === 1;
  next.disabled = su.busy || (su.step === 3 && !((list.length && sel.value) || typed.value.trim()));
  next.textContent = su.busy ? "One moment…" : su.step === 3 ? "Start using Bubs" : "Continue";
}
function openSetup() {
  su.step = 1; su.provider = ""; su.models = null; su.model = ""; su.busy = false;
  $("#setup-key-err").textContent = "";
  showView("setup");
}
async function loadModels() {
  su.models = null; drawSetup();
  try { su.models = await invoke("provider_models", { provider: su.provider }); }
  catch (e) { su.models = { ok: false, models: [], detail: String(e) }; }
  const p = provOf(su.provider);
  su.model = pickModel(chatModels(su.models.models), ui.appCfg && ui.appCfg.provider === su.provider ? ui.appCfg.model : "", p && p.default_model);
  $("#setup-model").dataset.html = "";
  drawSetup();
}
async function setupChoose(name) {
  su.provider = name;
  const p = provOf(name);
  if (name === "mock") { await setupFinish(); return; }
  if (p && p.needs_key) { su.step = 2; drawSetup(); setTimeout(() => $("#setup-key").focus(), 30); return; }
  su.step = 3; await loadModels();
}
async function setupNext() {
  if (su.busy) return;
  if (su.step === 2) {
    const el = $("#setup-key"), key = el.value.trim(), p = provOf(su.provider);
    $("#setup-key-err").textContent = "";
    if (!key && !(p && p.key !== "missing")) { $("#setup-key-err").textContent = "Paste the key first."; return; }
    su.busy = true; drawSetup();
    try {
      if (key) { el.value = ""; await invoke("save_key", { provider: su.provider, key }); ui.appCfg = await invoke("app_config"); }
      su.step = 3; su.busy = false;
      await loadModels();
      if (su.models && !su.models.ok) { su.step = 2; $("#setup-key-err").textContent = `That key didn't work: ${su.models.detail || "the provider refused it"}. Check it and paste it again.`; }
    } catch (e) { $("#setup-key-err").textContent = String(e); }
    su.busy = false; drawSetup();
    return;
  }
  if (su.step === 3) await setupFinish();
}
async function setupFinish() {
  su.busy = true; drawSetup();
  const sel = $("#setup-model"), typed = $("#setup-model-typed");
  const model = su.provider === "mock" ? "" : (!sel.hidden && sel.value) || typed.value.trim();
  try {
    const patch = { provider: su.provider, model };
    if (su.provider !== "mock") patch.run_cost_limit = Math.max(0, Number($("#setup-limit").value) || 0);
    ui.appCfg = { ...ui.appCfg, ...(await invoke("set_app_config", { patch })) };
    ui.settings = await invoke("update_settings", { patch: { welcomed: true } });
    try { ui.appSetup = (await invoke("snapshot")).app_setup || ui.appSetup; } catch { /* the next event brings it */ }
    showView("chat");
  } catch (e) { $("#setup-key-err").textContent = ""; $("#setup-model-note").textContent = String(e); }
  su.busy = false; drawSetup();
}
$("#setup-providers").addEventListener("click", (e) => { const b = e.target.closest("[data-prov]"); if (b) setupChoose(b.dataset.prov); });
$("#setup-more").addEventListener("click", (e) => { const b = e.target.closest("[data-prov]"); if (b) setupChoose(b.dataset.prov); });
$("#setup-next").onclick = setupNext;
$("#setup-back").onclick = () => { const p = provOf(su.provider); su.step = su.step === 3 && p && p.needs_key ? 2 : 1; drawSetup(); };
$("#setup-skip").onclick = async () => { try { ui.settings = await invoke("update_settings", { patch: { welcomed: true } }); } catch { /* shown again next time */ } showView("chat"); };
$("#setup-key").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); setupNext(); } });
$("#setup-model").addEventListener("change", (e) => { su.model = e.target.value; drawSetup(); });
$("#setup-model").addEventListener("dblclick", () => setupNext());
$("#setup-model-typed").addEventListener("input", drawSetup);
$("#setup-limit").addEventListener("input", (e) => { e.target.dataset.touched = "1"; });
$("#btn-rerun-setup").onclick = () => openSetup();

// ------------------------------------------------------------------ settings
const form = $("#settings");
function fillSettings() {
  const s = ui.settings;
  for (const el of form.elements) {
    if (!el.name || !(el.name in s)) continue;
    if (el.type === "checkbox") el.checked = !!s[el.name];
    else if (document.activeElement !== el) el.value = s[el.name] ?? "";
  }
  $("#ext-url").hidden = s.engine !== "external";
  const e = ui.engine || {};
  const src = { bundled: "the engine inside Bubs Desktop", installed: "the Bubs app installed on this computer", dev: "a development engine" }[e.source] || "";
  $("#engine-state").innerHTML = s.engine === "external" ? `<span class="dot"></span>Requests go to the Bubs app at ${esc(s.backend_url)}.`
    : `<span class="dot"></span><b>${esc({ running: "Running", starting: "Starting…", restarting: "Restarting…", missing: "Missing", off: "Off" }[e.state] || "Checking…")}</b>${src ? ` on ${esc(src)}` : ""}. ${esc(e.state === "running" ? "" : e.note || "")}`;
  $("#engine-state").className = "app-state " + (s.engine === "external" ? (ui.appOnline ? "on" : "off") : e.state === "running" ? "on" : "off");
  $("#about").textContent = `Bubs Desktop ${ui.about.version || ""}. Settings in ${ui.about.settings_file || ""}`;
  $("#home-dir").textContent = ui.about.home || "~/.bubs";
}
async function save(patch) {
  const err = $("#settings-error");
  try { ui.settings = await invoke("update_settings", { patch }); err.hidden = true; applyLook(); }
  catch (e) { err.textContent = String(e); err.hidden = false; }
  fillSettings();
}
form.addEventListener("change", (e) => {
  const el = e.target;
  if (!el.name) return;
  save({ [el.name]: el.type === "checkbox" ? el.checked : el.value.trim() });
});
form.addEventListener("submit", (e) => e.preventDefault());
function showView(v) {
  ui.view = v;
  document.body.classList.toggle("settings", v === "settings");
  $("#settings-view").hidden = v !== "settings";
  drawSetup();
  if (v === "settings") { fillSettings(); loadAppConfig(); }
  drawAll();
}

// ------------------------------------------------------------------ wiring
let frame = 0;
function drawAll() {
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    if (!ui.setupShown && ui.view === "chat" && wantSetup()) { ui.setupShown = true; openSetup(); return; }
    drawSide();
    if (ui.view === "chat") drawChat();
    drawTeam();
    if (ui.view === "settings") fillSettings();
    if (ui.view === "setup") drawSetup();
  });
}
function takeSquad(p) {
  if (!p || p.kind !== "app") return;
  if (p.project !== ui.project) { ui.live = {}; ui.project = p.project; }
  ui.squad = normalize(p.kind, p.data);
}

$("#btn-new").onclick = () => openChat("new");
$("#chats").addEventListener("click", (e) => { const b = e.target.closest("[data-chat]"); if (b) openChat(b.dataset.chat); });
$("#search").addEventListener("input", (e) => { ui.search = e.target.value; drawSide(); });
$("#btn-settings").onclick = () => showView(ui.view === "settings" ? "chat" : "settings");
$("#btn-close-settings").onclick = () => showView("chat");
$("#ai-chip").onclick = () => showView("settings");
$("#chip-model").onclick = () => showView("settings");
$("#ask-action").onclick = () => openSetup();
$("#chip-folder").onclick = () => pickFolder();
$("#btn-pip").onclick = () => invoke("show_pip");
$("#btn-quit").onclick = () => invoke("quit_app");
$("#composer").addEventListener("submit", (e) => { e.preventDefault(); sendAsk(); });
$("#ask").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendAsk(); } });
$("#ask").addEventListener("input", () => { growAsk(); if (ui.askError) ui.askError = ""; drawComposer(); });
$("#stop").onclick = async () => {
  const sq = appSquad(), run = sq && sq.run;
  if (!run || !run.id) return;
  if (Date.now() >= ui.stopArmed) { ui.stopArmed = Date.now() + 4000; drawComposer(); setTimeout(drawComposer, 4100); return; }
  ui.stopArmed = 0;
  try { ui.askError = ""; $("#ask-note").textContent = await invoke("stop_run", { runId: run.id }); }
  catch (e) { ui.askError = String(e); drawComposer(); }
};
$("#conv").addEventListener("scroll", () => {
  const v = $("#conv"), atBottom = v.scrollHeight - v.scrollTop - v.clientHeight < 60;
  ui.chatScrolled = !atBottom;
  if (atBottom) $("#jump").hidden = true;
});
$("#jump").onclick = () => { const v = $("#conv"); v.scrollTop = v.scrollHeight; $("#jump").hidden = true; };
document.addEventListener("click", (e) => {
  const more = e.target.closest("[data-more]");
  if (more) { const id = more.dataset.more; ui.open.has(id) ? ui.open.delete(id) : ui.open.add(id); ui.chatScrolled = true; ui.chatKey = ""; drawChat(); return; }
  const cp = e.target.closest("[data-copy]");
  if (cp) { copyMessage(ui, cp); return; }
  const ans = e.target.closest("[data-answer]");
  if (ans) { answer(ans.dataset.id, ans.dataset.answer !== "skip", ans.dataset.answer === "run"); return; }
  const idea = e.target.closest("[data-idea]");
  if (idea) { const a = $("#ask"); a.value = idea.dataset.idea; growAsk(); drawComposer(); a.focus(); }
});
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") { e.preventDefault(); openChat("new"); }
  if ((e.ctrlKey || e.metaKey) && e.key === ",") { e.preventDefault(); showView("settings"); }
  if (e.key === "Escape" && ui.view === "settings") showView("chat");
});
setInterval(() => {
  const now = Date.now();
  for (const el of document.querySelectorAll("[data-since]")) el.textContent = elapsed(Number(el.dataset.since), now);
}, 1000);
void taskPhase; void shortTitle;

async function start() {
  const snap = await invoke("snapshot");
  ui.settings = snap.settings;
  ui.about = { version: snap.version, settings_file: snap.settings_file, home: snap.bubs_home };
  if (snap.connection) ui.conn = snap.connection;
  if (snap.projects && Array.isArray(snap.projects.projects)) ui.projects = snap.projects;
  if (snap.squad) takeSquad(snap.squad);
  ui.appSetup = snap.app_setup || null;
  ui.appOnline = !!snap.app_online;
  ui.engine = snap.engine || null;
  applyLook();
  drawAll();
  listen("bubs://projects", (p) => { ui.projects = p; drawAll(); });
  listen("bubs://squad", (p) => { takeSquad(p); drawAll(); });
  listen("bubs://activity", (ev) => { ui.live = foldActivity(ui.live, ev); if (ev.type === "run_start") ui.live = {}; drawAll(); });
  listen("bubs://connection", (c) => { ui.conn = c; drawAll(); });
  listen("bubs://settings", (s) => { ui.settings = s; applyLook(); drawAll(); });
  listen("bubs://engine", (v) => { ui.engine = v; if (v.state !== "running") ui.appOnline = false; drawAll(); if (ui.view === "settings") drawAppSetup(); });
  listen("bubs://app-setup", (v) => {
    ui.appSetup = v || null;
    const was = ui.appOnline;
    ui.appOnline = !!v;
    if (ui.appOnline && !was) { refreshRuns(); loadAppConfig(); pollApprovals(); followApp(); }
    ui.chatKey = "";
    drawAll();
  });
  if (ui.appOnline) { refreshRuns(); loadAppConfig(); pollApprovals(); followApp(); }
  setTimeout(() => $("#ask").focus(), 100);
}
start().catch((e) => {
  document.body.innerHTML = `<pre style="padding:16px;font:12px monospace">Bubs couldn't start: ${esc(e)}</pre>`;
});
