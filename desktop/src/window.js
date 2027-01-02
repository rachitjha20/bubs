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
import { shrink, picNote, cantSee, MAX_PICTURES } from "./pictures.js";
import { skillsPage } from "./skillsview.js";
import { jobsPage } from "./jobsview.js";
import { findSkills } from "./skillfind.js";
import { TEAM_COLORS, hashColor } from "./squad.js";
import { techCard, answerFor, firstPick, STYLES, pickService } from "./techask.js";
import { servicesPanel, keysPayload, liveReady, shownProviders } from "./services.js";
import { browserCard, runOfFinal, shotsOf } from "./browsercard.js";
import { changesCard, undoNote } from "./changescard.js";
import { raceCard, pickNote } from "./racecard.js";
import { publishCard, hostingPart, pressBody, fixGoal, isBusy } from "./publishcard.js";
import { githubCard, githubPart, sendBody, textChanged } from "./githubcard.js";
import { PROJECT_COLORS, RUN_ASK, defaultPermissions, permsSummary, splitChats, repliesIn, replyCounts, canReply, keepTitle, roleWords } from "./clubs.js";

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
  bt: {}, btShots: {}, btState: {}, btLoading: new Set(), btVer: 0,
  ch: {}, chDiff: {}, chOpen: {}, chState: {}, chLoading: new Set(),
  race: {}, raceSt: {}, raceLoading: new Set(), raceOffer: false, raceOn: false,
  pub: {}, pubRv: {}, pubForm: {}, pubLoading: new Set(), hosting: null, hostState: {},
  gh: {}, ghRv: {}, ghForm: {}, ghLoading: new Set(), ghAcc: null, ghAccState: {},
  folderNew: "", folderFor: {}, picking: false,
  setup: { step: 1, provider: "", models: null, model: "", busy: false },
  appProjects: [], newIn: null, openProj: new Set(), pj: null, kn: null, replyTo: null, replySending: false,
  voice: null, rec: false, voiceBusy: false, voiceNote: "", kept: new Set(),
  techAsk: null, skills: [], memOffers: [], memDraft: {}, memKept: null,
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
  // A part picked in the preview: its picture goes on the message box; with words and "Send", it goes now.
  point: async (pic, words, send) => {
    if (!addPicture(pic)) return false;
    if (words) { const a = $("#ask"); a.value = (a.value.trim() ? a.value.trimEnd() + "\n" : "") + words; growAsk(); }
    if (send) await sendAsk(); else $("#ask").focus();
    return true;
  },
  // The green marks: what the newest of this chat's requests that changed the file did to it (the undo view's diff).
  diffFor: async (path) => {
    for (const r of [...chatRuns()].reverse()) {
      if (!(r.id in ui.ch)) { try { ui.ch[r.id] = await invoke("run_changes", { runId: r.id }); } catch { ui.ch[r.id] = null; } }
      const f = ui.ch[r.id] && (ui.ch[r.id].files || []).find((x) => x.path === path);
      if (f && f.text && !f.undone && f.change !== "deleted") {
        const d = await invoke("change_diff", { runId: r.id, path });
        return d && d.text ? d.diff || "" : null;
      }
    }
    return null;
  },
  hasChanges: (path) => chatRuns().some((r) => ui.ch[r.id] && (ui.ch[r.id].files || []).some((x) => x.path === path)),
  // "See changes": the chat's change view, opened on that file, scrolled into sight.
  seeChanges: (path) => {
    const r = [...chatRuns()].reverse().find((x) => ui.ch[x.id] && (ui.ch[x.id].files || []).some((f) => f.path === path));
    if (!r) return;
    if (!(ui.chOpen[r.id] && ui.chOpen[r.id].has(path))) toggleChangedFile(r.id, path);
    setTimeout(() => document.querySelector(`[data-chrun="${CSS.escape(r.id)}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" }), 60);
  },
  // "Ask the team": the words go into the box and are sent as this chat's next message.
  ask: (text) => { const a = $("#ask"); a.value = text; growAsk(); drawComposer(); sendAsk(); },
});

// The Skills page (app 2.0.0b45): every teammate's skills, which ones this chat used, your own.
const sk = skillsPage({
  invoke, $,
  avatar: (r) => bot(TEAM_COLORS[r.team] || hashColor(r.id), "idle", { size: 30 }),
  pip: pip("awake", { size: 34 }),
  chatRuns: () => chatRuns().map((r) => r.id),
  onError: (m) => { ui.askError = plain(m); drawComposer(); },
});
// The Jobs page (app 2.0.0b63): requests Bubs starts by itself at set times, inside their own cost limits.
const jb = jobsPage({
  invoke, root: $("#jobs-body"),
  projects: () => (ui.appProjects || []).map((p) => ({ id: p.id, name: p.name })),
  openRun: (id) => { const c = (ui.chats || []).find((x) => x.runs.includes(id)); openChat(c ? c.id : id); },
  onError: () => {},
});
// Find more skills (tabs on the Skills page): suggestions come from the current chat's latest request.
const sf = findSkills({
  invoke, $,
  project: () => { const p = currentProject(); return p ? { id: p.id, name: p.name } : null; },
  projects: () => ui.appProjects,
  lastGoal: () => { const r = chatRuns(), c = currentChat(); return (r.length && r[r.length - 1].goal) || (c && c.title) || ""; },
  pip: pip("awake", { size: 30 }),
  onError: (m) => { ui.askError = plain(m); drawComposer(); },
});

// ------------------------------------------------------------------ pictures with a request (app 2.0.0b49)
// Pasted, dropped or picked pictures, and parts pointed at in the preview. Shown as data: URLs (the
// window's CSP), sent with the request; the chat keeps them with the run.
ui.pics = [];
ui.picSup = null;
ui.picEst = null;
ui.runPics = {};          // run id -> [{file, label, pointed, url}] once loaded, or "loading"
function addPicture(p) {
  if (ui.pics.length >= MAX_PICTURES) { ui.askError = `Up to ${MAX_PICTURES} pictures go with one message.`; drawComposer(); return false; }
  ui.pics.push(p);
  picsChanged();
  return true;
}
async function addFiles(files) {
  for (const f of [...files || []]) {
    if (!f.type.startsWith("image/")) { ui.askError = `${f.name} isn't a picture.`; continue; }
    try { const p = await shrink(f); addPicture({ ...p, name: "Picture", pointed: null }); }
    catch (e) { ui.askError = plain(String(e.message || e)); }
  }
  drawComposer();
}
async function picsChanged() {
  drawPics();
  if (!ui.pics.length) return;
  try { if (!ui.picSup) ui.picSup = await invoke("picture_support"); } catch { ui.picSup = null; }
  try {
    const sizes = ui.pics.filter((p) => p.w).map((p) => ({ w: p.w, h: p.h }));
    ui.picEst = sizes.length ? await invoke("picture_estimate", { sizes }) : null;
  } catch { ui.picEst = null; }
  drawPics();
}
function drawPics() {
  const box = $("#atts");
  box.hidden = !ui.pics.length;
  box.innerHTML = ui.pics.map((p, i) => {
    const pt = p.pointed;
    const sub = pt ? (pt.file ? `${pt.file}${pt.line ? `, line ${pt.line}` : ""}` : pt.page || "Pointed at") : p.w ? `${p.w} × ${p.h}` : "Picture";
    return `<div class="att${pt ? " pt" : ""}"><img src="${esc(p.url)}" alt=""><div><b>${esc(p.name)}</b><small>${esc(sub)}</small></div><button type="button" class="x" data-unpic="${i}" aria-label="Remove ${esc(p.name)}" title="Remove">×</button></div>`;
  }).join("");
  const warn = cantSee(ui.picSup, ui.pics.length);
  const cn = $("#cant-note");
  cn.hidden = !warn;
  cn.innerHTML = warn ? `<span>${esc(warn)}</span><button type="button" data-open-settings="ai">Change AI</button>` : "";
  drawComposer();
}
function picsBody() {
  return ui.pics.map((p) => ({ data: String(p.url).split(",")[1] || "", name: p.name, ...(p.pointed ? { pointed: p.pointed } : {}) }));
}
$("#pic-file").addEventListener("change", (e) => { addFiles(e.target.files); e.target.value = ""; });
$("#atts").addEventListener("click", (e) => { const b = e.target.closest("[data-unpic]"); if (b) { ui.pics.splice(Number(b.dataset.unpic), 1); picsChanged(); } });
$("#ask").addEventListener("paste", (e) => {
  const items = [...((e.clipboardData && e.clipboardData.items) || [])].filter((i) => i.kind === "file" && i.type.startsWith("image/"));
  if (!items.length) return;
  e.preventDefault();
  (async () => { for (const i of items) { try { const p = await shrink(i.getAsFile()); addPicture({ ...p, name: "Screenshot", pointed: null }); } catch (err) { ui.askError = plain(String(err.message || err)); drawComposer(); } } })();
});
{
  const box = $("#ask-box");
  box.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); box.classList.add("drop"); } });
  box.addEventListener("dragleave", () => box.classList.remove("drop"));
  box.addEventListener("drop", (e) => { box.classList.remove("drop"); const fs = [...e.dataTransfer.files]; if (!fs.length) return; e.preventDefault(); addFiles(fs.filter((f) => f.type.startsWith("image/"))); });
}
// A run's pictures above its message in the chat: loaded once per run, as data: URLs from Rust.
function runOfMsg(m) {
  const h = /^h-([0-9a-f]{12})-goal$/.exec(m.id || "");
  if (h) return h[1];
  if (m.id === "goal") { const rs = chatRuns(); return rs.length ? rs[rs.length - 1].id : null; }
  return null;
}
async function loadRunPics(rid) {
  ui.runPics[rid] = "loading";
  let list = [];
  try { list = ((await invoke("run_pictures", { runId: rid })) || {}).pictures || []; } catch { list = []; }
  const out = [];
  for (const m of list.slice(0, MAX_PICTURES)) {
    try { out.push({ ...m, url: await invoke("run_picture", { runId: rid, name: m.file }) }); } catch { /* gone: left out */ }
  }
  ui.runPics[rid] = out;
  if (out.length) { ui.chatKey = ""; drawChat(); }
}
ui.msgPics = (m) => {
  if (m.id === "pending-goal") {
    const p = ui.pending && ui.pending.pics;
    return p && p.length ? `<div class="pics">${p.map((x) => `<img src="${esc(x.url)}" alt="${esc(x.name)}" class="${x.pointed ? "pt" : ""}">`).join("")}</div>` : "";
  }
  const rid = runOfMsg(m);
  if (!rid) return "";
  const got = ui.runPics[rid];
  if (got === undefined) { loadRunPics(rid); return ""; }
  if (!Array.isArray(got) || !got.length) return "";
  return `<div class="pics">${got.map((x) => `<img src="${esc(x.url)}" alt="${esc(x.label || "Picture")}" title="${esc(x.label || "Picture")}${x.pointed && x.pointed.file ? " · " + esc(x.pointed.file) : ""}" class="${x.pointed ? "pt" : ""}" data-zoompic="1">`).join("")}</div>`;
};
document.addEventListener("click", (e) => {
  const z = e.target.closest("[data-zoompic]");
  if (z) document.body.insertAdjacentHTML("beforeend", `<div class="bt-zoom" role="dialog" aria-label="Picture"><img alt="" src="${esc(z.src)}"></div>`);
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
      const sig = JSON.stringify(runs.map((r) => [r.id, r.status, r.after, r.project, r.reply_run]));
      if (sig !== ui.runsSig) { ui.runsSig = sig; ui.runs = runs; ui.chats = groupChats(runs); ui.chatKey = ""; drawAll(); ws.refresh(); refreshSkills(); }
    }
  } catch { /* the engine went away for a moment; the list stays */ }
  runsBusy = false;
}
setInterval(refreshRuns, 3000);

