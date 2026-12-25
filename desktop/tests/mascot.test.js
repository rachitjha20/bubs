import { test } from "node:test";
import assert from "node:assert/strict";
import { moodFor, mascotSVG } from "../src/mascot.js";

test("the mascot's mood follows the team: away, needs you, working, cheer, asleep, idle", () => {
  const base = { online: true, working: false, needs: false, justDone: false, quietFor: 0 };
  assert.equal(moodFor({ ...base, online: false, needs: true }), "away");
  assert.equal(moodFor({ ...base, needs: true, working: true }), "alert");
  assert.equal(moodFor({ ...base, working: true }), "work");
  assert.equal(moodFor({ ...base, justDone: true }), "cheer");
  assert.equal(moodFor({ ...base, quietFor: 21 * 60 * 1000 }), "sleep");
  assert.equal(moodFor(base), "idle");
});

test("one drawing holds every face, so a mood change never redraws it", () => {
  const svg = mascotSVG();
  for (const part of ["m-eye", "m-happy", "m-sleepy", "m-smile", "m-o", "m-z", "m-tip-glow", "m-wingL", "m-wingR"]) assert.ok(svg.includes(part), part);
});
