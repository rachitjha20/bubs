// Two AIs race, under racer A's answer (app 2.0.0b59).
import { test } from "node:test";
import assert from "node:assert/strict";
import { raceCard, raceHeadline, canUse, pickNote } from "../src/racecard.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const side = (o) => ({ run: "aaaaaaaaaaaa", provider: "anthropic", model: "claude-haiku-5-5", status: "ok", cost_usd: 0.12, files: 3,
  browser_test: { ok: true, problems: 0 }, security_fixes_open: 0, checker_score: 8, missing: [], copy_kept: true, ...o });
const R = { id: "0123456789ab", status: "picked", done: true, has_folder: true, winner: "b", applied: null, applied_set: null,
  by: "checker", why: "B handles the empty cart.", cost_usd: 0.25, checker_cost_usd: 0.01,
  a: side({}), b: side({ provider: "groq", model: "<b>gpt</b>", missing: ["no <i>checkout</i>"] }) };

test("the card shows both racers, the pick and why, escaped", () => {
  const html = raceCard(R, {}, esc);
  assert.match(html, /Pick made/);
  assert.match(html, /B handles the empty cart/);
  assert.match(html, /without knowing which AI made which/);
  assert.match(html, /checker&#39;s pick/);
  assert.match(html, /&lt;b&gt;gpt&lt;\/b&gt;/);
  assert.doesNotMatch(html, /<i>checkout/);
  assert.match(html, /data-racepick="a"/);
  assert.match(html, /data-racepick="b"/);
  assert.match(html, /Nothing is in your folder yet/);
  assert.match(html, /\$0\.250/);
});

test("only a finished racer whose copy is kept, and isn't in the folder, can be used", () => {
  assert.equal(canUse(R, "a"), true);
  assert.equal(canUse({ ...R, applied: "a" }, "a"), false);
  assert.equal(canUse({ ...R, a: side({ status: "failed" }) }, "a"), false);
  assert.equal(canUse({ ...R, a: side({ copy_kept: false }) }, "a"), false);
  assert.equal(canUse({ ...R, done: false }, "a"), false);
  assert.equal(canUse({ ...R, has_folder: false }, "a"), false);
});

test("while it races: a stop button and no pick buttons", () => {
  const html = raceCard({ ...R, status: "racing", done: false, winner: null, why: "" }, {}, esc);
  assert.match(html, /The two AIs are racing/);
  assert.match(html, /data-racestop/);
  assert.doesNotMatch(html, /data-racepick/);
  assert.equal(raceHeadline({ status: "zap" }), "Two AIs race");
  assert.equal(raceCard(null, {}, esc), "");
});

test("a pick says what it copied and what it left alone", () => {
  assert.equal(pickNote({ copied: 1, skipped: [] }), "Copied 1 file into your folder.");
  assert.match(pickNote({ copied: 2, skipped: [{ path: "notes.txt" }] }), /Left 1 alone, because you changed it during the race: notes.txt/);
});