// ------------------------------------------------------------------ projects
async function refreshProjects() {
  if (!ui.appOnline) return;
  if (!ui.raceOffer) drawRaceSettings();          // the race switch appears once the app says the setting is on
  try {
    const list = await invoke("app_projects");
    if (Array.isArray(list) && JSON.stringify(list) !== JSON.stringify(ui.appProjects)) { ui.appProjects = list; drawAll(); }
  } catch { /* an older engine has no projects; the rail shows chats only */ }
}
setInterval(refreshProjects, 10000);
const projectById = (id) => ui.appProjects.find((p) => p.id === id) || null;
/** The project the chat on screen belongs to, or the one a new chat is being started in. */
function currentProject() {
  if (ui.chatId === "new") return projectById(ui.newIn);
  const c = currentChat();
  return c && c.project ? projectById(c.project) : null;
}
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
  if (fresh.length) {
    const a = fresh[0], s = String(a.summary || "").replace(/\s*\((write|external|destructive|financial|read)\)$/, "");
    const path = a.detail && typeof a.detail === "object" && a.detail.path ? ` ${a.detail.path}` : "";
    invoke("need_attention", { title: "Bubs is waiting for your OK", body: `${s}${path}`.trim().slice(0, 200) }).catch(() => {});
    ui.chatKey = ""; drawAll();
  }
  document.title = ui.approvals.length ? `(${ui.approvals.length}) Waiting for your OK · Bubs` : "Bubs";
  drawTeam();
}
setInterval(pollApprovals, 2000);

