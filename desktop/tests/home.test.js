import { test } from "node:test";
import assert from "node:assert/strict";
import { readApproval, homeRows, progressText, nextNote, whoDidWhat } from "../src/home.js";

const agents = [{ id: "marketer", name: "Buzz" }];

test("a task approval names who asks and for what; a tool approval names the tool", () => {
  const t = readApproval({ id: "a1", kind: "task", summary: "t5 [marketer] Schedule the posts" }, agents);
  assert.equal(t.task, "t5");
  assert.equal(t.who, "Buzz");
  assert.match(t.text, /Schedule the posts/);
  const u = readApproval({ id: "a2", kind: "tool", summary: "web_fetch (network)" });
  assert.equal(u.task, null);
  assert.match(u.text, /web_fetch/);
  const long = readApproval({ id: "a4", kind: "task", summary: "t1 [x] Your part of: Plan a week (your focus: landing page and posts)" });
  assert.equal(long.what, "Landing page and posts");
  const odd = readApproval({ id: "a3", kind: "task", summary: "something else" });
  assert.match(odd.text, /something else/);
});

test("home lists what needs you first, puts app approvals on the app's row, and says where plugin jobs ask", () => {
  const projects = [
    { id: "p1", kind: "plugin", name: "done-job", state: "finished", updated_at: 5 },
    { id: "app", kind: "app", name: "Bubs app", state: "running", updated_at: 4 },
    { id: "p2", kind: "plugin", name: "wa", state: "needs_you", updated_at: 1 },
  ];
  const rows = homeRows(projects, [{ id: "a1", kind: "task", summary: "t1 [x] y" }]);

  assert.equal(rows.find((r) => r.id === "app").state, "needs_you");
  assert.equal(rows.find((r) => r.id === "app").asks.length, 1);
  assert.match(rows.find((r) => r.id === "p2").note, /Claude/);
  assert.equal(rows[rows.length - 1].id, "p1");
  assert.ok(rows.slice(0, 2).every((r) => r.state === "needs_you"));
});

test("progress text in words", () => {
  assert.equal(progressText({ state: "running", tasks_done: 2, tasks_total: 6, working: 1 }), "2 of 6 done, 1 working");
  assert.equal(progressText({ state: "finished", ended_at: 1000 }, 1000 + 40 * 60 * 1000), "Finished 40 min ago");
  assert.equal(progressText({ state: "needs_you" }), "Waiting for you");
});

test("the mascot says each new thing once: approvals first, then a plugin job that waits", () => {
  const shown = new Set();
  const projects = [{ id: "p2", kind: "plugin", name: "wa", state: "needs_you", updated_at: 7 }];
  const a = nextNote([{ id: "a1", kind: "task", summary: "t5 [marketer] Post" }], projects, shown, agents);
  assert.equal(a.approval.id, "a1");
  assert.equal(a.who, "Buzz");
  shown.add(a.key);
  const b = nextNote([{ id: "a1", kind: "task", summary: "t5 [marketer] Post" }], projects, shown, agents);
  assert.equal(b.project, "p2");
  assert.equal(b.approval, null);
  shown.add(b.key);
  assert.equal(nextNote([{ id: "a1", kind: "task", summary: "x" }], projects, shown), null);
  // The same job asking again later is new.
  assert.ok(nextNote([], [{ ...projects[0], updated_at: 9 }], shown));
});

test("who did what lists finished tasks with their owner's name", () => {
  const sq = { agents: [{ id: "r", name: "Scout-R" }], tasks: [
    { id: "t1", agent: "r", title: "Find prices", status: "done" },
    { id: "t2", agent: "r", title: "Not yet", status: "running" },
  ] };
  assert.deepEqual(whoDidWhat(sq), [{ agent: "r", name: "Scout-R", title: "Find prices" }]);
});
