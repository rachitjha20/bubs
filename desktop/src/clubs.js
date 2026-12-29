// Projects in the full window (Bubs app 2.0.0b30): chats grouped under one name, sharing one folder, the
// permissions chosen when the project was set up, and knowledge every chat in it starts with. Pure
// helpers here, so they can be tested without a window.

export const PROJECT_COLORS = ["#3E8E7E", "#7C5CD6", "#E2725B", "#2F7FC1", "#C98A1B", "#C2508A"];

/** The permission choices a new project starts with. */
export function defaultPermissions() {
  return { save_files: true, run_check: false, run_check_ask: "run" };
}

export const RUN_ASK = [
  ["never", "Never ask"],
  ["run", "Ask once a request"],
  ["each", "Ask every time"],
];

/** The project's permissions, in a few words, for the rail and the title bar. */
export function permsSummary(p) {
  const x = (p && p.permissions) || {};
  const parts = [x.save_files ? "saves new files without asking" : "asks before saving"];
  if (x.run_check) parts.push(x.run_check_ask === "never" ? "runs code without asking" : x.run_check_ask === "each" ? "asks before each command" : "asks once to run code");
  return parts.join(", ");
}

/** Split chats into each project's chats and the ones outside any project. */
export function splitChats(chats, projects) {
  const known = new Set((projects || []).map((p) => p.id));
  const by = new Map((projects || []).map((p) => [p.id, []]));
  const loose = [];
  for (const c of chats || []) (c.project && known.has(c.project) ? by.get(c.project) : loose).push(c);
  return { by, loose };
}

/** Runs in a chat that reply to one teammate's message: run id -> {run, task}. */
export function repliesIn(chat, runs) {
  const ids = new Set((chat && chat.runs) || []);
  const out = new Map();
  for (const r of runs || []) if (ids.has(r.id) && r.reply_run && r.reply_task) out.set(r.id, { run: r.reply_run, task: r.reply_task, role: r.reply_role || "" });
  return out;
}

/** How many replies each message has: "run/task" -> count. */
export function replyCounts(replies) {
  const n = new Map();
  for (const v of replies.values()) n.set(`${v.run}/${v.task}`, (n.get(`${v.run}/${v.task}`) || 0) + 1);
  return n;
}

/** Can this message take a reply? Only a teammate's finished part of a run that has ended. */
export function canReply(m, runId, running) {
  return !!(m && runId && !running && m.task && (m.kind === "done" || m.kind === "failed") && m.from !== "you");
}

/** The title Bubs keeps for a message added to the project's knowledge. */
export function keepTitle(text, who) {
  const first = String(text || "").trim().split("\n").find((l) => l.trim()) || "";
  const t = first.replace(/^[#>*\-\s]+/, "").replace(/\*\*/g, "").trim();
  const cut = t.length > 80 ? t.slice(0, 79).trimEnd() + "…" : t;
  return cut || `${who || "A teammate"}'s message`;
}

/** "the developer's part" from a role id such as "frontend-developer". */
export function roleWords(role) {
  const r = String(role || "").replace(/[-_]+/g, " ").trim();
  return r ? `the ${r}'s part` : "one part";
}