// ------------------------------------------------------------------ drawing: side
function drawSide() {
  $("#brand-pip").innerHTML = pip(appSquad() && appSquad().working ? "working" : "awake", { size: 30 });
  const cur = currentChat(), curProj = currentProject();
  const { by, loose } = splitChats(ui.chats, ui.appProjects);
  const chatBtn = (c, inner) => {
    const l = chatLine(c, ui.runs, ui.approvals);
    return `<button type="button" class="c${inner ? " in" : ""}${cur && cur.id === c.id && ui.chatId !== "new" ? " on" : ""}" data-chat="${esc(c.id)}" title="${esc(c.title)}">
      <b>${esc(c.title)}</b><time>${esc(when(c.updated))}</time><small><i class="dot ${l.dot}"></i>${esc(l.text)}</small></button>`;
  };
  const words = ui.search.toLowerCase().trim();
  const projHTML = ui.appProjects.map((p) => {
    const chats = chatGroups(by.get(p.id) || [], ui.runs, ui.search, Date.now()).flatMap((g) => g.chats);
    if (words && !p.name.toLowerCase().includes(words) && !chats.length) return "";
    const open = ui.openProj.has(p.id) || (curProj && curProj.id === p.id) || (words && chats.length);
    const n = (by.get(p.id) || []).length;
    return `<div class="proj${open ? " open" : ""}${curProj && curProj.id === p.id ? " here" : ""}">
      <button type="button" class="p-head" data-proj="${esc(p.id)}" aria-expanded="${open ? "true" : "false"}"><i style="background:${esc(p.color)}"></i><b>${esc(p.name)}</b><small>${n} chat${n === 1 ? "" : "s"}</small></button>
      ${open ? `<button type="button" class="p-sub" data-know="${esc(p.id)}"><svg viewBox="0 0 20 20" aria-hidden="true"><rect x="4" y="3.5" width="12" height="13" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M7 7.5h6M7 10.5h6M7 13.5h3.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>Shared knowledge: ${p.items} item${p.items === 1 ? "" : "s"}</button>
        <button type="button" class="p-sub" data-svcproj="${esc(p.id)}"><svg viewBox="0 0 20 20" aria-hidden="true"><rect x="3.5" y="5" width="13" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M3.5 8.5h13" stroke="currentColor" stroke-width="1.5"/></svg>Services: payment, email and WhatsApp keys</button>
        <button type="button" class="p-sub" data-newin="${esc(p.id)}"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 5v10M5 10h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>New chat in ${esc(p.name)}</button>
        ${chats.map((c) => chatBtn(c, true)).join("")}
        <button type="button" class="p-sub quiet" data-editproj="${esc(p.id)}">Project settings</button>` : ""}
    </div>`;
  }).join("");
  const groups = chatGroups(loose, ui.runs, ui.search, Date.now());
  const chatsHTML = groups.map((g) => `<div class="group">${esc(g.label)}</div>` + g.chats.map((c) => chatBtn(c, false)).join("")).join("");
  const html = (ui.appOnline ? `<div class="group">Projects</div>${projHTML}<button type="button" class="newproj" id="btn-newproj"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 5v10M5 10h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>New project</button>` : "")
    + (chatsHTML ? `<div class="group big">Chats</div>${chatsHTML}` : `<p class="none">${ui.search ? "No chat matches that." : ui.appOnline ? "Your chats show up here. Each one keeps what was said, so a follow-up builds on the answer before it. A project groups chats that share a folder and what the team should know." : "Your chats show up here once Bubs is ready."}</p>`);
  const box = $("#chats");
  if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  const ai = aiLabel(ui.appSetup, ui.appCfg, ui.appOnline, ui.engine);
  const chip = $("#ai-chip");
  chip.className = "ai " + ai.cls;
  $("#ai-name").textContent = ai.name;
  $("#ai-limit").textContent = ai.limit;
  $("#chip-model-text").textContent = ai.short;
  $("#btn-settings").classList.toggle("on", ui.view === "settings");
  $("#btn-skills").classList.toggle("on", ui.view === "skills");
  $("#btn-jobs").classList.toggle("on", ui.view === "jobs");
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
  const proj = currentProject();
  if (proj) {
    const f = chatFolder();
    meta = [f ? `Saves in ${esc(folderName(f))}` : "", proj.items ? `uses the project's ${proj.items} knowledge item${proj.items === 1 ? "" : "s"}` : "", meta].filter(Boolean).join(" · ");
  }
  const html = `${proj ? `<span class="crumb"><i style="background:${esc(proj.color)}"></i>${esc(proj.name)}</span>` : ""}${esc(title)}${meta ? `<small>${meta}</small>` : ""}`;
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
  const asking = mine && ui.techAsk && ui.techAsk.pendingAt === ui.pending.at;
  const now = mine ? pendingChat(ui.pending.goal, ui.pending.at).slice(0, asking ? 1 : 2) : liveId && sq ? buildChat(sq, ui.live).messages : [];
  const shown = [...earlier, ...now].filter((m) => m.kind !== "assign");
  if (!shown.length) {
    const loading = chat && chat.runs.some((id) => !ui.turns[id] && id !== liveId);
    const html = loading ? `<li class="empty-note">Opening the chat…</li>` : welcome();
    if (list.dataset.html !== html) { list.innerHTML = html; list.dataset.html = html; }
    ui.chatKey = "";
    return;
  }
  const key = JSON.stringify([ui.btVer, ui.replyTo && ui.replyTo.mid, ui.replySending, [...ui.kept], asking && ui.techAsk.state, ui.skills.map((k) => k.id + k.status), ui.memOffers.map((o) => o.id), Object.entries(ui.memDraft).map(([r, d]) => [r, d.busy, d.error, d.off, d.every])]) + JSON.stringify(shown.map((m) => [m.id, m.kind, m.text, m.tool, m.tokens, m.at, m.status, m.items && m.items.map((i) => i.phase).join()])) + [...ui.open].join() + ui.approvals.map((a) => a.id).join() + [...ui.answering].join();
  if (key === ui.chatKey) return;
  ui.chatKey = key;
  list.dataset.html = "";
  const view = $("#conv");
  const atBottom = view.scrollHeight - view.scrollTop - view.clientHeight < 60;
  const fresh = shown.filter((m) => !ui.seen.has(m.id));
  list.innerHTML = shown.map((m, i) => R.msgHTML(m, shown[i - 1])).join("")
    + (asking ? `<li class="msg captain tq-li" data-id="tech-ask"><span class="m-av">${pip("awake", { size: 28 })}</span><div class="m-main"><div class="m-head"><b class="m-name">Pip</b><span class="m-role">before the team starts</span></div>${techCard(ui.techAsk.q, ui.techAsk.state, esc)}</div></li>` : "")
    + learnedCards(chat, liveId) + memoryCards(chat, liveId);
  for (const m of shown) if (m.history) list.querySelector(`[data-id="${CSS.escape(m.id)}"]`)?.classList.add("history");
  // A reply stays with the message it's about: drawn indented, saying whose part it changes.
  const reps = repliesIn(chat, ui.runs);
  for (const [rid, to] of reps) {
    for (const part of ["goal", "final"]) list.querySelector(`[data-id="h-${CSS.escape(rid)}-${part}"]`)?.classList.add("nested");
    const g = list.querySelector(`[data-id="h-${CSS.escape(rid)}-goal"]`) || (rid === liveId ? list.querySelector(`[data-id="goal"]`) : null);
    if (g && !g.querySelector(".re")) g.insertAdjacentHTML("afterbegin", `<span class="re">Reply about ${esc(replyWho(to))}</span>`);
  }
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
  const proj = currentProject();
  if (!chat) return ui.folderNew || (proj && proj.folder) || "";
  return ui.folderFor[chat.id] || chat.folder || (proj && proj.folder) || "";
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

// ------------------------------------------------------------------ replies and keeping a message
function replyWho(to) {
  const t = ui.turns[to.run];
  const sq = appSquad();
  const task = sq && sq.run && sq.run.id === to.run ? sq.tasks.find((x) => x.id === to.task) : null;
  const a = task && sq.agents.find((x) => x.id === task.agent);
  return a ? `${a.name}'s part` : t || to.role ? roleWords(to.role) : "an earlier part";
}
function liveRunId() {
  const sq = appSquad();
  return sq && sq.run ? sq.run.id : null;
}
ui.msgTools = (m) => {
  if (ui.view !== "chat") return "";
  const sq = appSquad(), run = liveRunId();
  const running = !!(sq && sq.run && ["running", "starting"].includes(sq.run.status));
  let out = "";
  if (canReply(m, run, running)) {
    const n = replyCounts(repliesIn(currentChat(), ui.runs)).get(`${run}/${m.task}`) || 0;
    out += `<button type="button" class="copy" data-reply="${esc(m.task)}" data-run="${esc(run)}" data-mid="${esc(m.id)}"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8 5 3.5 9.5 8 14M4 9.5h7.5a5 5 0 0 1 5 5v1" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Reply${n ? ` (${n})` : ""}</span></button>`;
  }
  const proj = currentProject();
  const text = ui.copies && ui.copies.get(m.id);
  if (proj && text && ["done", "final"].includes(m.kind) && !m.typing) {
    const kept = ui.kept.has(`${proj.id}/${m.id}`);
    out += `<button type="button" class="copy keep${kept ? " done" : ""}" data-keep="${esc(m.id)}" ${kept ? "disabled" : ""}><svg viewBox="0 0 20 20" aria-hidden="true"><rect x="4" y="3.5" width="12" height="13" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M7 7.5h6M7 10.5h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg><span>${kept ? "In project knowledge" : "Add to project knowledge"}</span></button>`;
  }
  return out;
};
ui.msgAfter = (m) => {
  const brid = ui.view === "chat" ? runOfFinal(m, liveRunId()) : null;
  if (brid) {
    if (ui.bt[brid] === undefined) loadBrowserTest(brid);
    const chat = currentChat();
    const last = chat && (chat.last || chat.runs[chat.runs.length - 1]);
    // A race (app 2.0.0b64): its card, and the changes of the copy that reached the folder, not of racer A's copy.
    const run = ui.runs.find((x) => x.id === brid);
    const raceId = run && run.race && run.race_side === "a" ? run.race : null;
    if (raceId && ui.race[raceId] === undefined) loadRace(raceId);
    const rc = raceId ? ui.race[raceId] : null;
    const chRid = raceId ? (rc && rc.applied_set) || null : brid;
    if (chRid && ui.ch[chRid] === undefined) loadChanges(chRid);
    return (raceId ? raceCard(rc, ui.raceSt[raceId], esc) : "")
      + browserCard(brid, ui.bt[brid], ui.btShots[brid], { ...(ui.btState[brid] || {}), canFinish: !chat || last === brid }, esc)
      + (chRid ? changesCard(chRid, ui.ch[chRid], ui.chDiff[chRid], ui.chOpen[chRid], ui.chState[chRid], esc) : "")
      + pubPart(brid, chat, last)
      + ghPart(brid, chat, last);
  }
  if (!ui.replyTo || ui.replyTo.mid !== m.id) return "";
  const who = agentNameOf(m.from);
  return `<form class="reply-box" data-replyform="1"><textarea id="reply-text" rows="1" placeholder="Reply to ${esc(who)} about this…" aria-label="Your reply">${esc(ui.replyTo.draft || "")}</textarea>
    <button type="button" class="btn quiet" data-replycancel="1">Cancel</button><button type="submit" class="send small" ${ui.replySending ? "disabled" : ""} aria-label="Send the reply"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 15.5v-11M5.5 9 10 4.5 14.5 9" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
    <p class="hint">Only this part is redone. The rest stays as it is.</p></form>`;
};
function agentNameOf(id) {
  const sq = appSquad();
  const a = sq && sq.agents.find((x) => x.id === id);
  return a ? a.name : "the teammate";
}
async function sendReply() {
  const box = $("#reply-text"), r = ui.replyTo;
  if (!box || !r || ui.replySending) return;
  const goal = box.value.trim();
  if (!goal) { box.focus(); return; }
  const chat = currentChat(), proj = currentProject();
  ui.replySending = true; ui.chatKey = ""; drawChat();
  try {
    const folder = chatFolder();
    const own = proj && proj.folder && folder === proj.folder;
    const args = { goal, after: null, folder: own ? null : folder || null,
      place: { project: proj ? proj.id : null, reply_run: r.run, reply_task: r.task } };
    ui.replyTo = null;
    ui.pending = { goal, at: Date.now(), id: null, chatId: chat ? chat.id : "new" };
    const id = await launch(args, { kind: "reply", chatId: ui.pending.chatId, project: proj });
    if (id) { ui.pending.id = id; refreshRuns(); }
  } catch (e) { ui.askError = plain(String(e)); r.draft = goal; }
  ui.replySending = false; ui.chatKey = "";
  drawAll();
}
async function keepMessage(mid) {
  const proj = currentProject(), text = ui.copies && ui.copies.get(mid);
  if (!proj || !text) return;
  const chat = currentChat();
  const m = mid.match(/^(?:done|fail)-(.+)$/);
  const sq = appSquad();
  const task = m && sq ? sq.tasks.find((t) => t.id === m[1]) : null;
  const who = task ? agentNameOf(task.agent) : mid.endsWith("-final") || mid.startsWith("final") ? "Pip" : "A teammate";
  try {
    await invoke("add_knowledge", { id: proj.id, item: { kind: "message", title: keepTitle(text, who), body: text,
      source: `${who}'s message in "${chat ? chat.title : "a chat"}"` } });
    ui.kept.add(`${proj.id}/${mid}`);
    refreshProjects();
  } catch (e) { ui.askError = plain(String(e)); }
  ui.chatKey = ""; drawAll();
}

// ------------------------------------------------------------------ setting a project up
// One form asks everything once: name, folder, and what the team may do without asking.
function openProject(id) {
  const p = id ? projectById(id) : null;
  if (!ui.techs) invoke("tech_list").then((l) => { ui.techs = l; drawProjectForm(); }).catch(() => { ui.techs = []; });
  ui.pj = p ? { id: p.id, name: p.name, color: p.color, folder: p.folder || "", permissions: { ...p.permissions }, tech: p.tech || null, techAt: JSON.stringify(p.tech || null) }
    : { id: null, name: "", color: PROJECT_COLORS[ui.appProjects.length % PROJECT_COLORS.length], folder: "", permissions: defaultPermissions() };
  $("#pj-name").value = ui.pj.name;
  if ($("#pj-gh")) $("#pj-gh").value = "";
  $("#pj-error").hidden = true;
  showView("project");
  setTimeout(() => $("#pj-name").focus(), 30);
}
function drawProjectForm() {
  const f = ui.pj;
  if (!f) return;
  $("#project-title").textContent = f.id ? "Project settings" : "New project";
  $("#pj-colors").innerHTML = PROJECT_COLORS.map((c) => `<button type="button" class="sw${c === f.color ? " on" : ""}" data-color="${c}" style="background:${c}" aria-label="Colour ${c}"></button>`).join("");
  $("#pj-folder-text").innerHTML = f.folder ? `Saves in <b>${esc(folderName(f.folder))}</b>` : "Choose a folder";
  $("#pj-folder").title = f.folder || "Pick the folder where this project's files go.";
  $("#pj-save").checked = !!f.permissions.save_files;
  $("#pj-run").checked = !!f.permissions.run_check;
  const sel = $("#pj-run-ask");
  if (!sel.options.length) sel.innerHTML = RUN_ASK.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("");
  sel.value = f.permissions.run_check_ask || "run";
  $("#pj-run-ask-row").hidden = !f.permissions.run_check;
  // Which technology builds use (app 2.0.0b33): asked on the first build, changeable here.
  const tsel = $("#pj-tech"), cur = f.tech && f.tech.id;
  const opts = [["", "Ask on the first build"], ...(ui.techs || []).map((t) => [t.id, t.label]), ["auto", "Bubs chooses"]];
  if (cur === "other") opts.push(["other", f.tech.label]);
  const th = opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("");
  if (tsel.dataset.html !== th) { tsel.innerHTML = th; tsel.dataset.html = th; }
  tsel.value = cur || "";
  $("#pj-tech-row").hidden = !ui.techs || !ui.techs.length;
  $("#pj-tech-note").hidden = $("#pj-tech-row").hidden;
  // Its look (app 2.0.0b35), kept with the technology answer, so it shows once a technology is set.
  const ssel = $("#pj-style");
  if (!ssel.options.length) ssel.innerHTML = STYLES.map((s) => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join("");
  ssel.value = (f.tech && f.tech.style) || "custom";
  $("#pj-style-row").hidden = $("#pj-tech-row").hidden || !f.tech;
  // Where builds keep their data (app 2.0.0b46), kept with the technology answer too.
  const noData = !f.tech || ["static", "react-vite"].includes(f.tech.id);
  $("#pj-db").value = (f.tech && f.tech.db) || "sqlite";
  $("#pj-cache").value = (f.tech && f.tech.cache) || "none";
  $("#pj-db-row").hidden = $("#pj-cache-row").hidden = $("#pj-tech-row").hidden || noData;
  $("#pj-delete").hidden = !f.id;
  $("#pj-services").hidden = !f.id;
  $("#pj-delete-note").hidden = !f.id;
  $("#pj-save-btn").textContent = f.id ? "Save" : "Create project";
  $("#pj-gh-row").hidden = $("#pj-gh-note").hidden = !!f.id;
}
async function saveProject() {
  const f = ui.pj;
  f.name = $("#pj-name").value.trim();
  const err = $("#pj-error");
  const repo = !f.id && $("#pj-gh") ? $("#pj-gh").value.trim() : "";
  if (repo) return openFromGitHub(f, repo, err);
  if (!f.name) { err.textContent = "Give the project a name."; err.hidden = false; return; }
  try {
    const body = { name: f.name, color: f.color, folder: f.folder || "", permissions: f.permissions };
    if (JSON.stringify(f.tech) !== f.techAt) body.tech = f.tech ? { ...(f.tech.id === "other" ? { choice: "other", text: f.tech.label } : { choice: f.tech.id }), ...(f.tech.style ? { style: f.tech.style } : {}), ...(f.tech.db ? { db: f.tech.db } : {}), ...(f.tech.cache ? { cache: f.tech.cache } : {}), ...(f.tech.services ? { services: f.tech.services } : {}) } : null;
    const saved = await invoke("save_project", { id: f.id, project: body });
    await refreshProjects();
    if (!ui.appProjects.find((p) => p.id === saved.id)) ui.appProjects = [...ui.appProjects, saved];
    ui.openProj.add(saved.id);
    if (!f.id) { ui.newIn = saved.id; ui.folderNew = ""; ui.pj = null; openChat("new"); return; }
    ui.pj = null; showView("chat");
  } catch (e) { err.textContent = plain(String(e)); err.hidden = false; }
}
// GitHub projects (app, planned 2.0.0b60): the folder picked above is where the copy (git clone) goes, in a
// folder of its own. Opening only reads from GitHub.
async function openFromGitHub(f, repo, err) {
  if (!f.folder) { err.textContent = "Choose the folder to put the copy in."; err.hidden = false; return; }
  const btn = $("#pj-save-btn");
  btn.disabled = true; btn.textContent = "Copying the repository…"; err.hidden = true;
  try {
    const r = await invoke("github_open", { repo, parent: f.folder, project: { ...(f.name ? { name: f.name } : {}), color: f.color, permissions: f.permissions } });
    await refreshProjects();
    const saved = r.project;
    if (!ui.appProjects.find((p) => p.id === saved.id)) ui.appProjects = [...ui.appProjects, saved];
    ui.openProj.add(saved.id);
    ui.newIn = saved.id; ui.folderNew = ""; ui.pj = null; openChat("new");
  } catch (e) { err.textContent = plain(String(e)); err.hidden = false; }
  finally { btn.disabled = false; drawProjectForm(); }
}
let delArmed = 0;
async function deleteProject() {
  const f = ui.pj;
  if (!f || !f.id) return;
  if (Date.now() > delArmed) { delArmed = Date.now() + 4000; $("#pj-delete").textContent = "Delete it? Click again"; setTimeout(() => { $("#pj-delete").textContent = "Delete project"; }, 4100); return; }
  try {
    await invoke("delete_project", { id: f.id });
    ui.appProjects = ui.appProjects.filter((p) => p.id !== f.id);
    if (ui.newIn === f.id) ui.newIn = null;
    ui.pj = null; showView("chat");
  } catch (e) { $("#pj-error").textContent = plain(String(e)); $("#pj-error").hidden = false; }
}
$("#pj-colors").addEventListener("click", (e) => { const b = e.target.closest("[data-color]"); if (b && ui.pj) { ui.pj.color = b.dataset.color; drawProjectForm(); } });
$("#pj-folder").onclick = async () => {
  if (!ui.pj) return;
  try {
    const got = await invoke("pick_folder", { start: ui.pj.folder || ui.settings.last_folder || null });
    if (got) { ui.pj.folder = got; drawProjectForm(); }
  } catch (e) { $("#pj-error").textContent = String(e); $("#pj-error").hidden = false; }
};
$("#pj-save").onchange = (e) => { ui.pj.permissions.save_files = e.target.checked; };
$("#pj-run").onchange = (e) => { ui.pj.permissions.run_check = e.target.checked; drawProjectForm(); };
$("#pj-run-ask").onchange = (e) => { ui.pj.permissions.run_check_ask = e.target.value; };
$("#pj-tech").onchange = (e) => {
  const v = e.target.value, t = (ui.techs || []).find((x) => x.id === v);
  const prev = ui.pj.tech || {}, keep = {};
  for (const k of ["style", "db", "cache", "services"]) if (prev[k]) keep[k] = prev[k];
  ui.pj.tech = !v ? null : v === "other" ? ui.pj.tech : { id: v, label: t ? t.label : "Bubs chooses", ...keep };
  drawProjectForm();
};
$("#pj-style").onchange = (e) => { if (ui.pj.tech) ui.pj.tech = { ...ui.pj.tech, style: e.target.value }; };
$("#pj-db").onchange = (e) => { if (ui.pj.tech) ui.pj.tech = { ...ui.pj.tech, db: e.target.value }; };
$("#pj-cache").onchange = (e) => { if (ui.pj.tech) ui.pj.tech = { ...ui.pj.tech, cache: e.target.value }; };
$("#pj-save-btn").onclick = saveProject;
$("#pj-cancel").onclick = () => { ui.pj = null; showView("chat"); };
$("#pj-delete").onclick = deleteProject;
$("#project-form").addEventListener("submit", (e) => { e.preventDefault(); saveProject(); });

// ------------------------------------------------------------------ a project's services (app 2.0.0b54)
// Keys for the built app's payments, email and WhatsApp. Typed values live only in ui.svc.state.typed
// until they are sent, and are cleared right after; the app answers with masked text only.
async function openServices(id) {
  const p = projectById(id);
  ui.svc = { id, view: null, state: { typed: {}, edit: {}, open: {}, live: {}, added: [] } };
  $("#svc-lede").textContent = `Keys for the payments, email and WhatsApp of the app "${p ? p.name : "this project"}" builds.`;
  showView("services");
  drawServices();
  try { ui.svc.view = await invoke("services_view", { id }); } catch (e) { ui.svc.state.error = plain(String(e)); }
  drawServices();
}
function drawServices() {
  if (!ui.svc) return;
  $("#svc-body").innerHTML = servicesPanel(ui.svc.view, ui.svc.state, esc);
}
async function servicesDo(cmd, args) {
  const st = ui.svc.state;
  st.busy = true; st.error = ""; drawServices();
  try { ui.svc.view = await invoke(cmd, { id: ui.svc.id, ...args }); return true; }
  catch (e) { st.error = plain(String(e)); return false; }
  finally { st.busy = false; drawServices(); }
}
$("#pj-services").onclick = () => { if (ui.pj && ui.pj.id) openServices(ui.pj.id); };
$("#svc-close").onclick = () => { ui.svc = null; showView("chat"); };
$("#services-view").addEventListener("input", (e) => {
  if (!ui.svc) return;
  const st = ui.svc.state, t = e.target;
  if (t.dataset.svcKey) { const [p, n] = t.dataset.svcKey.split(":"); st.typed[p] = { ...(st.typed[p] || {}), [n]: t.value }; }
  if (t.dataset.svcConfirm) { const p = t.dataset.svcConfirm; st.live[p] = { ...(st.live[p] || {}), confirm: t.value }; $(`[data-svc-golive="${p}"]`).disabled = !liveReady(st, p); }
  if (t.id === "svc-address") st.address = t.value;
});
$("#services-view").addEventListener("change", (e) => {
  if (!ui.svc || !e.target.dataset.svcTested) return;
  const st = ui.svc.state, p = e.target.dataset.svcTested;
  st.live[p] = { ...(st.live[p] || {}), tested: e.target.checked };
  $(`[data-svc-golive="${p}"]`).disabled = !liveReady(st, p);
});
$("#services-view").addEventListener("click", async (e) => {
  if (!ui.svc) return;
  const st = ui.svc.state, b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if (d.svcEdit) { const [p, m] = d.svcEdit.split(":"); st.edit[p] = m; st.typed[p] = {}; drawServices(); return; }
  if (d.svcSave) {
    const p = d.svcSave, prov = shownProviders(ui.svc.view, st.added).find((x) => x.id === p);
    const mode = p === "link" ? "test" : (st.edit[p] || (prov && prov.mode === "live" ? "live" : "test"));
    const body = keysPayload(p, mode, st.typed[p]);
    if (!body) { st.error = "Type a key first."; drawServices(); return; }
    st.typed[p] = {};                        // the page forgets typed keys as soon as they're sent
    await servicesDo("services_keys", body);
    return;
  }
  if (d.svcAdd) { if (!st.added.includes(d.svcAdd)) st.added.push(d.svcAdd); drawServices(); return; }
  if (d.svcOpen) { st.open[d.svcOpen] = true; drawServices(); return; }
  if (d.svcClose) { st.open[d.svcClose] = false; st.live[d.svcClose] = {}; drawServices(); return; }
  if (d.svcGolive) {
    const p = d.svcGolive, g = st.live[p] || {};
    if (!liveReady(st, p)) return;
    if (await servicesDo("services_live", { provider: p, confirm: g.confirm, tested: g.tested === true })) { st.open[p] = false; st.live[p] = {}; drawServices(); }
    return;
  }
  if (d.svcTest) { await servicesDo("services_test", { provider: d.svcTest }); return; }
  if (d.svcAddress) { await servicesDo("services_address", { url: (st.address ?? (ui.svc.view && ui.svc.view.public_url) ?? "").trim() }); }
});

// ------------------------------------------------------------------ a project's shared knowledge
async function openKnowledge(id) {
  ui.kn = { id, data: null };
  $("#kn-error").hidden = true;
  showView("knowledge");
  await loadKnowledge();
}
async function loadKnowledge() {
  if (!ui.kn) return;
  try { ui.kn.data = await invoke("app_project", { id: ui.kn.id }); }
  catch (e) { $("#kn-error").textContent = plain(String(e)); $("#kn-error").hidden = false; }
  drawKnowledge();
}
const KIND_LABEL = { note: "Note", message: "From a chat", file: "File" };
function drawKnowledge() {
  const d = ui.kn && ui.kn.data;
  $("#kn-title").textContent = d ? `${d.name}: shared knowledge` : "Shared knowledge";
  $("#kn-lede").textContent = "Every chat in this project starts with what's here. Add a note below, or use \"Add to project knowledge\" under any message.";
  const items = (d && d.knowledge) || [];
  $("#kn-list").innerHTML = items.map((k) => `<li class="kn kn-${esc(k.kind)}"><span class="kind">${esc(KIND_LABEL[k.kind] || k.kind)}</span>
    <b>${esc(k.title)}</b>${k.preview.trim() === k.title.trim() ? "" : `<p>${esc(k.preview)}${k.chars > k.preview.length ? "…" : ""}</p>`}${k.source ? `<small>${esc(k.source)}</small>` : `<small>Added by you</small>`}
    <button type="button" class="kn-del" data-kdel="${esc(k.id)}" aria-label="Remove ${esc(k.title)}">Remove</button></li>`).join("")
    || `<li class="kn empty">Nothing here yet. What you add is given to the team at the start of every chat in this project.</li>`;
}
$("#kn-add").onclick = async () => {
  const t = $("#kn-text"), text = t.value.trim();
  if (!text || !ui.kn) return;
  try { await invoke("add_knowledge", { id: ui.kn.id, item: { kind: "note", body: text } }); t.value = ""; $("#kn-error").hidden = true; refreshProjects(); await loadKnowledge(); }
  catch (e) { $("#kn-error").textContent = plain(String(e)); $("#kn-error").hidden = false; }
};
$("#kn-list").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-kdel]");
  if (!b || !ui.kn) return;
  try { await invoke("remove_knowledge", { id: ui.kn.id, kid: b.dataset.kdel }); refreshProjects(); await loadKnowledge(); }
  catch (err) { $("#kn-error").textContent = plain(String(err)); $("#kn-error").hidden = false; }
});
$("#kn-close").onclick = () => { ui.kn = null; showView("chat"); };

