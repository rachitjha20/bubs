// The technology question (app 2.0.0b33): what the card draws and what each answer sends.
import { test } from "node:test";
import assert from "node:assert/strict";
import { techCard, answerFor, firstPick, learnOffered } from "../src/techask.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const Q = {
  kind: "tech", question: "Which technology should the team build this with?", can_learn: true,
  learn_note: "Bubs has no skill for this yet.", remember: "Use this for every build in this project",
  options: [
    { id: "node-sqlite", label: "Node.js + Express + SQLite", why: "Runs anywhere.", runs: true, recommended: true, learn: false },
    { id: "nextjs-postgres", label: "Next.js + PostgreSQL + Prisma", why: "Hosted.", runs: true, recommended: false, learn: true },
    { id: "django", label: "Python + Django + SQLite", why: "Admin.", runs: true, recommended: false, learn: false },
  ],
  more: [{ id: "laravel", label: "Laravel <b>(PHP)</b>", why: "PHP.", runs: false }],
};

test("the recommended choice is picked first and marked", () => {
  assert.equal(firstPick(Q), "node-sqlite");
  const html = techCard(Q, { pick: "node-sqlite", project: true }, esc);
  assert.match(html, /Recommended/);
  assert.match(html, /You choose/);
  assert.match(html, /Something else/);
  assert.match(html, /Use this for every build in this project/);
  assert.match(html, /More choices/);
  assert.doesNotMatch(html, /Laravel/);                     // only after "More choices"
  assert.match(techCard(Q, { pick: "node-sqlite", more: true }, esc), /Laravel &lt;b&gt;\(PHP\)&lt;\/b&gt;/);
});

test("reading the docs is offered only where Bubs has no skill, and on by default", () => {
  assert.equal(learnOffered(Q, "node-sqlite"), false);
  assert.equal(learnOffered(Q, "nextjs-postgres"), true);
  assert.equal(learnOffered(Q, "other"), true);
  assert.equal(learnOffered({ ...Q, can_learn: false }, "nextjs-postgres"), false);
  assert.deepEqual(answerFor(Q, "nextjs-postgres", { project: true }), { choice: "nextjs-postgres", learn: true, remember: true });
  assert.deepEqual(answerFor(Q, "nextjs-postgres", { learn: false }), { choice: "nextjs-postgres", learn: false });
  assert.deepEqual(answerFor(Q, "node-sqlite", {}), { choice: "node-sqlite", learn: false });
  assert.deepEqual(answerFor(Q, "auto", { project: true, remember: false }), { choice: "auto", learn: false, remember: false });
  assert.deepEqual(answerFor(Q, "other", { text: "  SvelteKit + SQLite " }), { choice: "other", text: "SvelteKit + SQLite", learn: true });
});

test("Start waits for a typed technology", () => {
  assert.match(techCard(Q, { pick: "other", text: "" }, esc), /data-tech="go" disabled/);
  assert.doesNotMatch(techCard(Q, { pick: "other", text: "Hono" }, esc), /data-tech="go" disabled/);
});

test("a technology the request named asks only about reading the docs", () => {
  const L = { kind: "learn", question: "Bubs has no skill for SvelteKit yet. Read its official docs on the web first?",
    learn_note: "A researcher reads the docs.", answer: { choice: "other", text: "SvelteKit" } };
  assert.match(techCard(L, {}, esc), /Read the docs first/);
  assert.deepEqual(answerFor(L, "learn"), { choice: "other", text: "SvelteKit", learn: true });
  assert.deepEqual(answerFor(L, "skip"), { choice: "other", text: "SvelteKit", learn: false });
});
