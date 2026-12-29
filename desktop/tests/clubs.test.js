import { test } from "node:test";
import assert from "node:assert/strict";
import { permsSummary, splitChats, repliesIn, replyCounts, canReply, keepTitle, defaultPermissions } from "../src/clubs.js";

test("permissions read as words", () => {
  assert.equal(permsSummary({ permissions: defaultPermissions() }), "saves new files without asking");
  assert.equal(permsSummary({ permissions: { save_files: false, run_check: true, run_check_ask: "never" } }), "asks before saving, runs code without asking");
  assert.equal(permsSummary({}), "asks before saving");
});

test("chats split by project; unknown projects fall back to loose", () => {
  const chats = [{ id: "a", project: "p1" }, { id: "b", project: null }, { id: "c", project: "gone" }];
  const { by, loose } = splitChats(chats, [{ id: "p1" }]);
  assert.deepEqual(by.get("p1").map((c) => c.id), ["a"]);
  assert.deepEqual(loose.map((c) => c.id), ["b", "c"]);
});

test("replies are found and counted", () => {
  const runs = [{ id: "r1" }, { id: "r2", reply_run: "r1", reply_task: "t1" }, { id: "r3", reply_run: "r1", reply_task: "t1" }, { id: "x", reply_run: "r1", reply_task: "t1" }];
  const rep = repliesIn({ runs: ["r1", "r2", "r3"] }, runs);
  assert.equal(rep.size, 2);
  assert.equal(replyCounts(rep).get("r1/t1"), 2);
});

test("only an ended teammate's part takes a reply", () => {
  assert.ok(canReply({ task: "t1", kind: "done", from: "dev" }, "r1", false));
  assert.ok(!canReply({ task: "t1", kind: "done", from: "dev" }, "r1", true));
  assert.ok(!canReply({ kind: "final", from: "manager" }, "r1", false));
  assert.ok(!canReply({ task: "t1", kind: "progress", from: "dev" }, "r1", false));
});

test("kept messages get a short title", () => {
  assert.equal(keepTitle("## **Menu prices**\nCoffee 3", "Dev"), "Menu prices");
  assert.equal(keepTitle("", "Dev"), "Dev's message");
  assert.ok(keepTitle("x".repeat(200)).length <= 80);
});

test("a reply names whose part it is about", async () => {
  const { roleWords } = await import("../src/clubs.js");
  assert.equal(roleWords("frontend-developer"), "the frontend developer's part");
  assert.equal(roleWords(""), "one part");
});
