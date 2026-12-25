// node --test: the team chat is built from what the backend reported, and nothing else.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { normalize, foldActivity } from "../src/squad.js";
import { buildChat, taskPhase, elapsed, composerState, pendingChat } from "../src/chat.js";

const load = (n) => JSON.parse(readFileSync(new URL(`./fixtures/${n}.json`, import.meta.url)));
const kinds = (c) => c.messages.map((m) => `${m.from}:${m.kind}`);

test("no goal, no tasks, nobody busy: no chat at all", () => {
  assert.deepEqual(buildChat(normalize("app", { roster: { manager: {} }, agents: {} })).messages, []);
  assert.deepEqual(buildChat(null).messages, []);
});

test("a finished app run reads as request, plan, hand-offs, work and wrap-up", () => {
  const raw = load("app-squad");
  raw.detail = { outputs: { t1: "Three launch channels." }, final_output: "Launch at the Diwali fair." };
  const c = buildChat(normalize("app", raw));
  const k = kinds(c);
  assert.equal(k[0], "you:request");
  assert.equal(c.messages[0].text, raw.goal);
  assert.ok(k.includes("manager:plan"));
  for (const t of raw.tasks) {
    assert.ok(k.includes(`manager:assign`), "a hand-off per task");
    assert.ok(c.messages.some((m) => m.id === `assign-${t.id}` && m.to.id === t.agent));
  }
  const done = c.messages.find((m) => m.id === "done-t1");
  assert.equal(done.text, "Three launch channels.");
  assert.equal(done.from, raw.tasks[0].agent);
  const fin = c.messages.at(-1);
  assert.equal(fin.kind, "final");
  assert.equal(fin.text, "Launch at the Diwali fair.");
  assert.deepEqual(c.working, []);
  // every task in the plan, with its real agent
  const plan = c.messages.find((m) => m.kind === "plan");
  assert.equal(plan.items.length, raw.tasks.length);
});

test("a running task types, streams its own output, and sits last", () => {
  const now = Date.now();
  const sq = normalize("app", {
    goal: "Plan a launch", run: { id: "r", status: "running", started_at: new Date(now - 60000).toISOString() },
    roster: { manager: { name: "Captain" }, marketer: { name: "Buzz", team: "growth" }, critic: { name: "Judge", team: "core" } },
    agents: { manager: { state: "working" }, marketer: { state: "working" }, critic: { state: "thinking" } },
    tasks: [
      { id: "t1", agent: "marketer", title: "Channels", status: "running", started_at: new Date(now - 30000).toISOString() },
      { id: "t2", agent: "critic", title: "Check it", status: "queued" },
    ],
  });
  let live = foldActivity({}, { type: "task_start", task: "t1", role: "marketer" });
  live = foldActivity(live, { type: "text", task: "t1", role: "marketer", text: "Instagram, " });
  live = foldActivity(live, { type: "tool", task: "t1", role: "marketer", tool: "web_search" });
  const c = buildChat(sq, live);
  const last = c.messages.at(-1);
  assert.equal(last.kind, "progress");
  assert.equal(last.text, "Instagram,");
  assert.equal(last.tool, "web_search");
  assert.equal(c.working.length, 1);
  assert.equal(c.working[0].agent.id, "marketer");
  // the queued task is handed off but hasn't started
  assert.ok(c.messages.some((m) => m.id === "assign-t2"));
  assert.ok(!c.messages.some((m) => m.id === "start-t2"));
  assert.ok(!c.messages.some((m) => m.kind === "final"));
});

test("failures, approvals and the plugin's busy agents all show", () => {
  const sq = normalize("plugin", {
    goal: "Ship it",
    roster: { manager: { name: "Captain" }, developer: { name: "Dev" }, researcher: { name: "Scout" } },
    agents: { manager: { state: "thinking" }, developer: { state: "error" }, researcher: { state: "working", task: "Scan pricing" } },
    tasks: [{ id: "T1", agent: "developer", title: "API", state: "FAILED", failure: { reason: "tests fail" }, started_at: 10, completed_at: 20 },
            { id: "T2", agent: "developer", title: "Deploy", state: "NEEDS_APPROVAL", created: 21 }],
  });
  const c = buildChat(sq);
  assert.equal(c.messages.find((m) => m.id === "fail-T1").text, "tests fail");
  assert.ok(c.messages.some((m) => m.id === "wait-T2" && m.kind === "attention"));
  const busy = c.messages.find((m) => m.id === "busy-researcher");
  assert.equal(busy.note, "Scan pricing");
  assert.equal(c.working[0].agent.id, "researcher");
  const app = buildChat(normalize("app", { goal: "x", run: { id: "r", status: "running" }, attention: { pending_approvals: 2 },
    roster: { manager: {} }, agents: { manager: { state: "working" } } }));
  assert.ok(app.messages.some((m) => m.id === "approvals" && /2 steps/.test(m.text)));
});

test("phases and elapsed time", () => {
  assert.equal(taskPhase("SUCCEEDED"), "done");
  assert.equal(taskPhase("verified"), "done");
  assert.equal(taskPhase("RUNNING"), "active");
  assert.equal(taskPhase("NEEDS_APPROVAL"), "waiting");
  assert.equal(taskPhase("queued"), "queued");
  assert.equal(elapsed(1000, 66000), "1m 05s");
  assert.equal(elapsed(null), "");
});

test("the message box takes work only from the Bubs app, one run at a time", () => {
  const on = (kind) => ({ state: "online", kind });
  const idle = { run: { id: "r1", status: "succeeded" } }, busy = { run: { id: "r2", status: "running" } };
  assert.equal(composerState(on("app"), idle).enabled, true);
  assert.equal(composerState(on("app"), null).enabled, true);
  const b = composerState(on("app"), busy);
  assert.equal(b.enabled, false);
  assert.equal(b.canStop, true);
  const p = composerState(on("plugin"), idle);
  assert.equal(p.enabled, false);
  assert.match(p.note, /inside Claude/);
  assert.equal(composerState({ state: "offline", kind: "app" }, idle).enabled, false);
  assert.equal(composerState(on("app"), idle, true).mode, "sending");
});

test("a request just sent shows straight away, with the Captain reading it", () => {
  const m = pendingChat("Plan a launch", 1000);
  assert.deepEqual(m.map((x) => [x.from, x.kind, x.typing]), [["you", "request", false], ["manager", "note", true]]);
  assert.equal(m[0].text, "Plan a launch");
});

test("a task waiting for approval names the task, and the run-wide count doesn't repeat it", () => {
  const sq = normalize("app", { goal: "Launch", run: { id: "r", status: "running" }, attention: { pending_approvals: 1 },
    roster: { manager: { name: "Captain" }, marketer: { name: "Buzz" } }, agents: { manager: { state: "thinking" } },
    tasks: [{ id: "t5", agent: "marketer", title: "Schedule the posts", status: "needs_approval", started_at: "2026-12-25T10:00:00Z" }] });
  const c = buildChat(sq);
  const wait = c.messages.find((m) => m.id === "wait-t5");
  assert.match(wait.text, /Buzz wants to go ahead with “Schedule the posts”/);
  assert.match(wait.text, /Approvals/);
  assert.ok(!c.messages.some((m) => m.id === "approvals"), "one approval, one message");
  sq.attention.approvals = 3;
  assert.ok(buildChat(sq).messages.some((m) => m.id === "approvals"), "approvals beyond the waiting tasks still show");
});
