// Turns what a Bubs backend sends into one squad model the page draws. No made-up agents or numbers:
// an agent is shown only if the backend's roster (or its agent list) has it, and every number is the
// backend's own. Both backends answer in the plugin widget's status.json shape; the app adds
// `run`, `attention` and `tokens_kind`.

export const STATE_RANK = { working: 0, thinking: 1, error: 2, done: 3, idle: 4 };
const KNOWN_STATES = new Set(Object.keys(STATE_RANK));

// Agent groups, in the website's colours. Anything else gets a colour from its name.
export const TEAM_COLORS = {
  lead: "#FF7043", core: "#9C9381", strategy: "#E7B94C", product: "#D9A9B7",
  engineering: "#287C78", growth: "#F2946F", operations: "#7E96C4", ops: "#7E96C4", custom: "#8E7CC3",
};
const TEAM_ORDER = ["lead", "core", "strategy", "product", "engineering", "growth", "operations", "ops", "custom"];

export function hashColor(s) {
  let h = 0;
  for (const c of String(s)) h = (h * 31 + c.codePointAt(0)) >>> 0;
  return `hsl(${h % 360} 45% 52%)`;
}

export function teamColor(team) {
  return TEAM_COLORS[team] || hashColor(team || "team");
}

const PLUGIN_ATTENTION = new Set(["NEEDS_APPROVAL", "BLOCKED"]);

function state(s) {
  const v = String(s || "idle").toLowerCase();
  return KNOWN_STATES.has(v) ? v : "idle";
}

function agentRole(id) {
  // Event roles from the app say "captain" for the Captain, whose squad id is "manager".
  return id === "captain" ? "manager" : id;
}

export function normalize(kind, d) {
  d = d && typeof d === "object" ? d : {};
  const roster = d.roster && typeof d.roster === "object" ? d.roster : {};
  const raw = d.agents && typeof d.agents === "object" ? d.agents : {};
  const ids = [...new Set([...Object.keys(roster), ...Object.keys(raw)])];
  const agents = ids.map((id) => {
    const r = roster[id] || {}, a = raw[id] || {};
    const team = r.team || (id === "manager" ? "lead" : "custom");
    return {
      id,
      name: r.name || id,
      emoji: r.emoji || "",
      // The group colour wins, so the plugin and the app draw a role the same way; a roster colour is kept for its own groups.
      color: TEAM_COLORS[team] || r.color || teamColor(team),
      team,
      summary: r.summary || "",
      state: state(a.state),
      task: a.task || "",
      tokens: Number(a.tokens) || 0,
      tokensKind: a.tokens_kind || (kind === "plugin" ? (a.tokens_measured ? "measured" : "reported") : "none"),
      updated: a.updated ?? null,
    };
  });
  agents.sort((x, y) => (x.id === "manager" ? -1 : y.id === "manager" ? 1 : 0)
    || teamIndex(x.team) - teamIndex(y.team) || x.team.localeCompare(y.team)
    || STATE_RANK[x.state] - STATE_RANK[y.state] || x.name.localeCompare(y.name));
  const categories = [...new Set(agents.map((a) => a.team))];

  const m = d.metrics || {};
  const metrics = {
    tokensUsed: Number(m.tokens_used) || 0,
    tokensKind: m.tokens_kind || null,
    budget: m.budget ?? null,
    budgetPct: m.budget_pct ?? null,
    tasksDone: Number(m.tasks_done) || 0,
    tasksTotal: Number(m.tasks_total) || 0,
    efficiency: Number(m.efficiency) || 0,
    mode: m.mode || null,
  };

  const tasks = (Array.isArray(d.tasks) ? d.tasks : []).map((t) => ({
    id: String(t.id ?? ""),
    title: t.title || "",
    agent: agentRole(t.agent || ""),
    status: String(t.state || t.status || "").toLowerCase(),
    rawState: t.state || t.status || "",
    tokens: Number(t.tokens) || 0,
    reason: t.reason || (t.failure && t.failure.reason) || "",
    created: toMs(t.created),
    started: toMs(t.started_at),
    ended: toMs(t.ended_at ?? t.completed_at),
    attempts: Number(t.attempts) || 0,
  }));
  const events = (Array.isArray(d.events) ? d.events : []).map((e) => ({ t: e.t ?? null, at: toMs(e.t), msg: String(e.msg || "") }));

  const reasons = [];
  const pending = Number(d.attention && d.attention.pending_approvals) || 0;
  if (pending) reasons.push(`${pending} approval${pending === 1 ? "" : "s"} waiting in the Bubs app`);
  for (const t of Array.isArray(d.tasks) ? d.tasks : []) {
    if (PLUGIN_ATTENTION.has(t.state)) reasons.push(`${t.id} ${t.state === "BLOCKED" ? "is blocked" : "needs approval"}`);
  }
  for (const a of agents) if (a.state === "error") reasons.push(`${a.name} hit an error`);

  const working = agents.filter((a) => a.state === "working" || a.state === "thinking").length;
  return {
    kind, goal: d.goal || "", run: d.run || null, agents, categories, metrics, tasks, events,
    detail: d.detail && typeof d.detail === "object" ? d.detail : null,
    attention: { count: reasons.length, reasons, approvals: pending }, working,
  };
}

/** Milliseconds since the epoch from Unix seconds (the plugin) or an ISO time (the app); null if neither. */
export function toMs(v) {
  if (v == null || v === "") return null;
  if (typeof v === "number") return v > 1e12 ? v : v * 1000;
  const n = Date.parse(v);
  return Number.isNaN(n) ? null : n;
}

function teamIndex(t) {
  const i = TEAM_ORDER.indexOf(t);
  return i < 0 ? TEAM_ORDER.length : i;
}

/** Events that mention this agent, newest last. Matches the plugin's "<id> → state" lines and task ids. */
export function eventsFor(squad, agent) {
  const taskIds = new Set(squad.tasks.filter((t) => t.agent === agent.id).map((t) => t.id));
  return squad.events.filter((e) => e.msg.startsWith(agent.id + " ") || e.msg.includes(`[${agent.id}]`)
    || [...taskIds].some((id) => e.msg.startsWith(id + ":") || e.msg.startsWith(id + " ")));
}

export function fmtTokens(n) {
  n = Number(n) || 0;
  if (n >= 1e6) return (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(n >= 1e5 ? 0 : 1) + "k";
  return String(n);
}

export const KIND_LABEL = {
  actual: "from the provider", estimated: "estimated by Bubs", mixed: "part provider, part estimated",
  unknown: "the provider gave no numbers", none: "no calls yet", measured: "measured", reported: "as reported",
};

/** Live run events (app only) folded into per-task live state. Returns a new map. */
export function foldActivity(live, ev) {
  const next = { ...live };
  const task = ev.task;
  if (!task) return next;
  const cur = next[task] || { role: agentRole(ev.role || ""), text: "", status: "", phase: "" };
  if (ev.type === "task_start" || ev.type === "text_reset") next[task] = { ...cur, text: "", status: "running", phase: ev.phase || cur.phase };
  else if (ev.type === "text") next[task] = { ...cur, text: (cur.text + String(ev.text || "")).slice(-1200) };
  else if (ev.type === "task_end") next[task] = { ...cur, status: ev.status || "done" };
  else if (ev.type === "tool") next[task] = { ...cur, tool: ev.tool };
  return next;
}
