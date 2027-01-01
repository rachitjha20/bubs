import { friendlyError } from "./chat.js";

// Chats in the Bubs app: a run and the follow-ups sent after it. The app records which run each
// follow-up continues (`after` in GET /api/runs, app 2.0.0b17), and every task of a follow-up sees the
// earlier run's request and answer, so a chat remembers what was said before. Older apps don't record it:
// then each run is a chat of its own.

/**
 * Group the app's runs (newest first, as Rust sends them) into chats, newest activity first.
 * @returns [{ id, title, runs: [ids, oldest first], last, status, updated }]
 */
export function groupChats(runs) {
  const list = Array.isArray(runs) ? runs : [];
  const byId = new Map(list.map((r) => [r.id, r]));
  // Two AIs race (app 2.0.0b59): both racers' runs belong to racer A's place in the chat, which shows the race.
  const racerA = new Map(list.filter((r) => r.race && r.race_side === "a").map((r) => [r.race, r]));
  const asA = (r) => (r.race && r.race_side === "b" && racerA.get(r.race)) || r;
  const root = (r) => {
    let cur = asA(r);
    for (let hops = 0; cur.after && byId.has(cur.after) && hops < 200; hops++) cur = asA(byId.get(cur.after));
    return cur.id;
  };
  const chats = new Map();
  for (const r of [...list].sort((a, b) => (a.started_at || 0) - (b.started_at || 0))) {
    if (asA(r) !== r) continue;
    const id = root(r);
    if (!chats.has(id)) chats.set(id, { id, title: (byId.get(id).goal || "").trim() || "Untitled", runs: [] });
    chats.get(id).runs.push(r.id);
  }
  return [...chats.values()].map((c) => {
    const last = byId.get(c.runs[c.runs.length - 1]);
    // The folder the chat works in: the newest run that had one (app 2.0.0b27 keeps it with the run).
    const withFolder = [...c.runs].reverse().map((id) => byId.get(id)).find((r) => r && r.folder);
    // The project a chat belongs to (app 2.0.0b30): the one its first run was sent in.
    const first = byId.get(c.runs[0]);
    return { ...c, last: last.id, status: last.status || "", updated: last.ended_at || last.started_at || 0, folder: withFolder ? withFolder.folder : null,
      project: (first && first.project) || null };
  }).sort((a, b) => b.updated - a.updated);
}

/** The chat a run belongs to, if any. */
export function chatOf(chats, runId) {
  return runId ? (chats || []).find((c) => c.runs.includes(runId)) || null : null;
}

/** Which run a new message in this chat follows up on: its last run, once that has ended. */
export function followUpOf(chat, runs) {
  if (!chat || !chat.runs.length) return null;
  const last = chat.last || chat.runs[chat.runs.length - 1];
  const r = (runs || []).find((x) => x.id === last);
  return r && ["running", "starting"].includes(r.status) ? null : last;
}

/**
 * Earlier turns of a chat as chat messages: your request, then the Captain's answer. `turns` come from
 * Rust (chat_turns), in order; the run on screen live (liveId) is drawn by buildChat instead.
 */
export function historyMessages(turns, liveId) {
  const out = [];
  for (const t of turns || []) {
    if (!t || !t.id || t.id === liveId) continue;
    if (t.missing) {
      out.push({ id: `h-${t.id}-gone`, from: "manager", kind: "note", at: null, text: "An earlier message here isn't in the Bubs app any more." });
      continue;
    }
    out.push({ id: `h-${t.id}-goal`, from: "you", kind: "request", text: t.goal || "", at: t.started_at || null });
    const ok = t.status === "done" || t.status === "ok";
    const totals = t.tasks_total ? `${t.tasks_done} of ${t.tasks_total} tasks done.` : "";
    out.push({ id: `h-${t.id}-final`, from: "manager", kind: "final", at: t.ended_at || t.started_at || null, status: t.status,
      text: t.final_output || "", reason: t.final_output ? "" : t.error ? friendlyError(t.error).text : t.final_reason || "", history: true, run: t.id,
      summary: ok ? `Done. ${totals}`.trim() : t.status === "cancelled" ? `Stopped. ${totals}`.trim()
        : `Ended with "${t.status || "an error"}". ${totals}`.trim() });
  }
  return out;
}

/** A short, human time for the chat list: "14:05" today, "Yesterday", or "24 Dec". */
export function when(ms, now = Date.now()) {
  if (!ms) return "";
  const d = new Date(ms), n = new Date(now);
  if (d.toDateString() === n.toDateString()) return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  const y = new Date(now - 86400000);
  if (d.toDateString() === y.toDateString()) return "Yesterday";
  return d.toLocaleDateString([], { day: "numeric", month: "short" });
}