// ------------------------------------------------------------------ voice
// The mic records on this computer (Rust), only while it's on. The words come back from Desktop's own
// engine: on this computer by default, or through the AI provider if Settings says so.
async function voiceStatus() {
  try { ui.voice = await invoke("voice_status"); } catch { ui.voice = null; }
  return ui.voice;
}
function voiceNoteFor(v) {
  if (!v) return "Voice needs a newer Bubs engine.";
  if (v.mode === "provider") return v.provider.key ? `Speech goes to ${v.provider.name === "gemini" ? "Gemini" : "OpenAI"} with your key, and costs a little per minute.` : `Voice through ${v.provider.name === "gemini" ? "Gemini" : "OpenAI"} needs its key in Settings, or switch voice to "On this computer".`;
  if (!v.local.available) return "Speech on this computer isn't part of this engine. Pick your AI provider for voice in Settings.";
  if (v.local.downloading) return `Getting the speech model, once (${v.local.model_mb} MB)… ${Math.round((v.local.progress || 0) * 100)}%`;
  if (v.local.error) return v.local.error.charAt(0).toUpperCase() + v.local.error.slice(1);
  if (!v.local.model_ready) return `Voice on this computer is free and nothing leaves it. It downloads a speech model once (${v.local.model_mb} MB).`;
  return "Listening on this computer. Nothing leaves it.";
}
let voiceTimer = 0;
async function toggleMic() {
  if (ui.voiceBusy) return;
  if (ui.rec) {
    ui.voiceBusy = true; ui.rec = false; ui.voiceNote = "Turning that into words…"; drawVoice();
    try {
      const text = await invoke("voice_stop");
      if (text) { const a = $("#ask"); a.value = (a.value.trim() ? a.value.trimEnd() + " " : "") + text; growAsk(); a.focus(); }
      ui.voiceNote = text ? "" : "Bubs didn't hear any words. Try again, a little closer to the mic.";
    } catch (e) { ui.voiceNote = plain(String(e)); }
    ui.voiceBusy = false; drawVoice(); drawComposer();
    return;
  }
  const v = await voiceStatus();
  if (v && v.mode === "local" && v.local.available && !v.local.model_ready) {
    if (!v.local.downloading) { try { ui.voice = await invoke("voice_model"); } catch (e) { ui.voiceNote = String(e); } }
    ui.voiceNote = voiceNoteFor(ui.voice); drawVoice();
    clearInterval(voiceTimer);
    voiceTimer = setInterval(async () => {
      const s = await voiceStatus();
      ui.voiceNote = voiceNoteFor(s);
      if (!s || !s.local.downloading) { clearInterval(voiceTimer); if (s && s.local.model_ready) ui.voiceNote = "The speech model is ready. Press the mic and talk."; }
      drawVoice();
    }, 1000);
    return;
  }
  if (!v || (v.mode === "local" && !v.local.available) || (v.mode === "provider" && !v.provider.key)) { ui.voiceNote = voiceNoteFor(v); drawVoice(); return; }
  try {
    ui.voiceBusy = true; drawVoice();
    await invoke("voice_start");
    ui.rec = true; ui.voiceNote = voiceNoteFor(v).startsWith("Listening") ? "Listening on this computer. Nothing leaves it. Press the mic again when you're done." : "Listening. " + voiceNoteFor(v);
  } catch (e) { ui.voiceNote = plain(String(e)); }
  ui.voiceBusy = false; drawVoice();
}
function drawVoice() {
  const mic = $("#mic");
  mic.classList.toggle("on", ui.rec);
  mic.setAttribute("aria-pressed", ui.rec ? "true" : "false");
  mic.disabled = ui.voiceBusy;
  mic.title = ui.rec ? "Stop and turn it into words" : "Talk instead of typing (Ctrl+Space)";
  const w = $("#wave");
  w.hidden = !ui.rec;
  if (ui.rec && !w.children.length) w.innerHTML = Array.from({ length: 36 }, (_, i) => `<i style="animation-delay:${(i * 73) % 900}ms"></i>`).join("");
  $(".box").classList.toggle("listening", ui.rec);
  drawComposer();
}
$("#mic").onclick = toggleMic;

// ------------------------------------------------------------------ voice settings
async function drawVoiceSettings() {
  const v = await voiceStatus();
  $("#voice-set").hidden = !v;
  if (!v) return;
  $("#voice-mode").value = v.mode;
  $("#voice-prov").value = v.provider.name;
  $("#voice-prov-row").hidden = v.mode !== "provider";
  $("#voice-note").textContent = v.mode === "local" ? (v.local.model_ready ? "Ready. Your voice is turned into words on this computer, and nothing leaves it." : voiceNoteFor(v)) : voiceNoteFor(v);
  $("#voice-get").hidden = !(v.mode === "local" && v.local.available && !v.local.model_ready && !v.local.downloading);
}
async function saveVoice(patch) {
  try { await invoke("set_app_config", { patch }); } catch (e) { $("#voice-note").textContent = plain(String(e)); return; }
  drawVoiceSettings();
}
$("#voice-mode").onchange = (e) => saveVoice({ voice: e.target.value });
$("#voice-prov").onchange = (e) => saveVoice({ voice_provider: e.target.value });
$("#voice-get").onclick = async () => { try { await invoke("voice_model"); } catch { /* shown below */ } drawVoiceSettings(); setTimeout(drawVoiceSettings, 1500); };

