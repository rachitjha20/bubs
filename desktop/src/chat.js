// The squad's work as a team chat, made only from what the backend reports. Nothing here is scripted
// chatter: every message stands for something real.
//
//   your request          the run's goal
//   Captain: checking     the run started (or the plugin's job has a goal)
//   Captain: the plan     the tasks the Captain planned, and who has each one
//   Captain → @agent      one hand-off per task, when the task was created
//   agent: on it          the task started
//   agent: working…       the task is running now: its streamed output (Bubs app), the tool it's using,
//                         and how long it has been going
//   agent: done / failed  the task ended: its own output (Bubs app) or its title, tokens, the reason
//   Captain: needs you    approvals waiting, blocked tasks
//   Captain: wrap-up      the run ended: the Captain's final answer (Bubs app), or the totals
//
// Times come from the backend; messages without a time keep their place in this order.

const ACTIVE = new Set(["running", "working", "revising", "retry_wait"]);
const DONE = new Set(["done", "verified", "revised", "succeeded", "closed"]);
const FAILED = new Set(["failed", "error"]);
const WAITING = new Set(["needs_approval", "blocked"]);

export function taskPhase(status) {
  const s = String(status || "").toLowerCase();
  if (ACTIVE.has(s)) return "active";
  if (s === "unfinished") return "unfinished";     // answered, but the work isn't finished (app 2.0.0b31)
  if (DONE.has(s)) return "done";
  if (FAILED.has(s)) return "failed";
  if (WAITING.has(s)) return "waiting";
  if (s === "cancelled" || s === "skipped") return "stopped";
  return "queued";
}

/**
 * A task's title for the chat. A plan the app made without the Captain repeats your whole request in every
 * title ("Your part of: <request> (your focus: ...)"); the chat shows the focus instead, and nothing over
 * about 90 characters.
 */
export function shortTitle(title, goal = "") {
  let t = String(title || "").trim();
  const g = String(goal || "").trim();
  const focus = t.match(/\(your focus: ([^)]+)\)\s*$/i);
  if (focus && (g.length > 30 && t.includes(g.slice(0, 30)) || /^your part of:/i.test(t))) {
    t = focus[1].trim();
    t = t[0].toUpperCase() + t.slice(1);
  } else if (g.length > 30 && t.includes(g)) {
    t = t.replace(g, "your request").replace(/\s+/g, " ");
  }
  return t.length > 90 ? t.slice(0, 88).trimEnd() + "…" : t;
}

// Errors from the app as plain words, with what to do next. The app's own text stays in `raw`.
const ERRORS = [
  [/not valid JSON|unterminated|max_tokens|cut off|length limit|stop_reason.*length/i,
    "The AI's reply came back cut off or garbled, often because it ran past the reply length.",
    "Try again, or raise Reply length under More AI options in Settings."],
  [/\b401\b|\b403\b|auth|api key|refused the key|invalid.*key|permission/i,
    "The AI provider didn't accept the key.", "Check the key in Settings."],
  [/\b429\b|rate.?limit|overloaded|too many requests|quota/i,
    "The AI provider is busy or this key hit its limit.", "Wait a minute and try again, or set a backup AI in Settings."],
  [/timed? ?out|timeout/i, "The AI took too long to answer.", "Try again. A smaller request finishes faster."],
  [/cost limit|over budget|spending|token limit/i, "This request hit the spending limit you set.",
    "Raise the limit per run in Settings, or ask for less in one go."],
  [/network|connect|resolve|unreachable|ssl|certificate/i, "The AI provider couldn't be reached.", "Check the internet connection and try again."],
];
export function friendlyError(text) {
  const raw = String(text || "").trim();
  for (const [re, what, next] of ERRORS) if (re.test(raw)) return { text: what, next, raw };
  return { text: raw || "It didn't work out.", next: "", raw };
}

function plural(n, one, many = one + "s") {
  return `${n} ${n === 1 ? one : many}`;
}

/**
 * @param sq    normalize()'d squad
 * @param live  per-task live state from foldActivity() (Bubs app only)
 * @returns { messages, working } where working lists who is busy right now
 */
