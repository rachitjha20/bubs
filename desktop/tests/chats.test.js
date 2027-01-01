import { test } from "node:test";
import assert from "node:assert/strict";
import { groupChats, chatOf, followUpOf, historyMessages, when } from "../src/chats.js";

const runs = [
  { id: "c3", goal: "Shorter please", status: "running", started_at: 5000, after: "c2" },
  { id: "x1", goal: "Unrelated", status: "done", started_at: 4000, ended_at: 4500, after: null },
  { id: "c2", goal: "Now for Instagram", status: "done", started_at: 3000, ended_at: 3500, after: "c1" },
  { id: "c1", goal: "Plan a bakery launch", status: "done", started_at: 1000, ended_at: 2000, after: null },
  { id: "o1", goal: "Follows a run that's gone", status: "done", started_at: 500, ended_at: 600, after: "deleted" },
];

test("a run and its follow-ups make one chat, titled by the first request", () => {
  const chats = groupChats(runs);
  assert.deepEqual(chats.map((c) => c.id), ["c1", "x1", "o1"]);
  assert.deepEqual(chats[0].runs, ["c1", "c2", "c3"]);
  assert.equal(chats[0].title, "Plan a bakery launch");
  assert.equal(chats[0].last, "c3");
  assert.equal(chats[0].status, "running");
  assert.deepEqual(chats[2].runs, ["o1"]);           // its earlier run is gone: a chat of its own
  assert.equal(chatOf(chats, "c2").id, "c1");
  assert.equal(chatOf(chats, "nope"), null);
  assert.deepEqual(groupChats(null), []);
});

test("an older app without `after`: every run is its own chat", () => {
  const chats = groupChats(runs.map(({ after, ...r }) => r));
  assert.equal(chats.length, 5);
});

test("a follow-up continues the chat's last run, once it has ended", () => {
  const chats = groupChats(runs);
  assert.equal(followUpOf(chats[0], runs), null);     // c3 still running
  assert.equal(followUpOf(chats[1], runs), "x1");
  assert.equal(followUpOf(null, runs), null);
});

test("earlier turns read as your request and the Captain's answer", () => {
  const m = historyMessages([
    { id: "c1", goal: "Plan a bakery launch", status: "done", final_output: "Launch on Saturday.", tasks_done: 3, tasks_total: 3, started_at: 1000, ended_at: 2000 },
    { id: "c2", missing: true },
    { id: "c3", goal: "live one" },
  ], "c3");
  assert.deepEqual(m.map((x) => [x.from, x.kind]), [["you", "request"], ["manager", "final"], ["manager", "note"]]);
  assert.equal(m[1].text, "Launch on Saturday.");
  assert.match(m[1].summary, /3 of 3/);
  assert.equal(m[1].history, true);
});

test("chat list times", () => {
  const now = Date.parse("2026-12-27T15:00:00");
  assert.match(when(Date.parse("2026-12-27T09:05:00"), now), /09:05/);
  assert.equal(when(Date.parse("2026-12-26T09:05:00"), now), "Yesterday");
  assert.equal(when(0, now), "");
});

test("a race is one place in the chat: racer B's run joins racer A's, and a follow-up of B stays in the chat", () => {
  const list = [
    { id: "ra", goal: "Build a shop", status: "ok", started_at: 1000, after: null, race: "0123456789ab", race_side: "a" },
    { id: "rb", goal: "Build a shop", status: "ok", started_at: 2000, after: null, race: "0123456789ab", race_side: "b" },
    { id: "f1", goal: "Now add a cart", status: "ok", started_at: 3000, after: "rb" },
  ];
  const chats = groupChats(list);
  assert.equal(chats.length, 1);
  assert.deepEqual(chats[0].runs, ["ra", "f1"]);
});