// ------------------------------------------------------------------ running code
async function drawRunSettings() {
  let c = null;
  try { c = await invoke("app_config"); } catch { /* app not running: hidden */ }
  $("#run-set").hidden = !(c && c.run_check_supported);
  if (!c || !c.run_check_supported) return;
  $("#run-on").checked = !!c.run_check;
  $("#run-ask").value = c.run_check_ask;
  $("#run-ask-row").hidden = !c.run_check;
}
async function saveRun(patch) {
  try { await invoke("set_app_config", { patch }); } catch (e) { $("#run-note").textContent = plain(String(e)); return; }
  drawRunSettings();
}
$("#run-on").onchange = (e) => saveRun({ run_check: e.target.checked });
$("#run-ask").onchange = (e) => saveRun({ run_check_ask: e.target.value });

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
  note.textContent = ui.askError || ui.voiceNote || (ui.pics.length && c.enabled ? picNote(ui.pics.length, ui.picEst, ui.picSup)
    : plain(c.mode === "ready" && !c.action ? "Enter sends it to the Captain. Shift+Enter starts a new line. Paste a screenshot to show what you mean." : c.note));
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
  $("#chip-limit").title = $("#chip-limit").textContent;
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
  const pics = ui.pics;
  ui.pending = { goal, at: Date.now(), id: null, chatId, pics };
  ui.chatScrolled = false;
  ask.value = ""; growAsk();
  ui.pics = []; drawPics();
  drawAll();
  followApp();
  try {
    const proj = currentProject();
    // In a project, its own folder and permissions apply; a folder is sent only if the chat picked another.
    const own = proj && proj.folder && folder === proj.folder;
    const place = proj ? { project: proj.id } : {};
    if (pics.length) place.pictures = pics.map((p) => ({ data: String(p.url).split(",")[1] || "", name: p.name, ...(p.pointed ? { pointed: p.pointed } : {}) }));
    if (ui.aiPics) place.ai_pictures = true;     // this request only: the switch turns off after sending
    ui.aiPics = false; drawAiPics();
    if (ui.raceOn) place.race = true;            // this request only: the switch turns off after sending
    ui.raceOn = false; drawRaceChip();
    const args = { goal, after, folder: own ? null : folder, place };
    const id = await launch(args, { kind: "ask", chatId, folder, project: proj });
    if (id) started(id, chatId, folder);
  } catch (e) {
    ui.pending = null;
    ui.pics = pics; drawPics();        // give the pictures back too
    ask.value = goal; growAsk();       // give the words back, so nothing typed is lost
    ui.askError = plain(String(e));
  } finally {
    ui.sending = false; ui.chatKey = "";
    drawAll();
  }
}

function started(id, chatId, folder) {
  if (ui.pending) {
    ui.pending.id = id;
    if (chatId === "new") { ui.pending.chatId = id; ui.chatId = id; ui.folderFor[id] = folder; ui.folderNew = ""; } else ui.chatId = chatId;
  }
  refreshRuns();
}

// ------------------------------------------------------------------ browser test and Finish this (app 2.0.0b36)
// Under a build's final answer: what Bubs saw when it opened the app in a browser itself (screenshots come
// from Rust as data: URLs), and the gaps its own checks found, with one button to send the team back.
async function loadBrowserTest(rid) {
  if (ui.btLoading.has(rid)) return;
  ui.btLoading.add(rid);
  try { ui.bt[rid] = await invoke("browser_report", { runId: rid }); } catch { ui.bt[rid] = null; }
  ui.btVer++; ui.chatKey = ""; drawChat();
  const rep = ui.bt[rid] && ui.bt[rid].browser;
  const want = shotsOf(rep);
  if (want.length) {
    const got = ui.btShots[rid] = ui.btShots[rid] || {};
    await Promise.allSettled(want.map((x) => invoke("browser_shot", { runId: rid, name: x.name }).then((u) => { got[x.name] = u; })));
    ui.btVer++; ui.chatKey = ""; drawChat();
  }
  ui.btLoading.delete(rid);
}
function zoomShot(rid, name) {
  const url = ui.btShots[rid] && ui.btShots[rid][name];
  if (!url) return;
  document.body.insertAdjacentHTML("beforeend", `<div class="bt-zoom" role="dialog" aria-label="Screenshot"><img alt="" src="${esc(url)}"></div>`);
}
async function finishRun(rid) {
  const st = ui.btState[rid] = { finishing: true };
  ui.btVer++; ui.chatKey = ""; drawChat();
  try {
    const res = await invoke("finish_run", { runId: rid });
    const chat = currentChat();
    ui.pending = { goal: `Finish the ${res.gaps === 1 ? "gap" : `${res.gaps} gaps`} Bubs found`, at: Date.now(), id: res.id, chatId: chat ? chat.id : ui.chatId };
    ui.chatScrolled = false;
    followApp();
    refreshRuns();
  } catch (e) { st.error = plain(String(e)); }
  finally { st.finishing = false; ui.btVer++; ui.chatKey = ""; drawAll(); }
}

// ------------------------------------------------------------------ what a request changed, and undo (app 2.0.0b40)
// Under a run's final answer: the files its own saves changed, each line on a tap, and one button that puts
// them back. The app leaves alone any file changed since (by you or a later request) unless you pick it.
function redrawChanges() { ui.btVer++; ui.chatKey = ""; drawChat(); }
async function loadChanges(rid) {
  if (ui.chLoading.has(rid)) return;
  ui.chLoading.add(rid);
  try { ui.ch[rid] = await invoke("run_changes", { runId: rid }); } catch { ui.ch[rid] = null; }
  ui.chLoading.delete(rid);
  redrawChanges();
}
async function toggleChangedFile(rid, path) {
  const open = ui.chOpen[rid] = ui.chOpen[rid] || new Set();
  ui.chatScrolled = true;
  if (open.has(path)) { open.delete(path); redrawChanges(); return; }
  open.add(path);
  const d = ui.chDiff[rid] = ui.chDiff[rid] || {};
  if (!d[path] || d[path].error) {
    d[path] = { loading: true };
    redrawChanges();
    try { d[path] = await invoke("change_diff", { runId: rid, path }); } catch (e) { d[path] = { error: plain(String(e)) }; }
  }
  redrawChanges();
}
async function undoChanges(rid, paths, redo) {
  const st = ui.chState[rid] = { busy: redo ? "redo" : "undo" };
  ui.chatScrolled = true;
  redrawChanges();
  try {
    const r = redo ? await invoke("redo_run", { runId: rid })
      : await invoke("undo_run", { runId: rid, paths: paths || null, anyway: !!paths });
    ui.ch[rid] = r.changes;
    st.note = undoNote(r, redo);
    ui.chDiff[rid] = {};          // the files are different now: a diff opened again is read again
    ui.chOpen[rid] = new Set();
  } catch (e) { st.error = plain(String(e)); }
  finally { st.busy = false; redrawChanges(); }
}

// ------------------------------------------------------------------ two AIs race (app 2.0.0b64)
// Under racer A's answer: both racers, the checker's pick and why, and "Use B's work" to swap. Followed while
// it races; the pick's copy then shows in the changes card below it, where Undo takes it back.
async function loadRace(id) {
  if (ui.raceLoading.has(id)) return;
  ui.raceLoading.add(id);
  let r = null;
  try { r = await invoke("race_view", { raceId: id }); } catch { r = ui.race[id] || null; }
  ui.raceLoading.delete(id);
  const before = JSON.stringify(ui.race[id]);
  ui.race[id] = r;
  if (JSON.stringify(r) !== before) redrawChanges();
  if (r && !r.done) setTimeout(() => loadRace(id), 2500);
}
async function racePick(id, side) {
  const st = ui.raceSt[id] = { busy: true };
  ui.chatScrolled = true; redrawChanges();
  try {
    const p = await invoke("race_pick", { raceId: id, side });
    ui.race[id] = p.race;
    st.note = pickNote(p);
    if (p.race && p.race.applied_set) delete ui.ch[p.race.applied_set];
  } catch (e) { st.note = plain(String(e)); }
  finally { st.busy = false; redrawChanges(); }
}
async function raceAct(id, what) {
  if (what === "delete" && !confirm("Delete both racers' copies? Your folder keeps the pick, but you can't switch to the other racer afterwards.")) return;
  const st = ui.raceSt[id] = { busy: true };
  redrawChanges();
  try { await invoke(what === "delete" ? "race_delete_copies" : "race_stop", { raceId: id }); st.note = what === "delete" ? "The racers' copies are deleted." : "Stopping: the racer at work finishes its step, the other won't start."; }
  catch (e) { st.note = plain(String(e)); }
  finally { st.busy = false; ui.race[id] = undefined; loadRace(id); }
}
async function drawRaceSettings() {
  let c = null;
  try { c = await invoke("app_config"); } catch { /* app not running: hidden */ }
  const ok = !!(c && c.race_supported);
  $("#race-set").hidden = !ok;
  ui.raceOffer = ok && !!c.race;
  drawRaceChip();
  if (!ok) return;
  $("#race-on").checked = !!c.race;
  $("#race-ai").value = c.race_ai && c.race_ai.provider ? c.race_ai.provider + (c.race_ai.model ? ":" + c.race_ai.model : "") : "";
}
async function saveRace(patch) {
  $("#race-note").textContent = "";
  try { await invoke("set_app_config", { patch }); } catch (e) { $("#race-note").textContent = plain(String(e)); return; }
  drawRaceSettings();
}
function drawRaceChip() {
  const b = $("#chip-race");
  if (!b) return;
  b.hidden = !ui.raceOffer;
  if (b.hidden) ui.raceOn = false;
  b.setAttribute("aria-pressed", ui.raceOn ? "true" : "false");
  b.textContent = ui.raceOn ? "Race two AIs: on" : "Race two AIs: off";
  b.classList.toggle("on", !!ui.raceOn);
}
$("#race-on").onchange = (e) => saveRace({ race: e.target.checked });
$("#race-ai").onchange = (e) => {
  const v = e.target.value.trim(), i = v.indexOf(":");
  saveRace({ race_ai: !v ? {} : i < 0 ? { provider: v } : { provider: v.slice(0, i).trim(), model: v.slice(i + 1).trim() } });
};
$("#chip-race").addEventListener("click", () => { ui.raceOn = !ui.raceOn; drawRaceChip(); });