export function buildChat(sq, live = {}) {
  if (!sq || (!sq.goal && !sq.tasks.length && !sq.agents.some((a) => a.state !== "idle"))) {
    return { messages: [], working: [] };
  }
  const byId = Object.fromEntries(sq.agents.map((a) => [a.id, a]));
  const who = (id) => byId[id] || { id, name: id, emoji: "", color: "#9C9381", team: "custom", summary: "" };
  const run = sq.run || null;
  const runStart = run ? toTime(run.started_at) : null;
  const firstTask = Math.min(...sq.tasks.map((t) => t.created ?? t.started ?? Infinity));
  const t0 = runStart ?? (Number.isFinite(firstTask) ? firstTask : null);
  const cap = "manager";
  const outputs = (sq.detail && sq.detail.outputs) || {};
  const capState = (byId[cap] || {}).state || "idle";
  const runOver = run ? run.status !== "running" && run.status !== "starting" : capState === "done";
  const msgs = [];
  const push = (m) => msgs.push({ typing: false, ...m, seq: msgs.length });

  if (sq.goal) push({ id: "goal", from: "you", kind: "request", text: sq.goal, at: t0 });
  push({ id: "check", from: cap, kind: "note", at: t0,
    text: sq.tasks.length ? "Got it. I've read your request and worked out who's needed."
      : runOver ? "Got it." : "Got it. Reading your request and working out who's needed…",
    typing: !sq.tasks.length && !runOver && capState !== "idle" });

  if (sq.tasks.length) {
    const people = new Set(sq.tasks.map((t) => t.agent));
    push({ id: "plan", from: cap, kind: "plan", at: t0,
      text: `Here's the plan: ${plural(sq.tasks.length, "task")} for ${plural(people.size, "teammate")}.`,
      items: sq.tasks.map((t) => ({ id: t.id, agent: who(t.agent), title: shortTitle(t.title, sq.goal), phase: taskPhase(t.status) })) });
  }

  const working = [];
  // Tasks come in the order the Captain planned (the app) or created them (the plugin).
  // The Captain hands everything out first, then each teammate reports in.
  for (const t of sq.tasks) {
    t.short = shortTitle(t.title, sq.goal);
    push({ id: `assign-${t.id}`, from: cap, kind: "assign", to: who(t.agent), at: t.created ?? t0, task: t.id,
      text: t.short || `Task ${t.id}` });
  }
  for (const t of sq.tasks) {
    const a = who(t.agent), phase = taskPhase(t.status), lv = live[t.id] || {};
    if (phase === "queued" || phase === "stopped" && !t.started) {
      if (phase === "stopped") push({ id: `stop-${t.id}`, from: t.agent, kind: "stopped", at: t.ended, task: t.id,
        text: `Didn't start: the run ${run ? run.status : "stopped"} first.` });
      continue;
    }
    if (t.started || phase !== "waiting") {
      push({ id: `start-${t.id}`, from: t.agent, kind: "start", at: t.started ?? t.created, task: t.id,
        text: `On it${t.attempts > 1 ? ` (attempt ${t.attempts})` : ""}.` });
    }
    if (phase === "active") {
      const text = (lv.text || "").trim();
      push({ id: `work-${t.id}`, from: t.agent, kind: "progress", typing: true, at: null, task: t.id,
        since: t.started, text, tool: lv.tool || "", tokens: t.tokens });
      working.push({ agent: a, task: t.id, since: t.started });
    } else if (phase === "done" || phase === "unfinished") {
      push({ id: `done-${t.id}`, from: t.agent, kind: "done", at: t.ended, task: t.id,
        text: outputs[t.id] || (lv.text || "").trim() || "", title: t.short, tokens: t.tokens,
        unfinished: phase === "unfinished" ? String(t.reason || "the work isn't finished") : "" });
    } else if (phase === "failed") {
      const e = friendlyError(t.reason);
      push({ id: `fail-${t.id}`, from: t.agent, kind: "failed", at: t.ended, task: t.id,
        text: e.text, next: e.next, raw: e.raw, tokens: t.tokens });
    } else if (phase === "waiting") {
      push({ id: `wait-${t.id}`, from: cap, kind: "attention", at: t.started ?? t.created, task: t.id,
        text: t.status === "blocked" ? `${a.name} is stuck on “${t.short || t.id}”. It needs a decision from you before it can go on.`
          : `${a.name} wants to go ahead with “${t.short || t.id}”. It waits for your OK${sq.kind === "app" ? " in the Bubs app, under Approvals" : ""}.` });
    } else if (phase === "stopped") {
      push({ id: `stop-${t.id}`, from: t.agent, kind: "stopped", at: t.ended, task: t.id, text: "Stopped." });
    }
  }

  // Agents busy on something that isn't a task in the list (the plugin's `bubs.py set`, a Captain step).
  const hasTask = new Set(sq.tasks.map((t) => t.agent));
  for (const a of sq.agents) {
    if (a.id === cap || hasTask.has(a.id) || (a.state !== "working" && a.state !== "thinking")) continue;
    push({ id: `busy-${a.id}`, from: a.id, kind: "progress", typing: true, at: null, text: "", note: a.task,
      since: toTime(a.updated), tokens: a.tokens });
    working.push({ agent: a, task: null, since: toTime(a.updated) });
  }

  const pending = Number(sq.attention && sq.attention.approvals) || 0;
  const waitingTasks = sq.tasks.filter((t) => taskPhase(t.status) === "waiting").length;
  if (pending > waitingTasks) push({ id: "approvals", from: cap, kind: "attention", at: null,
    text: `${plural(pending, "step")} ${pending === 1 ? "is" : "are"} waiting for your OK.` });

  const allEnded = sq.tasks.length > 0 && sq.tasks.every((t) => ["done", "unfinished", "failed", "stopped"].includes(taskPhase(t.status)));
  if (!runOver && allEnded && capState === "working") {
    const lv = live.synthesis || {};
    push({ id: "synth", from: cap, kind: "progress", typing: true, at: null, text: (lv.text || "").trim(),
      note: "Pulling everyone's work together into one answer…", since: null });
    working.push({ agent: who(cap), task: "synthesis", since: null });
  }
  if (runOver && (sq.goal || sq.tasks.length)) {
    const m = sq.metrics, d = sq.detail || {};
    const status = run ? run.status : "done";
    const totals = `${m.tasksDone} of ${plural(m.tasksTotal, "task")} done, ${m.tokensUsed.toLocaleString()} tokens`;
    // When nothing got done, say why in plain words and what to try, from the first task that failed.
    const firstFail = sq.tasks.find((t) => taskPhase(t.status) === "failed" && t.reason);
    const why = !d.final_output && m.tasksDone === 0 && firstFail ? friendlyError(firstFail.reason) : null;
    push({ id: "final", from: cap, kind: "final", at: run ? toTime(run.ended_at) : null, status,
      text: d.final_output || "", reason: why ? `Nothing got finished. ${why.text} ${why.next}`.trim() : d.final_reason || "",
      summary: status === "ok" || status === "done" ? `All done. ${totals}.`
        : status === "cancelled" ? `Stopped at your request. ${totals}.`
        : `The run ended with "${status}". ${totals}.` });
  }

  // Chronological, keeping the order above for messages without a time and for ties.
  let last = -Infinity;
  for (const m of msgs) {
    if (m.at == null) m.sortAt = Number.isFinite(last) ? last : 0;
    else { m.sortAt = m.at; last = Math.max(last, m.at); }
  }
  const live_ = msgs.filter((m) => m.typing);
  const rest = msgs.filter((m) => !m.typing).sort((a, b) => a.sortAt - b.sortAt || a.seq - b.seq);
  // Who's typing goes last, as in any chat.
  return { messages: [...rest, ...live_], working };
}

