// The technology question (app 2.0.0b33): what the card draws and what each answer sends.
import { test } from "node:test";
import assert from "node:assert/strict";
import { techCard, answerFor, firstPick, learnOffered, firstStyle, STYLES, firstData, dataOffered } from "../src/techask.js";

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

// The look (app 2.0.0b35): on the same card, its own look recommended unless the request named one.
const QS = { ...Q, style_question: "And which look?", styles: [
  { id: "custom", label: "Its own look", why: "For this subject.", recommended: true },
  { id: "material", label: "Material (Google)", why: "Google's system.", recommended: false },
  { id: "apple", label: "Apple style", why: "HIG.", recommended: false },
  { id: "astryx", label: "Astryx (Meta)", why: "Meta's system.", recommended: false },
] };

test("the card asks the look too, with the recommended one picked", () => {
  assert.equal(firstStyle(QS), "custom");
  const html = techCard(QS, { pick: "node-sqlite" }, esc);
  assert.match(html, /And which look\?/);
  assert.match(html, /data-tech-style="material"/);
  assert.match(html, /data-tech-style="custom" aria-pressed="true"/);
  assert.doesNotMatch(techCard(Q, { pick: "node-sqlite" }, esc), /data-tech-style/);   // an older app: no looks
});

test("the answer carries the look picked, or the recommended one", () => {
  assert.equal(answerFor(QS, "django", {}).style, "custom");
  assert.equal(answerFor(QS, "django", { style: "apple" }).style, "apple");
  assert.equal(answerFor(Q, "django", {}).style, undefined);
  assert.deepEqual(STYLES.map((s) => s.id), ["custom", "material", "apple", "astryx"]);
});

// Where the app keeps its data (app 2.0.0b46): SQLite recommended, PostgreSQL, and Redis as an optional cache.
const QD = { ...Q, data: { question: "Where does it keep its data?", no_data_for: ["static", "react-vite"],
  databases: [{ id: "sqlite", label: "SQLite", why: "Built in.", recommended: true },
    { id: "postgres", label: "PostgreSQL", why: "Busy apps.", recommended: false, test_note: "No PostgreSQL on this computer." }],
  caches: [{ id: "none", label: "No cache", why: "Simplest.", recommended: true },
    { id: "redis", label: "Redis cache", why: "Optional.", recommended: false, test_note: "Bubs tests without it." }] } };

test("the card asks where the data goes, and says whether Bubs can test it", () => {
  assert.deepEqual(firstData(QD), { db: "sqlite", cache: "none" });
  const html = techCard(QD, { pick: "node-sqlite" }, esc);
  assert.match(html, /Where does it keep its data\?/);
  assert.match(html, /data-tech-db="sqlite" aria-pressed="true"/);
  assert.doesNotMatch(html, /No PostgreSQL on this computer/);           // shown once PostgreSQL is picked
  assert.match(techCard(QD, { pick: "node-sqlite", db: "postgres" }, esc), /No PostgreSQL on this computer/);
  assert.doesNotMatch(techCard(QD, { pick: "static" }, esc), /data-tech-db/);   // no server, no data question
  assert.doesNotMatch(techCard(Q, { pick: "node-sqlite" }, esc), /data-tech-db/);   // an older app
});

test("the answer carries the database and cache picked", () => {
  assert.deepEqual([answerFor(QD, "django", {}).db, answerFor(QD, "django", {}).cache], ["sqlite", "none"]);
  const a = answerFor(QD, "django", { db: "postgres", cache: "redis" });
  assert.deepEqual([a.db, a.cache], ["postgres", "redis"]);
  assert.equal(answerFor(QD, "static", { db: "postgres" }).db, undefined);
  assert.equal(dataOffered(Q, "django"), false);
});