// ------------------------------------------------------------------ put it online (app 2.0.0b54)
// Under the last answer of a project chat: one review, then the person's own press of Publish. The app does
// the review, the security check and the deploy, on the person's own Cloudflare or Fly.io account.
function pubPart(rid, chat, last) {
  const proj = currentProject();
  if (!proj || (chat && last !== rid)) return "";
  if (ui.pub[proj.id] === undefined) loadPublish(proj.id);
  return publishCard(rid, proj.id, ui.pub[proj.id], ui.pubRv[rid] || null, ui.pubForm[rid], esc);
}
function redrawPub() { ui.btVer++; ui.chatKey = ""; drawChat(); }
async function loadPublish(pid) {
  if (ui.pubLoading.has(pid)) return;
  ui.pubLoading.add(pid);
  try { ui.pub[pid] = await invoke("publish_state", { project: pid }); } catch { ui.pub[pid] = null; }
  ui.pubLoading.delete(pid);
  redrawPub();
  if (isBusy(ui.pub[pid])) setTimeout(() => { delete ui.pub[pid]; loadPublish(pid); }, 2000);
}
async function pubOpen(rid, pid, opts) {
  const form = ui.pubForm[rid] = { ...(ui.pubForm[rid] || {}), error: "", anyway: false };
  const o = { ...((ui.pubRv[rid] && ui.pubRv[rid]._opts) || {}), ...(opts || {}) };
  ui.chatScrolled = true;
  try { ui.pubRv[rid] = { ...(await invoke("publish_review", { project: pid, opts: o })), _opts: o }; }
  catch (e) { form.error = plain(String(e)); ui.pubRv[rid] = null; ui.pubForm[rid].note = form.error; }
  redrawPub();
}
async function pubGo(rid, pid, anyway) {
  const rv = ui.pubRv[rid], form = ui.pubForm[rid] = ui.pubForm[rid] || {};
  if (!rv) return;
  if (anyway && !form.anyway) { form.anyway = true; redrawPub(); return; }
  form.busy = true; form.error = ""; redrawPub();
  try {
    await invoke("publish_go", { project: pid, press: pressBody(rv, form, anyway) });
    ui.pubRv[rid] = null; ui.pubForm[rid] = {};
    delete ui.pub[pid];
    loadPublish(pid);
  } catch (e) { form.error = plain(String(e)); }
  finally { form.busy = false; form.secrets = {}; redrawPub(); }
}
async function pubOffline(rid, pid) {
  const form = ui.pubForm[rid] = ui.pubForm[rid] || {};
  if (!form.armOffline) { form.armOffline = true; form.note = "Click Take offline again: the address stops working now. Data on its disk is kept."; redrawPub(); return; }
  try { const r = await invoke("publish_offline", { project: pid }); form.note = r.kept || ""; }
  catch (e) { form.note = plain(String(e)); }
  form.armOffline = false; delete ui.pub[pid]; loadPublish(pid);
}
async function pubDelete(rid, pid, name) {
  const form = ui.pubForm[rid] = ui.pubForm[rid] || {};
  if (!form.armDelete) { form.armDelete = true; redrawPub(); setTimeout(() => { form.armDelete = false; redrawPub(); }, 5000); return; }
  try { await invoke("publish_delete", { project: pid, confirmName: name }); } catch (e) { form.note = plain(String(e)); }
  form.armDelete = false; delete ui.pub[pid]; loadPublish(pid);
}
async function pubFix(rid) {
  const rv = ui.pubRv[rid];
  if (!rv) return;
  const a = $("#ask"); a.value = fixGoal(rv); growAsk(); drawComposer(); a.focus();
}
// ------------------------------------------------------------------ GitHub projects (app, planned 2.0.0b60)
// Under the last answer of a project chat whose folder is a GitHub repository: one review, then the person's
// own press of Send. The app commits, pushes a bubs/ branch and opens or updates the pull request.
function ghPart(rid, chat, last) {
  const proj = currentProject();
  if (!proj || (chat && last !== rid)) return "";
  if (ui.gh[proj.id] === undefined) loadGh(proj.id);
  return githubCard(rid, proj.id, ui.gh[proj.id], ui.ghRv[rid] || null, ui.ghForm[rid], esc);
}
async function loadGh(pid, refresh = true) {
  if (ui.ghLoading.has(pid)) return;
  ui.ghLoading.add(pid);
  try { ui.gh[pid] = await invoke("github_state", { project: pid, refresh }); } catch { ui.gh[pid] = null; }
  ui.ghLoading.delete(pid);
  redrawPub();
}
async function ghOpen(rid, pid, opts) {
  const form = ui.ghForm[rid] = { ...(ui.ghForm[rid] || {}), error: "", note: "", anyway: false };
  ui.chatScrolled = true;
  try {
    ui.ghRv[rid] = await invoke("github_review", { project: pid, opts: opts || {} });
    form.title = null; form.body = null; form.diffs = {}; form.open = new Set();
  } catch (e) { form.error = plain(String(e)); ui.ghRv[rid] = null; }
  redrawPub();
}
async function ghGo(rid, pid, anyway) {
  const rv = ui.ghRv[rid], form = ui.ghForm[rid] = ui.ghForm[rid] || {};
  if (!rv) return;
  if (textChanged(rv, form)) {
    await ghOpen(rid, pid, { title: form.title != null ? form.title : rv.title, body: form.body != null ? form.body : rv.body });
    ui.ghForm[rid].note = "The text changed, so Bubs checked again. Press Send when it looks right.";
    redrawPub(); return;
  }
  if (anyway && !form.anyway) { form.anyway = true; redrawPub(); return; }
  form.busy = true; form.error = ""; redrawPub();
  try {
    const r = await invoke("github_send", { project: pid, press: sendBody(rv, anyway) });
    ui.ghRv[rid] = null;
    ui.ghForm[rid] = { note: `Pull request #${r.pr.number} ${r.kind === "updated" ? "updated" : "opened"} on GitHub.` };
    delete ui.gh[pid]; loadGh(pid, false);
  } catch (e) { form.error = plain(String(e)); }
  finally { form.busy = false; redrawPub(); }
}
async function ghLatest(rid, pid) {
  const form = ui.ghForm[rid] = ui.ghForm[rid] || {};
  if (!form.armLatest) { form.armLatest = true; redrawPub(); setTimeout(() => { form.armLatest = false; redrawPub(); }, 5000); return; }
  form.armLatest = false; form.busy = true; form.error = ""; redrawPub();
  try { const r = await invoke("github_latest", { project: pid }); form.note = `Up to date on ${r.branch} (${r.head}).`; }
  catch (e) { form.error = plain(String(e)); }
  form.busy = false; delete ui.gh[pid]; loadGh(pid, false);
}
async function ghDiff(rid, pid, path) {
  const form = ui.ghForm[rid] = ui.ghForm[rid] || {};
  form.open = form.open || new Set(); form.diffs = form.diffs || {};
  if (form.open.has(path)) { form.open.delete(path); redrawPub(); return; }
  form.open.add(path); redrawPub();
  if (form.diffs[path]) return;
  try { const r = await invoke("github_diff", { project: pid, path }); form.diffs[path] = r.diff + (r.cut ? "\n… (cut)" : ""); }
  catch (e) { form.diffs[path] = plain(String(e)); }
  redrawPub();
}
async function loadGhAccount() {
  try { ui.ghAcc = await invoke("github_account"); } catch { ui.ghAcc = null; }
  drawGhAccount();
}
function drawGhAccount() { const el = $("#github-part"); if (el) el.innerHTML = githubPart(ui.ghAcc, ui.ghAccState, esc); }
async function saveGhToken() {
  const box = document.querySelector("[data-ghtoken]");
  const token = box ? box.value.trim() : "";
  if (box) box.value = "";
  if (!token) { ui.ghAccState = { error: "Paste a token first." }; drawGhAccount(); return; }
  ui.ghAccState = { busy: true }; drawGhAccount();
  try { const r = await invoke("github_save", { token }); ui.ghAccState = { note: `Connected as ${r.account || "your account"}. Saved in your ${r.token}.` }; }
  catch (e) { ui.ghAccState = { error: plain(String(e)) }; }
  ui.gh = {}; loadGhAccount();
}
async function forgetGh() {
  try { await invoke("github_forget"); ui.ghAccState = { note: "Disconnected. Pull requests already open stay open." }; }
  catch (e) { ui.ghAccState = { error: plain(String(e)) }; }
  loadGhAccount();
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-ghsave]")) { saveGhToken(); return; }
  if (e.target.closest("[data-ghforget]")) { forgetGh(); return; }
  const tp = e.target.closest("[data-ghtokenpage]");
  if (tp) { invoke("preview_open", { url: tp.dataset.ghtokenpage }).catch(() => {}); return; }
  const card = e.target.closest("[data-ghrun]");
  if (!card) return;
  const rid = card.dataset.ghrun, pid = card.dataset.ghpid;
  if (e.target.closest("[data-ghopen]")) { ghOpen(rid, pid); return; }
  if (e.target.closest("[data-ghgo]")) { ghGo(rid, pid, false); return; }
  if (e.target.closest("[data-ghanyway]")) { ghGo(rid, pid, true); return; }
  if (e.target.closest("[data-ghcancel]")) { ui.ghRv[rid] = null; ui.ghForm[rid] = {}; redrawPub(); return; }
  if (e.target.closest("[data-ghlatest]")) { ghLatest(rid, pid); return; }
  if (e.target.closest("[data-ghlinkproj]")) {
    invoke("github_link", { project: pid }).then((st) => { ui.gh[pid] = st; redrawPub(); })
      .catch((err) => { (ui.ghForm[rid] = ui.ghForm[rid] || {}).error = plain(String(err)); redrawPub(); });
    return;
  }
  const d = e.target.closest("[data-ghdiff]");
  if (d) { ghDiff(rid, pid, d.dataset.ghdiff); return; }
  const l = e.target.closest("[data-ghlink]");
  if (l && l.dataset.ghlink) invoke("preview_open", { url: l.dataset.ghlink }).catch(() => {});
});
document.addEventListener("input", (e) => {
  const card = e.target.closest("[data-ghrun]");
  if (!card) return;
  const form = ui.ghForm[card.dataset.ghrun] = ui.ghForm[card.dataset.ghrun] || {};
  if (e.target.matches("[data-ghtitle]")) form.title = e.target.value;
  if (e.target.matches("[data-ghbody]")) form.body = e.target.value;
});
async function loadHosting() {
  try { ui.hosting = await invoke("hosting_list"); } catch { ui.hosting = null; }
  drawHosting();
}
function drawHosting() { const el = $("#hosting-part"); if (el) el.innerHTML = hostingPart(ui.hosting, ui.hostState, esc); }
async function saveHostToken(host) {
  const box = document.querySelector(`[data-hosttoken="${host}"]`), acc = document.querySelector(`[data-hostacc="${host}"]`);
  const token = box ? box.value.trim() : "";
  if (box) box.value = "";
  if (!token) { ui.hostState = { error: "Paste a token first." }; drawHosting(); return; }
  ui.hostState = { busy: host }; drawHosting();
  try {
    const r = await invoke("hosting_save", { host, token, accountId: acc && acc.value.trim() ? acc.value.trim() : null });
    ui.hostState = { note: `Connected as "${r.account || "your account"}". Saved in your ${r.token}.` };
  } catch (e) { ui.hostState = { error: plain(String(e)) }; }
  loadHosting();
}
async function forgetHost(host) {
  try { await invoke("hosting_forget", { host }); ui.hostState = { note: "Disconnected. Apps already online stay online." }; }
  catch (e) { ui.hostState = { error: plain(String(e)) }; }
  loadHosting();
}
async function getFlyctl() {
  ui.hostState = { busy: "flyctl" }; drawHosting();
  try { const r = await invoke("hosting_get_flyctl"); ui.hostState = { note: `flyctl ${r.version || ""} is ready (checksum checked).` }; }
  catch (e) { ui.hostState = { error: plain(String(e)) }; }
  loadHosting();
}
document.addEventListener("click", (e) => {
  const hs = e.target.closest("[data-hostsave]");
  if (hs) { saveHostToken(hs.dataset.hostsave); return; }
  const hf = e.target.closest("[data-hostforget]");
  if (hf) { forgetHost(hf.dataset.hostforget); return; }
  if (e.target.closest("[data-getflyctl]")) { getFlyctl(); return; }
  const card = e.target.closest("[data-pubrun]");
  if (!card) return;
  const rid = card.dataset.pubrun, pid = card.dataset.pubpid;
  if (e.target.closest("[data-pubopen]")) { pubOpen(rid, pid); return; }
  if (e.target.closest("[data-pubgo]")) { pubGo(rid, pid, false); return; }
  if (e.target.closest("[data-pubanyway]")) { pubGo(rid, pid, true); return; }
  if (e.target.closest("[data-pubcancel]")) { ui.pubRv[rid] = null; ui.pubForm[rid] = {}; redrawPub(); return; }
  if (e.target.closest("[data-pubfix]")) { pubFix(rid); return; }
  if (e.target.closest("[data-puboffline]")) { pubOffline(rid, pid); return; }
  const del = e.target.closest("[data-pubdelete]");
  if (del) { pubDelete(rid, pid, del.dataset.pubdelete); return; }
  const link = e.target.closest("[data-publink]");
  if (link) { invoke("preview_open", { url: link.dataset.publink }).catch(() => {}); }
});
document.addEventListener("change", (e) => {
  const card = e.target.closest("[data-pubrun]");
  if (!card) return;
  const rid = card.dataset.pubrun, pid = card.dataset.pubpid, form = ui.pubForm[rid] = ui.pubForm[rid] || {};
  if (e.target.matches("[data-pubcost]")) { form.cost = e.target.checked; redrawPub(); return; }
  if (e.target.matches("[data-pubdata]")) { pubOpen(rid, pid, { copy_data: e.target.checked }); return; }
  if (e.target.matches("[data-pubname]")) { pubOpen(rid, pid, { name: e.target.value.trim() }); return; }
});
document.addEventListener("input", (e) => {
  const sec = e.target.closest("[data-pubsecret]");
  if (!sec) return;
  const rid = e.target.closest("[data-pubrun]").dataset.pubrun, form = ui.pubForm[rid] = ui.pubForm[rid] || {};
  (form.secrets = form.secrets || {})[sec.dataset.pubsecret] = sec.value;
});

