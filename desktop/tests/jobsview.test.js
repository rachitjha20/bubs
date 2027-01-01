// The Jobs page: what the cards and the form draw. Text from the engine is always escaped, a missed time says
// so, a job's limit is always shown, and the form refuses a job without a cost limit.
import { test } from "node:test";
import assert from "node:assert/strict";
import { whenText, outcomeText, nextLine, limitLine, jobCard, formHtml, pageHtml, BLANK } from "../src/jobsview.js";

const NOW = new Date(2027, 0, 4, 7, 0);          // Monday 4 Jan 2027, 07:00 local
const local = (d, h, m = 0) => new Date(2027, 0, d, h, m).toISOString();
const JOB = { id: "0123456789ab", name: "Morning <b>report</b>", goal: "Sum up <script>x</script> orders", when: "Every day at 08:00",
  schedule: { kind: "daily", at: "08:00" }, cost_limit: 0.25, month_limit: 5, month_spent: 0.5, if_missed: "skip", enabled: true,
  next_at: local(4, 8), history: [{ outcome: "missed", due_at: local(3, 8), detail: "Bubs wasn't open at that time" },
    { outcome: "started", due_at: local(2, 8), run_id: "abc123abc123", run_status: "ok" }] };

test("times read in the person's own clock", () => {
  assert.equal(whenText(local(4, 8), NOW), "today 08:00");
  assert.equal(whenText(local(5, 8), NOW), "tomorrow 08:00");
  assert.equal(whenText(local(3, 8), NOW), "yesterday 08:00");
  assert.equal(whenText("", NOW), "");
});

test("history says what happened, and why a time was missed", () => {
  assert.match(outcomeText(JOB.history[0], NOW).text, /yesterday 08:00: missed \(Bubs wasn't open/);
  const ran = outcomeText(JOB.history[1], NOW);
  assert.match(ran.text, /ran, finished/);
  assert.equal(ran.run, "abc123abc123");
  assert.match(outcomeText({ outcome: "started", run_status: "interrupted", at: local(4, 6) }, NOW).text, /cut off/);
  assert.match(outcomeText({ outcome: "failed", detail: "no price", at: local(4, 6) }, NOW).text, /didn't start \(no price\)/);
});

test("the next line covers paused, done and missed-then-once", () => {
  assert.equal(nextLine(JOB, {}, NOW), "Next: today 08:00");
  assert.equal(nextLine({ ...JOB, enabled: false, paused_reason: "3 failures" }, {}, NOW), "Paused: 3 failures");
  assert.equal(nextLine(JOB, { paused: true }, NOW), "All jobs are paused");
  assert.equal(nextLine({ ...JOB, next_at: null }, {}, NOW), "Done: it won't run again");
  assert.match(nextLine(JOB, { upcoming: [{ id: JOB.id, at: local(4, 7, 2) }] }, NOW), /runs once at today 07:02/);
});

test("the limit is always shown", () => {
  assert.equal(limitLine(JOB, false), "Up to $0.25 a run, $5.00 a month ($0.50 spent this month)");
  assert.match(limitLine(JOB, true), /nothing is billed/);
});

test("engine text is escaped", () => {
  const h = jobCard(JOB, {}, NOW);
  assert.doesNotMatch(h, /<script>|<b>report/);
  assert.match(h, /&lt;script&gt;/);
  assert.match(h, /data-job-run="0123456789ab"/);
  assert.match(h, /data-job-open="abc123abc123"/);
});

test("the form shows the right fields and an empty page explains jobs", () => {
  const f = formHtml(BLANK, [{ id: "p1", name: "Shop <x>" }], "");
  assert.match(f, /Most one run may spend/);
  assert.match(f, /Shop &lt;x&gt;/);
  assert.match(f, /data-jb="days" hidden/);
  assert.match(formHtml({ ...BLANK, schedule: { kind: "weekly", days: [2], at: "09:00" } }, [], "Pick a day"), /role="alert">Pick a day/);
  assert.match(pageHtml({ jobs: [] }, NOW), /No jobs yet/);
  assert.match(pageHtml({ jobs: [JOB], paused: true }, NOW), /data-jobs-pause checked/);
});
