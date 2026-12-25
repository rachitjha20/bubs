// node --test: the squad model the page draws, from fixtures captured from the real backends
// (bubs.py serve's /status.json and bubs-app's /api/squad).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { normalize, eventsFor, fmtTokens, foldActivity, teamColor } from "../src/squad.js";

const load = (n) => JSON.parse(readFileSync(new URL(`./fixtures/${n}.json`, import.meta.url)));

test("plugin status.json: every roster agent, Captain first, real numbers", () => {
  const raw = load("plugin-status");
  const sq = normalize("plugin", raw);
  assert.equal(sq.agents.length, Object.keys(raw.roster).length);
  assert.equal(sq.agents[0].id, "manager");
  const r = sq.agents.find((a) => a.id === "researcher");
  assert.equal(r.state, raw.agents.researcher.state);
  assert.equal(r.tokens, raw.agents.researcher.tokens);
  assert.equal(r.color, teamColor(raw.roster.researcher.team));
  assert.equal(sq.agents[0].color, "#FF7043");
  assert.equal(sq.metrics.tokensUsed, raw.metrics.tokens_used);
  assert.equal(sq.metrics.budget, raw.metrics.budget);
  assert.ok(sq.categories.includes("core"));
  assert.ok(eventsFor(sq, r).some((e) => e.msg.startsWith("researcher ")));
});

test("app /api/squad: run, token kinds, group colours when the app gives none", () => {
  const raw = load("app-squad");
  const sq = normalize("app", raw);
  assert.equal(sq.run.id, raw.run.id);
  assert.equal(sq.goal, raw.goal);
  const used = sq.agents.filter((a) => a.tokens > 0);
  assert.ok(used.length > 0);
  assert.equal(used.reduce((s, a) => s + a.tokens, 0), raw.metrics.tokens_used);
  for (const a of sq.agents) assert.equal(a.color, teamColor(a.team));
});

test("nothing is invented from an empty or broken answer", () => {
  for (const d of [null, {}, { agents: "x", roster: 5, tasks: {}, events: null }]) {
    const sq = normalize("plugin", d);
    assert.deepEqual(sq.agents, []);
    assert.equal(sq.metrics.tokensUsed, 0);
    assert.equal(sq.attention.count, 0);
  }
  const sq = normalize("plugin", { agents: { x: { state: "weird" } } });
  assert.equal(sq.agents[0].state, "idle");
});

test("attention: approvals, blocked tasks, errors", () => {
  const sq = normalize("app", {
    attention: { pending_approvals: 2 },
    agents: { dev: { state: "error" } }, roster: { dev: { name: "Dev", team: "engineering" } },
    tasks: [{ id: "T1", state: "NEEDS_APPROVAL" }],
  });
  assert.equal(sq.attention.count, 3);
});

test("live events fold into per-task output", () => {
  let live = {};
  live = foldActivity(live, { type: "task_start", task: "t1", role: "researcher" });
  live = foldActivity(live, { type: "text", task: "t1", role: "researcher", text: "Hello " });
  live = foldActivity(live, { type: "text", task: "t1", role: "researcher", text: "world" });
  assert.equal(live.t1.text, "Hello world");
  live = foldActivity(live, { type: "task_end", task: "t1", status: "done" });
  assert.equal(live.t1.status, "done");
  live = foldActivity(live, { type: "task_start", task: "synthesis", role: "captain" });
  assert.equal(live.synthesis.role, "manager");
});

test("token formatting", () => {
  assert.equal(fmtTokens(0), "0");
  assert.equal(fmtTokens(1200), "1.2k");
  assert.equal(fmtTokens(400000), "400k");
  assert.equal(fmtTokens(2500000), "2.5M");
});
