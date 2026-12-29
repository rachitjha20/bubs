// The full window's lists, as pure functions so tests can run them without a window.
import { taskPhase, shortTitle } from "./chat.js";

const DAY = 86400000;

/** Chats grouped Today / Yesterday / Earlier, newest first, filtered by the search words. */
export function chatGroups(chats, runs, search = "", now = Date.now()) {
  const words = String(search || "").toLowerCase().split(/\s+/).filter(Boolean);
  const goals = new Map((runs || []).map((r) => [r.id, String(r.goal || "").toLowerCase()]));
  const hit = (c) => !words.length || words.every((w) => c.title.toLowerCase().includes(w) || c.runs.some((id) => (goals.get(id) || "").includes(w)));
  const today = new Date(now); today.setHours(0, 0, 0, 0);
  const t0 = today.getTime(), y0 = t0 - DAY;
  const groups = [{ label: "Today", chats: [] }, { label: "Yesterday", chats: [] }, { label: "Earlier", chats: [] }];
  for (const c of chats || []) {
    if (!hit(c)) continue;
    const u = Number(c.updated) || 0;
    groups[u >= t0 ? 0 : u >= y0 ? 1 : 2].chats.push(c);
  }
  return groups.filter((g) => g.chats.length);
}

/** The line under a chat's title in the list: its state, in words, and the dot's colour. */
export function chatLine(chat, runs, approvals = []) {
  const last = (runs || []).find((r) => r.id === chat.last) || {};
  const n = chat.runs.length;
  const msgs = `${n} message${n === 1 ? "" : "s"}`;
  if (last.status === "running" || last.status === "starting") {
    if ((approvals || []).length) return { dot: "wait", text: "Needs your OK" };
    const total = Number(last.tasks_total) || 0, done = Number(last.tasks_done) || 0;
    return { dot: "run", text: total ? `Team working, ${done} of ${total} done` : "Team working" };
  }
  if (last.status === "failed" || last.status === "error" || last.status === "interrupted") return { dot: "bad", text: `Ended with problems, ${msgs}` };
  if (last.status === "cancelled") return { dot: "", text: `Stopped, ${msgs}` };
  return { dot: "ok", text: msgs };
}

const FACE = { active: "working", done: "done", unfinished: "thinking", failed: "error", waiting: "thinking", queued: "idle", stopped: "idle" };

/** Who is on this request: Pip first, then each task's owner in plan order, with a line on what they do. */
export function teamRows(sq) {
  if (!sq) return [];
  const runOver = sq.run ? !["running", "starting"].includes(sq.run.status) : !sq.working;
  const order = ["manager", ...new Set(sq.tasks.map((t) => t.agent))];
  const rows = [];
  for (const id of order) {
    const a = sq.agents.find((x) => x.id === id) || (id === "manager" ? { id, name: "Captain", color: "#FF7043" } : null);
    if (!a) continue;
    if (id === "manager") {
      const planned = sq.tasks.length > 0;
      rows.push({ id, name: a.name || "Captain", color: a.color, face: runOver ? "done" : planned ? "idle" : "working", cls: runOver || planned ? "" : "run",
        line: runOver ? "Wrapped it up" : planned ? "Planned it, checks the end" : "Reading your request" });
      continue;
    }
    const mine = sq.tasks.filter((t) => t.agent === id);
    const phases = mine.map((t) => taskPhase(t.status));
    const pick = (p) => mine[phases.indexOf(p)];
    let phase = "queued", t = mine[0];
    for (const p of ["waiting", "active", "failed", "queued", "done"]) if (phases.includes(p)) { phase = p; t = pick(p); break; }
    if (phase === "queued" && phases.includes("done")) phase = "done";
    const title = t ? shortTitle(t.title || t.id, sq.goal) : "";
    const word = { active: "Working", done: "Done", failed: "Failed", waiting: "Needs your OK", queued: "Next", stopped: "Stopped" }[phase];
    rows.push({ id, name: a.name, color: a.color, face: FACE[phase], cls: phase === "active" ? "run" : phase === "waiting" ? "wait" : "",
      line: title ? `${word}: ${title}` : word });
  }
  return rows;
}

/** The AI the team uses, for the chip at the foot of the chat list and in the message box. */
export function aiLabel(setup, cfg, online, engine) {
  if (!online) {
    const missing = engine && engine.state === "missing";
    return { cls: missing ? "warn" : "", name: missing ? "No engine" : "Getting ready…", short: "AI", limit: "" };
  }
  const s = setup || {};
  const lim = cfg && Number(cfg.run_cost_limit);
  const limit = lim ? `$${lim.toFixed(2)} a request` : "";
  if (s.offline) return { cls: "warn", name: "Demo model: pick an AI", short: "Demo model", limit };
  if (s.key_missing) return { cls: "warn", name: `${s.provider || "AI"}: add a key`, short: "Add a key", limit };
  const model = s.model || (cfg && cfg.model) || "";
  const prov = s.provider || (cfg && cfg.provider) || "";
  return { cls: "on", name: model || prov || "AI", short: model || prov || "AI", limit };
}

/** How far this request has got, for the top of the team panel. */
export function progressOf(sq) {
  if (!sq || !sq.run) return null;
  const m = sq.metrics, total = m.tasksTotal, done = m.tasksDone;
  const over = !["running", "starting"].includes(sq.run.status);
  const bad = ["failed", "error", "interrupted"].includes(sq.run.status);
  if (!total) return { head: over ? (bad ? "Stopped" : "Finished") : "Planning", sub: over ? "" : "Pip is making a plan", pct: over ? 100 : 6, cls: bad ? "bad" : over ? "ok" : "" };
  return { head: `${done} of ${total}`, sub: over ? (bad ? "parts done, then it ended with problems" : sq.run.status === "cancelled" ? "parts done, then you stopped it" : "parts done") : "parts done so far",
    pct: Math.round((done / total) * 100), cls: bad ? "bad" : over ? "ok" : "" };
}
