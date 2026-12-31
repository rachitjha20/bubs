// Find more skills: what the cards and the review draw. The free search says it is free, the AI search shows
// its cost and is off by default, a risky skill has no install button, and found text is always escaped.
import { test } from "node:test";
import assert from "node:assert/strict";
import { costLine, resultCard, reviewHtml, checkHtml, installedHtml, suggestHtml, fenceFront } from "../src/skillfind.js";

const R = { repo: "example-org/payments-skills", path: "skills/stripe", name: "stripe-payments", about: "Stripe <b>checkout</b>",
  score: 92, installable: true, safety: null, signals: [{ kind: "plain", text: "2.4k stars" }, { kind: "bad", text: "No licence" }] };

test("the plain search says it is free; AI search shows its cost and starts off", () => {
  const h = costLine(false, { usd: 0.041, at_most: 0.093, provider: "anthropic" });
  assert.match(h, /Free/);
  assert.match(h, /about \$0\.04, at most \$0\.09/);
  assert.doesNotMatch(h, /checked/);
  assert.match(costLine(false, { usd: null, why: "no web search" }), /isn't available/);
});

test("a result shows only reported signals, escapes found text, and a risky one can't be installed", () => {
  const h = resultCard(R, false);
  assert.match(h, /Fits 92 of 100/);
  assert.match(h, /2\.4k stars/);
  assert.doesNotMatch(h, /<b>checkout/);
  assert.match(h, /&lt;b&gt;checkout/);
  const bad = resultCard({ ...R, installable: false, safety: "fail" }, false);
  assert.match(bad, /disabled/);
  assert.doesNotMatch(bad, /data-sf-open/);
});

test("the review shows source, pinned version, licence, check and files, with install choices", () => {
  const rev = { ...R, sha: "a41c9e2" + "0".repeat(33), licence: "MIT", files: { "SKILL.md": "---\nname: x\ndescription: y\n---\n# Hi" },
    left_out: ["skills/stripe/run.sh"], check: { verdict: "pass", items: [] }, words: 900 };
  const h = reviewHtml(rev, { id: "p1", name: "Booking site" });
  assert.match(h, /github\.com\/example-org\/payments-skills/);
  assert.match(h, /a41c9e2/);
  assert.match(h, /data-sf-install="project"/);
  assert.match(h, /Booking site/);
  assert.match(h, /data-sf-install="all"/);
  assert.match(h, /1 other file/);
  assert.doesNotMatch(reviewHtml({ ...rev, licence: null }, null), /data-sf-install="project"/);
  assert.match(reviewHtml({ ...rev, licence: null }, null), /No licence named/);
  assert.match(reviewHtml({ ...rev, installable: false }, null), /can't be installed/);
});

test("check lines put failures first", () => {
  const h = checkHtml({ verdict: "fail", items: [{ level: "info", says: "Mentions web addresses: a.com" }, { level: "fail", says: "Asks to download and run a program", where: "SKILL.md, line 3" }] });
  assert.ok(h.indexOf("download") < h.indexOf("web addresses"));
});

test("installed list and suggestions", () => {
  assert.match(installedHtml([]), /Nothing installed yet/);
  const h = installedHtml([{ id: "inst:pdf", slug: "pdf", title: "pdf", repo: "anthropics/skills", sha: "8c1f2e9aa", scope: ["p1"], off: true, words: ["pdf"] }], [{ id: "p1", name: "Cafe" }]);
  assert.match(h, /For Cafe/);
  assert.match(h, /Turn on/);
  assert.equal(suggestHtml("x", []), "");
  assert.match(suggestHtml("Invoices as PDF", [{ repo: "anthropics/skills", path: "skills/pdf", name: "pdf", why: ["pdf"] }]), /1 skill might help/);
});

test("the YAML block is shown as code", () => {
  assert.match(fenceFront("---\nname: a\n---\nbody"), /^```yaml\nname: a\n```\nbody/);
  assert.equal(fenceFront("no front"), "no front");
});
