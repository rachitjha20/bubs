// The home view and the mascot's note: every project at once, what waits for a yes, and which of
// those deserves a note beside the mascot. Pure functions, so tests can run them without a window.

const ORDER = { needs_you: 0, running: 1, finished: 2, idle: 3 };

/**
 * One approval from the Bubs app, in words. The app writes task approvals as "t5 [marketer] Schedule
 * the posts" and tool approvals as "web_fetch (network)". `agents` is the followed squad's agent list,
 * used only to put a name to the role.
 */
export function readApproval(a, agents = []) {
  const s = String(a.summary || "");
  const m = /^(\S+) \[([^\]]+)\] ([\s\S]*)$/.exec(s);
  if (a.kind === "task" && m) {
    const [, task, role, raw] = m;
    const what = shortTask(raw);
    const ag = agents.find((x) => x.id === role);
    return { id: a.id, kind: "task", task, role, who: ag ? ag.name : role, what: what.trim(), text: `wants to go ahead with “${what.trim()}”` };
  }
  const t = /^(\S+) \(([^)]+)\)$/.exec(s);
  if (t) return { id: a.id, kind: "tool", task: null, role: null, who: "A teammate", what: t[1], text: `wants to use ${t[1]} (${t[2]})` };
  return { id: a.id, kind: a.kind || "task", task: null, role: null, who: "A teammate", what: s, text: `wants your OK: ${s}` };
}

/** A task as the app words it for a role ("Your part of: <goal> (your focus: X)") cut to its focus. */
export function shortTask(t) {
  const s = String(t || "").trim();
  const f = /\(your focus: ([^)]+)\)\s*$/i.exec(s);
  const out = f ? f[1].trim() : s.replace(/^Your part of:\s*/i, "");
  const c = out.charAt(0).toUpperCase() + out.slice(1);
  return c.length > 140 ? c.slice(0, 139).trimEnd() + "…" : c;
}

/** Projects for the home view: the ones that need you first, then running, then the rest, newest first. */
export function homeRows(projects, approvals = []) {
  const list = (projects || []).slice().sort((a, b) =>
    (ORDER[a.state] ?? 2) - (ORDER[b.state] ?? 2) || (b.updated_at || 0) - (a.updated_at || 0));
  return list.map((p) => {
    // Approvals live in the Bubs app, so they belong to its row. A plugin job asks inside Claude.
    const asks = p.kind === "app" ? approvals : [];
    const state = asks.length ? "needs_you" : p.state;
    return {
      ...p, state, asks,
      note: state === "needs_you" && !asks.length
        ? (p.kind === "plugin" ? "Waiting for your OK in Claude, where this job runs." : "Waiting for your OK in the Bubs app.")
        : "",
    };
  });
}

/** How far a project has got, in words, for its row. */
export function progressText(p, now = Date.now()) {
  if (p.state === "finished") {
    const when = p.ended_at ? ago(p.ended_at, now) : "";
    return when ? `Finished ${when}` : "Finished";
  }
  if (p.state === "needs_you") return p.tasks_total ? `${p.tasks_done} of ${p.tasks_total} done, waiting for you` : "Waiting for you";
  if (p.state === "running") {
    const w = p.working ? `${p.working} working` : "";
    const d = p.tasks_total ? `${p.tasks_done} of ${p.tasks_total} done` : "";
    return [d, w].filter(Boolean).join(", ") || "Working";
  }
  return "Idle";
}

export function ago(ms, now = Date.now()) {
  const s = Math.max(0, (now - ms) / 1000);
  return s < 90 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : "on " + new Date(ms).toLocaleDateString();
}

/**
 * What the mascot should say next, if anything: an approval it hasn't shown yet, or a project that has
 * just started to need you. `shown` holds the keys already shown, so each thing is said once.
 */
export function nextNote(approvals, projects, shown, agents = []) {
  for (const a of approvals || []) {
    const key = "a:" + a.id;
    if (!shown.has(key)) {
      const r = readApproval(a, agents);
      const app = (projects || []).find((p) => p.kind === "app");
      return { key, approval: r, project: app ? app.id : "app", where: app ? app.name : "the Bubs app", who: r.who, text: r.text };
    }
  }
  for (const p of projects || []) {
    if (p.state !== "needs_you" || p.kind === "app") continue;
    const key = `p:${p.id}:${p.updated_at || 0}`;
    if (!shown.has(key)) {
      return { key, approval: null, project: p.id, where: p.name, who: "The Captain", text: "is waiting for your OK in Claude, where this job runs." };
    }
  }
  return null;
}

/** "Who did what" for a finished run: each done task with its owner, in plan order. */
export function whoDidWhat(sq) {
  if (!sq) return [];
  return sq.tasks.filter((t) => t.status === "done" || t.status === "verified" || t.status === "revised")
    .map((t) => {
      const a = sq.agents.find((x) => x.id === t.agent);
      return { agent: t.agent, name: a ? a.name : t.agent, title: shortTask(t.title || t.id) };
    });
}