// ------------------------------------------------------------------ which technology (app 2.0.0b33)
// Starting a build may come back with a question instead of a run: Pip asks it in the chat, under your
// message, and the same request goes again with the answer. Nothing has started or cost anything yet.
async function launch(args, ctx) {
  const res = await invoke("start_run", args);
  if (res && res.ask) {
    ui.techAsk = { q: res.ask, args, ctx, pendingAt: ui.pending && ui.pending.at,
      state: { pick: res.ask.kind === "learn" ? null : firstPick(res.ask), text: "", learn: true, remember: true, more: false, busy: false, project: !!ctx.project } };
    ui.chatKey = "";
    return null;
  }
  return res && res.id;
}
async function answerTech(pick) {
  const t = ui.techAsk;
  if (!t || t.state.busy) return;
  if (pick === "cancel") {
    const goal = ui.pending && ui.pending.goal;
    ui.techAsk = null; ui.pending = null; ui.chatKey = "";
    if (goal && t.ctx.kind === "ask") { $("#ask").value = goal; growAsk(); }
    drawAll();
    return;
  }
  const answer = t.q.kind === "learn" ? answerFor(t.q, pick) : answerFor(t.q, t.state.pick, t.state);
  if (t.state.pick === "other" && !answer.text) { $("#tq-text")?.focus(); return; }
  t.state.busy = true; ui.chatKey = ""; drawChat();
  try {
    const id = await invoke("start_run", { ...t.args, place: { ...(t.args.place || {}), tech: answer } });
    if (!id || !id.id) throw new Error("The Bubs app didn't start the run.");
    ui.techAsk = null;
    if (t.ctx.kind === "ask") started(id.id, t.ctx.chatId, t.ctx.folder);
    else if (ui.pending) { ui.pending.id = id.id; refreshRuns(); }
    if (t.ctx.project && answer.remember) refreshProjects();
  } catch (e) { t.state.busy = false; ui.askError = plain(String(e)); }
  ui.chatKey = "";
  drawAll();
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
document.addEventListener("change", (e) => {
  if (!ui.techAsk) return;
  if (e.target.matches("[data-tech-learn]")) ui.techAsk.state.learn = e.target.checked;
  if (e.target.matches("[data-tech-remember]")) ui.techAsk.state.remember = e.target.checked;
});
document.addEventListener("input", (e) => {
  if (e.target.id !== "tq-text" || !ui.techAsk) return;
  ui.techAsk.state.text = e.target.value;
  const go = document.querySelector('[data-tech="go"]');
  if (go) go.disabled = !e.target.value.trim();
});

// Skills Bubs learned from the web: a card under the answer of the run that learned one, until it is kept
// or removed. Kept skills, and removing them, are also in Settings.
async function refreshSkills() {
  try { ui.skills = await invoke("learned_skills"); } catch { ui.skills = []; }
  try { ui.memOffers = await invoke("memory_offers"); } catch { ui.memOffers = []; }
  ui.chatKey = ""; drawChat(); drawSkills();
  if (ui.view === "settings") refreshMemory();
}
/** The chat's runs that have ended. The squad's run stays "live" on screen after it ends, so it counts once it has. */
function endedRuns(chat, liveId) {
  const sq = appSquad();
  const going = liveId && sq && sq.run && sq.run.id === liveId && !sq.run.ended_at;
  return chat.runs.filter((id) => !(going && id === liveId));
}
function learnedCards(chat, liveId) {
  if (!chat) return "";
  const runs = endedRuns(chat, liveId);
  return ui.skills.filter((k) => k.status === "pending" && runs.includes(k.run_id || "")).map((k) =>
    `<li class="msg captain tq-li" data-id="skill-${esc(k.id)}"><span class="m-av">${pip("awake", { size: 28 })}</span><div class="m-main"><div class="tq"><div class="tq-head"><b>Keep the ${esc(k.label)} skill?</b><span>Pip read ${k.sources.length} web page${k.sources.length === 1 ? "" : "s"} for this</span></div>
      <p class="tq-note">The team used these notes for this request. Later requests use them only if you keep them. Web pages wrote them, so have a look first.</p>
      <details class="ap-body"><summary>The notes</summary><pre>${esc(k.body || "")}</pre></details>
      <div class="acts"><button type="button" class="btn primary" data-skill-keep="${esc(k.id)}">Keep it</button><button type="button" class="btn" data-skill-drop="${esc(k.id)}">Remove</button></div></div></div></li>`).join("");
}
async function keepSkill(id, keep) {
  try { await invoke("keep_skill", { id, keep }); } catch (e) { ui.askError = plain(String(e)); }
  refreshSkills();
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#skills-view")) return;      // the Skills page handles its own (skillsview.js)
  const k = e.target.closest("[data-skill-keep]");
  if (k) { keepSkill(k.dataset.skillKeep, true); return; }
  const d = e.target.closest("[data-skill-drop]");
  if (d) keepSkill(d.dataset.skillDrop, false);
});
// Memory that asks first (app 2.0.0b43): one card under a finished request, with the exact words Bubs
// would keep, taken only from what the person typed. Each line can be edited or unticked; nothing is
// kept until "Remember". Unanswered offers change nothing and go away by themselves.
function memoryCards(chat, liveId) {
  if (!chat) return "";
  const runs = endedRuns(chat, liveId);
  const byRun = new Map();
  for (const o of ui.memOffers) if (runs.includes(o.run || "")) (byRun.get(o.run) || byRun.set(o.run, []).get(o.run)).push(o);
  return [...byRun].map(([run, list]) => {
    const d = ui.memDraft[run] || (ui.memDraft[run] = { off: {}, text: {}, every: {}, note: "", busy: false, error: "" });
    const rows = list.map((o) => `<li class="mem-row${d.off[o.id] ? " off" : ""}"><label class="mem-tick"><input type="checkbox" data-mem-tick="${run}:${o.id}" ${d.off[o.id] ? "" : "checked"}><span class="sr">Remember this</span></label>
      <div class="mem-text"><input type="text" maxlength="300" data-mem-text="${run}:${o.id}" value="${esc(d.text[o.id] ?? o.content)}" aria-label="What Bubs would remember">
      <small>${esc(kindWord(o.category))}${o.scope.startsWith("project:") ? ` · <label><input type="checkbox" data-mem-every="${run}:${o.id}" ${d.every[o.id] ? "checked" : ""}> for every chat, not just this project</label>` : " · for every chat"}</small></div></li>`).join("");
    return `<li class="msg captain tq-li" data-id="mem-${esc(run)}"><span class="m-av">${pip("awake", { size: 28 })}</span><div class="m-main"><div class="tq mem-card"><div class="tq-head"><b>Remember for next time?</b><span>From what you wrote</span></div>
      <p class="tq-note">Later requests use what you keep. Change the words if you like. You can see and delete these in Settings.</p>
      <ul class="mem-rows">${rows}</ul>
      <input type="text" class="mem-note" maxlength="300" data-mem-note="${run}" value="${esc(d.note)}" placeholder="Something else to remember (optional)">
      ${d.error ? `<p class="tq-err">${esc(d.error)}</p>` : ""}
      <div class="acts"><button type="button" class="btn primary" data-mem-keep="${run}" ${d.busy ? "disabled" : ""}>Remember</button><button type="button" class="btn" data-mem-skip="${run}" ${d.busy ? "disabled" : ""}>No thanks</button></div></div></div></li>`;
  }).join("");
}
function kindWord(c) {
  return ({ preference: "How you like things", decision: "A decision", procedure: "How to do something", project: "About the project", fact: "About you", summary: "A summary" })[c] || "A note";
}
async function answerMemory(run, keepAny) {
  const d = ui.memDraft[run], list = ui.memOffers.filter((o) => o.run === run);
  if (!d || d.busy) return;
  const keep = [], drop = [];
  for (const o of list) {
    if (!keepAny || d.off[o.id]) { drop.push(o.id); continue; }
    const k = { id: o.id };
    const t = (d.text[o.id] ?? o.content).trim();
    if (t !== o.content) k.content = t;
    if (d.every[o.id]) k.scope = "global";
    keep.push(k);
  }
  const add = keepAny && d.note.trim() ? [{ content: d.note.trim() }] : [];
  d.busy = true; d.error = ""; ui.chatKey = ""; drawChat();
  try {
    const r = await invoke("answer_memory", { run, answer: { keep, drop, add } });
    if (r.refused && r.refused.length) { d.error = "Not kept: " + r.refused.join(" "); d.busy = false; }
    else delete ui.memDraft[run];
  } catch (e) { d.error = plain(String(e)); d.busy = false; }
  await refreshSkills();
}
document.addEventListener("click", (e) => {
  const k = e.target.closest("[data-mem-keep]");
  if (k) { answerMemory(k.dataset.memKeep, true); return; }
  const s = e.target.closest("[data-mem-skip]");
  if (s) answerMemory(s.dataset.memSkip, false);
});
document.addEventListener("change", (e) => {
  const t = e.target;
  const [run, id] = (t.dataset.memTick || t.dataset.memEvery || "").split(":");
  if (!run || !ui.memDraft[run]) return;
  if (t.dataset.memTick) ui.memDraft[run].off[id] = !t.checked;
  else ui.memDraft[run].every[id] = t.checked;
  t.closest(".mem-row")?.classList.toggle("off", !!ui.memDraft[run].off[id]);
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.dataset.memText) { const [run, id] = t.dataset.memText.split(":"); if (ui.memDraft[run]) ui.memDraft[run].text[id] = t.value; }
  else if (t.dataset.memNote && ui.memDraft[t.dataset.memNote]) ui.memDraft[t.dataset.memNote].note = t.value;
});