function toTime(v) {
  if (v == null || v === "") return null;
  if (typeof v === "number") return v > 1e12 ? v : v * 1000;
  const n = Date.parse(v);
  return Number.isNaN(n) ? null : n;
}

export function elapsed(since, now = Date.now()) {
  if (!since) return "";
  const s = Math.max(0, Math.round((now - since) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}

// ------------------------------------------------------------------ the message box
//
// Only the Bubs app takes work from here. The plugin's team runs inside Claude, so with the plugin the box
// says where to ask instead. Rust checks all of this again before it sends anything.

/**
 * What the message box can do right now.
 * ctx (optional): { appOnline, setup, otherChat } — whether the Bubs app answers (it takes requests even
 * while the panel shows a plugin job), what it said about its AI model ({ provider, key_missing, offline }),
 * whether the run going now belongs to a chat other than the one on screen, and appBusy (the app is on a run).
 * action: "start" (offer to start the Bubs app), "setup" (open Settings), or null.
 */
export function composerState(conn, sq, sending = false, ctx = {}) {
  const c = conn || {};
  const running = !!(sq && sq.run && (sq.run.status === "running" || sq.run.status === "starting"));
  const appOnline = ctx.appOnline ?? (c.state === "online" && c.kind === "app");
  const setup = ctx.setup || null;
  if (sending) {
    return { mode: "sending", enabled: false, canStop: false, action: null,
      placeholder: "Handing it to the Captain…", note: "The Captain is reading your request and making a plan." };
  }
  if (!appOnline && ctx.engine && ctx.engine.state !== "off") {
    // Desktop's own engine: nothing to start by hand, it comes up by itself (or says why it can't).
    const missing = ctx.engine.state === "missing";
    return { mode: missing ? "noengine" : "starting", enabled: false, canStop: false, action: null,
      placeholder: missing ? "Bubs has no engine" : "Bubs is getting ready…",
      note: ctx.engine.note || "Bubs is starting its engine. This takes a few seconds." };
  }
  if (!appOnline) {
    if (c.state === "online" && c.kind === "plugin") {
      return { mode: "plugin", enabled: false, canStop: false, action: "start", placeholder: "Ask in Claude with /bubs",
        note: "This job's team works inside Claude, so ask there with /bubs. To type requests here instead, start the Bubs app." };
    }
    return { mode: "offline", enabled: false, canStop: false, action: "start", placeholder: "Start the Bubs app to type here",
      note: "Typing here needs the Bubs app, and it isn't running. Start it, and the box turns on by itself." };
  }
  // The app's own run: the squad's when the panel shows the app, else what the project list says.
  const appBusy = ctx.appBusy ?? (running && sq.kind !== "plugin");
  if (appBusy) {
    return { mode: "busy", enabled: false, canStop: running && !!sq.run.id && sq.kind !== "plugin" && !ctx.otherChat, action: null, placeholder: "The team is on a run…",
      note: ctx.otherChat ? "The team is on a run in another chat. One run at a time: send this when it finishes."
        : "One run at a time. Send the next request when this one finishes, or stop it." };
  }
  if (setup && setup.key_missing) {
    return { mode: "nokey", enabled: false, canStop: false, action: "setup", placeholder: "Add an AI key in Settings",
      note: `The Bubs app has no AI key for ${setup.provider || "its provider"} yet. Add one in Settings, and the box turns on.` };
  }
  const demo = setup && setup.offline;
  return { mode: "ready", enabled: true, canStop: false, action: demo ? "setup" : null,
    placeholder: c.kind === "plugin" ? "Ask the Bubs app's team…" : "Ask the team…",
    note: demo ? "The Bubs app is on its offline demo model, so answers are only samples. Pick an AI model in Settings."
      : c.kind === "plugin" ? "This goes to the Bubs app's team, in a new chat. The plugin job here carries on in Claude."
      : "Enter sends it to the Captain. Shift+Enter starts a new line." };
}

/** The conversation while the app plans a request you just sent (it answers once the plan is made). */
export function pendingChat(goal, at) {
  return [
    { id: "pending-goal", from: "you", kind: "request", text: goal, at, typing: false, seq: 0 },
    { id: "pending-check", from: "manager", kind: "note", at, typing: true, seq: 1,
      text: "Got it. Reading your request and working out who's needed…" },
  ];
}