// Settings: what Bubs remembers. Edit the words, move one between a project and every chat, or forget it.
async function refreshMemory() {
  try { ui.memKept = await invoke("memory_kept"); } catch (e) { ui.memKept = { memories: [], error: plain(String(e)) }; }
  drawMemory();
}
function scopeName(scope) {
  if (!scope.startsWith("project:")) return "Every chat";
  const p = (ui.appProjects || []).find((x) => "project:" + x.id === scope);
  return p ? `Project: ${p.name}` : "One project";
}
function drawMemory() {
  const box = $("#mem-list");
  if (!box || !ui.memKept) return;
  const k = ui.memKept;
  $("#mem-offers").checked = k.offers_on !== false;
  $("#mem-on").checked = k.memory_on !== false;
  const html = k.memories.length ? k.memories.map((m) => `<li data-mem="${m.id}"><input type="text" maxlength="300" value="${esc(m.content)}" data-mem-edit="${m.id}" aria-label="Memory">
      <div class="mem-meta"><small>${esc(kindWord(m.category))} · ${esc(scopeName(m.scope))}${m.used ? ` · used ${m.used} time${m.used === 1 ? "" : "s"}` : ""}</small>
      <span class="acts">${m.scope.startsWith("project:") ? `<button type="button" class="btn small quiet" data-mem-global="${m.id}">Use in every chat</button>` : ""}<button type="button" class="btn small quiet" data-mem-forget="${m.id}">Forget</button></span></div></li>`).join("")
    : `<li class="quiet">Nothing yet. At the end of a request Bubs may ask to remember something you said, like how you like things done.</li>`;
  if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  $("#mem-error").hidden = !k.error; $("#mem-error").textContent = k.error || "";
}
async function memoryDo(fn) {
  try { await fn(); } catch (e) { ui.memKept = { ...(ui.memKept || { memories: [] }), error: plain(String(e)) }; drawMemory(); return; }
  refreshMemory();
}
document.addEventListener("click", (e) => {
  const f = e.target.closest("[data-mem-forget]");
  if (f) { memoryDo(() => invoke("forget_memory", { id: Number(f.dataset.memForget) })); return; }
  const g = e.target.closest("[data-mem-global]");
  if (g) memoryDo(() => invoke("edit_memory", { id: Number(g.dataset.memGlobal), content: null, scope: "global" }));
});
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.dataset.memEdit) {
    const m = (ui.memKept?.memories || []).find((x) => String(x.id) === t.dataset.memEdit);
    if (m && t.value.trim() && t.value.trim() !== m.content) memoryDo(() => invoke("edit_memory", { id: m.id, content: t.value.trim(), scope: null }));
  } else if (t.id === "mem-offers") memoryDo(() => invoke("memory_setting", { what: "offers", on: t.checked }));
  else if (t.id === "mem-on") memoryDo(() => invoke("memory_setting", { what: "memory", on: t.checked }));
});

function drawSkills() {
  const box = $("#skills-list");
  if (!box) return;
  const html = ui.skills.length ? ui.skills.map((k) => `<li><b>${esc(k.label)}</b> <small>${k.status === "kept" ? "kept" : "waiting for you"} · ${esc(String(k.created_at).slice(0, 10))} · ${k.sources.length} source${k.sources.length === 1 ? "" : "s"}</small>
    <span class="acts">${k.status === "kept" ? "" : `<button type="button" class="btn small" data-skill-keep="${esc(k.id)}">Keep</button>`}<button type="button" class="btn small quiet" data-skill-drop="${esc(k.id)}">Remove</button></span></li>`).join("")
    : `<li class="quiet">None yet. When the team builds with a technology Bubs has no skill for, it can read the official docs first and keep them here.</li>`;
  if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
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
  document.body.classList.toggle("project", v === "project");
  $("#project-view").hidden = v !== "project";
  document.body.classList.toggle("knowledge", v === "knowledge");
  $("#knowledge-view").hidden = v !== "knowledge";
  document.body.classList.toggle("services", v === "services");
  $("#services-view").hidden = v !== "services";
  document.body.classList.toggle("skills", v === "skills");
  $("#skills-view").hidden = v !== "skills";
  if (v === "skills") { sk.load(); sf.draw(); }
  document.body.classList.toggle("jobs", v === "jobs");
  $("#jobs-view").hidden = v !== "jobs";
  if (v === "jobs") jb.load();
  if (v === "settings") { refreshSkills(); refreshMemory(); }
  drawSetup();
  if (v === "settings") { fillSettings(); loadAppConfig(); drawVoiceSettings(); drawRunSettings(); drawRaceSettings(); drawPhotoKeys(); loadHosting(); loadGhAccount(); }
  if (v === "project") drawProjectForm();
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

$("#btn-new").onclick = () => { ui.newIn = null; ui.folderNew = ""; openChat("new"); };
$("#chats").addEventListener("click", (e) => {
  const b = e.target.closest("[data-chat]");
  if (b) { openChat(b.dataset.chat); return; }
  const ph = e.target.closest("[data-proj]");
  if (ph) { const id = ph.dataset.proj; ui.openProj.has(id) ? ui.openProj.delete(id) : ui.openProj.add(id); drawSide(); return; }
  const sv = e.target.closest("[data-svcproj]");
  if (sv) { openServices(sv.dataset.svcproj); return; }
  const k = e.target.closest("[data-know]");
  if (k) { openKnowledge(k.dataset.know); return; }
  const ni = e.target.closest("[data-newin]");
  if (ni) { ui.newIn = ni.dataset.newin; ui.folderNew = ""; openChat("new"); return; }
  const ep = e.target.closest("[data-editproj]");
  if (ep) { openProject(ep.dataset.editproj); return; }
  if (e.target.closest("#btn-newproj")) openProject(null);
});
$("#search").addEventListener("input", (e) => { ui.search = e.target.value; drawSide(); });
$("#btn-settings").onclick = () => showView(ui.view === "settings" ? "chat" : "settings");
$("#btn-skills").onclick = () => showView(ui.view === "skills" ? "chat" : "skills");
$("#btn-jobs").onclick = () => showView(ui.view === "jobs" ? "chat" : "jobs");
$("#btn-open-skills").onclick = () => showView("skills");
$("#btn-close-settings").onclick = () => showView("chat");
$("#ai-chip").onclick = () => showView("settings");
$("#chip-model").onclick = () => showView("settings");
$("#cant-note").addEventListener("click", (e) => { if (e.target.closest("[data-open-settings]")) showView("settings"); });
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
  const rp = e.target.closest("[data-reply]");
  if (rp) { ui.replyTo = { run: rp.dataset.run, task: rp.dataset.reply, mid: rp.dataset.mid, draft: "" }; ui.chatScrolled = true; ui.chatKey = ""; drawChat(); setTimeout(() => $("#reply-text")?.focus(), 20); return; }
  if (e.target.closest("[data-replycancel]")) { ui.replyTo = null; ui.chatKey = ""; drawChat(); return; }
  const chf = e.target.closest("[data-chfile]");
  if (chf) { toggleChangedFile(chf.dataset.chrun, chf.dataset.chfile); return; }
  const und = e.target.closest("[data-undo]");
  if (und) { undoChanges(und.dataset.undo); return; }
  const unf = e.target.closest("[data-undofile]");
  if (unf) { undoChanges(unf.dataset.chrun, [unf.dataset.undofile]); return; }
  const rpk = e.target.closest("[data-racepick]");
  if (rpk) { racePick(rpk.dataset.race, rpk.dataset.racepick); return; }
  const rst = e.target.closest("[data-racestop]");
  if (rst) { raceAct(rst.dataset.racestop, "stop"); return; }
  const rdl = e.target.closest("[data-racedelete]");
  if (rdl) { raceAct(rdl.dataset.racedelete, "delete"); return; }
  const red = e.target.closest("[data-redo]");
  if (red) { undoChanges(red.dataset.redo, null, true); return; }
  // Finish this starts a paid run, so it asks once first (1 Jan 2027: it had no confirm step).
  const fin = e.target.closest("[data-finish]");
  if (fin) { const rid = fin.dataset.finish; ui.btState[rid] = { ...(ui.btState[rid] || {}), confirm: true, limit: ui.appCfg && Number(ui.appCfg.run_cost_limit) || null }; ui.btVer++; ui.chatKey = ""; drawChat(); return; }
  const fgo = e.target.closest("[data-finishgo]");
  if (fgo) { finishRun(fgo.dataset.finishgo); return; }
  const fno = e.target.closest("[data-finishno]");
  if (fno) { ui.btState[fno.dataset.finishno] = { ...(ui.btState[fno.dataset.finishno] || {}), confirm: false }; ui.btVer++; ui.chatKey = ""; drawChat(); return; }
  const shot = e.target.closest("[data-btshot]");
  if (shot) { zoomShot(shot.dataset.btrun, shot.dataset.btshot); return; }
  if (e.target.closest(".bt-zoom")) { $(".bt-zoom")?.remove(); return; }
  const kp = e.target.closest("[data-keep]");
  if (kp) { keepMessage(kp.dataset.keep); return; }
  const ans = e.target.closest("[data-answer]");
  if (ans) { answer(ans.dataset.id, ans.dataset.answer !== "skip", ans.dataset.answer === "run"); return; }
  const idea = e.target.closest("[data-idea]");
  if (idea) { const a = $("#ask"); a.value = idea.dataset.idea; growAsk(); drawComposer(); a.focus(); }
});
document.addEventListener("submit", (e) => { if (e.target.closest("[data-replyform]")) { e.preventDefault(); sendReply(); } });
document.addEventListener("input", (e) => { if (e.target.id === "reply-text" && ui.replyTo) ui.replyTo.draft = e.target.value; });
document.addEventListener("keydown", (e) => {
  if (e.target.id === "reply-text" && e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendReply(); return; }
  if (e.ctrlKey && e.code === "Space" && ui.view === "chat") { e.preventDefault(); toggleMic(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") { e.preventDefault(); openChat("new"); }
  if ((e.ctrlKey || e.metaKey) && e.key === ",") { e.preventDefault(); showView("settings"); }
  if (e.key === "Escape" && ["settings", "project", "knowledge"].includes(ui.view)) showView("chat");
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
    if (ui.appOnline && !was) { refreshRuns(); refreshProjects(); loadAppConfig(); pollApprovals(); followApp(); }
    ui.chatKey = "";
    drawAll();
  });
  if (ui.appOnline) { refreshRuns(); refreshProjects(); loadAppConfig(); pollApprovals(); followApp(); }
  setTimeout(() => $("#ask").focus(), 100);
}
start().catch((e) => {
  document.body.innerHTML = `<pre style="padding:16px;font:12px monospace">Bubs couldn't start: ${esc(e)}</pre>`;
});


// ------------------------------------------------------------------ pictures in what Bubs builds (app 2.0.0b51)
// Stock photo keys are saved by Rust in the app's keys file, like AI keys; the page only learns set or not.
// AI pictures need a yes per request: the composer switch, shown only when Settings offers it.
const AIPICS_KEY = "bubs.aiPicsOffer";
function drawAiPics() {
  const b = $("#chip-aipics");
  if (!b) return;
  b.hidden = localStorage.getItem(AIPICS_KEY) !== "1";
  if (b.hidden) ui.aiPics = false;
  b.setAttribute("aria-pressed", ui.aiPics ? "true" : "false");
  b.textContent = ui.aiPics ? "AI pictures: on" : "AI pictures: off";
  b.classList.toggle("on", !!ui.aiPics);
}
async function drawPhotoKeys() {
  const st = $("#photo-state");
  if (!st) return;
  try {
    const r = await invoke("photo_keys");
    const set = Object.entries(r.keys || {}).filter(([, v]) => v).map(([k]) => k === "pexels" ? "Pexels" : "Unsplash");
    st.textContent = set.length ? `Key set for ${set.join(" and ")}. Kept in the app's keys file, which only you can read.` : "No stock photo key yet: builds use your photos or drawings.";
  } catch (e) { st.textContent = plain(String(e)); }
  $("#ai-pics-offer").checked = localStorage.getItem(AIPICS_KEY) === "1";
}
$("#chip-aipics").addEventListener("click", () => { ui.aiPics = !ui.aiPics; drawAiPics(); });
$("#ai-pics-offer").addEventListener("change", (e) => { localStorage.setItem(AIPICS_KEY, e.target.checked ? "1" : "0"); drawAiPics(); });
$("#btn-photo-key").addEventListener("click", async () => {
  const el = $("#photo-key"), key = el.value.trim(), note = $("#photo-note");
  note.classList.remove("err");
  if (!key) { note.textContent = "Paste the key first."; note.classList.add("err"); return; }
  el.value = "";
  try { note.textContent = await invoke("save_key", { provider: $("#photo-key-for").value, key }); }
  catch (e) { note.textContent = plain(String(e)); note.classList.add("err"); }
  drawPhotoKeys();
});
drawAiPics();
drawRaceSettings();
