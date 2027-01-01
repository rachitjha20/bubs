// The browser test and Finish this under a build's answer (app 2.0.0b36).
import { test } from "node:test";
import assert from "node:assert/strict";
import { browserCard, runOfFinal, shotsOf, headline, resultOf, securityCounts, securityPart } from "../src/browsercard.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const REP = {
  ran: true, browser: "Google Chrome", passed: 1, journeys_note: "",
  journeys: [{ name: "Customer orders chai", ok: true, shot: "09-customer-orders-chai.png" },
    { name: "Owner <b>signs in</b>", ok: false, shot: "10-owner.png", failed_at: "Tap “Sign in”", why: "nothing to click" }],
  pages: [{ path: "/", title: "Chai Cafe", phone_shot: "01-home-phone.png", problems: [] },
    { path: "/about", title: "About", phone_shot: "03-about-phone.png", problems: ["error in the page: x"] }],
  problems: ["/about: error in the page: x", "journey “Owner” failed at …"], notes: ["/: hard to read"],
};

test("journeys come first, then pages, each with a tick or a cross from the report", () => {
  const s = shotsOf(REP);
  assert.deepEqual(s.map((x) => [x.name, x.ok]), [["09-customer-orders-chai.png", true], ["10-owner.png", false],
    ["01-home-phone.png", true], ["03-about-phone.png", false]]);
  assert.deepEqual(shotsOf({ ran: false }), []);
});

test("the card says what worked and where it stopped, escaped", () => {
  const html = browserCard("0123456789ab", { browser: REP, finish: null }, { "01-home-phone.png": "data:image/png;base64,AA==" }, {}, esc);
  assert.match(html, /1 of 2 things a customer would do worked, on 2 pages/);
  assert.match(html, /stopped at “Tap “Sign in””: nothing to click/);
  assert.match(html, /Owner &lt;b&gt;signs in&lt;\/b&gt;/);
  assert.match(html, /1 problem on the pages/);                       // journey lines aren't counted twice
  assert.match(html, /src="data:image\/png;base64,AA=="/);
  assert.match(html, /bt-wait/);                                     // the others are still loading
  assert.doesNotMatch(html, /Finish this/);
});

test("Finish this shows with the gaps, and not once the chat has moved on", () => {
  const data = { browser: null, finish: { gaps: [{ kind: "task", what: "developer: admin", detail: "ended unfinished" }] } };
  const html = browserCard("0123456789ab", data, {}, {}, esc);
  assert.match(html, /1 gap left/);
  assert.match(html, /data-finish="0123456789ab"/);
  assert.match(browserCard("0123456789ab", data, {}, { finishing: true }, esc), /Sending the team back…/);
  assert.equal(browserCard("0123456789ab", data, {}, { canFinish: false }, esc).includes("data-finish"), false);
  assert.equal(browserCard("0123456789ab", { browser: null, finish: { gaps: [] } }, {}, {}, esc), "");
});

test("a run nobody could test says why, and the run of a final message is found", () => {
  assert.match(headline({ ran: false, detail: "no Chrome, Chromium, Edge, Brave or Firefox was found" }), /didn't test it in a browser: no Chrome/);
  assert.equal(runOfFinal({ kind: "final", id: "h-0123456789ab-final" }, null), "0123456789ab");
  assert.equal(runOfFinal({ kind: "final", id: "final" }, "abcdefabcdef"), "abcdefabcdef");
  assert.equal(runOfFinal({ kind: "done", id: "h-0123456789ab-final" }, null), null);
});

// The security check (app 2.0.0b44): under the same card, never calling the build secure.
const SEC = {
  files: 9, probes: 2, caveat: "This is a check for common mistakes, not a guarantee.",
  findings: [
    { level: "fix", kind: "secret-in-page", title: "An OpenAI key is in a file the browser loads <script>", file: "public/app.js", line: 2, evidence: "sk-p… (46 characters)", ours: true },
    { level: "fix", kind: "secret-in-code", title: "Old key", file: "old/legacy.js", line: 1, evidence: "sk-p…", ours: false },
    { level: "note", kind: "debug-on", title: "debug=True", file: "app.py", line: 14, evidence: ".run(debug=True", ours: true }],
  fixed: [{ level: "fix", title: "GET /admin is an admin route with no sign-in check", file: "server.js", line: 4 }],
  open: [{ level: "fix", kind: "open-data", path: "/api/orders", title: "GET /api/orders gave 2 people's contact details", evidence: "HTTP 200" }],
  fix_round: { ran: true, found: 2, skipped: "" },
};

test("the security check counts what is left, what the fix round fixed, and what is only worth a look", () => {
  assert.deepEqual(securityCounts(SEC), { left: 2, fixed: 1, notes: 2 });
  assert.equal(securityCounts(null), null);
});

test("the security part shows evidence, escapes it, and always says it is not a guarantee", () => {
  const html = browserCard("0123456789ab", { browser: null, finish: null, security: SEC }, {}, {}, esc);
  assert.match(html, /Security check: 2 problems left/);
  assert.match(html, /public\/app\.js:2/);
  assert.match(html, /\/api\/orders/);
  assert.match(html, /the team fixed 1 when Bubs sent them back/);
  assert.match(html, /Worth a look \(2\)/);
  assert.match(html, /not a guarantee/);
  assert.doesNotMatch(html, /<script>/);
  assert.doesNotMatch(html, /\bis secure\b/i);
  const clean = securityPart({ files: 4, findings: [], fixed: [], open: [] }, esc);
  assert.match(clean, /none of the common mistakes found/);
  assert.match(clean, /not a guarantee/);
});

test("a journey Bubs couldn't follow shows as couldn't test, not as a failure", () => {
  const rep = { ...REP, passed: 1, journeys: [REP.journeys[0],
    { name: "Customer books a class", ok: false, result: "unsure", shot: "11-book.png", failed_at: "See “You're booked”", why: "the page does not show it" }],
    problems: ["/about: error in the page: x"] };
  const html = browserCard("0123456789ab", { browser: rep, finish: null }, {}, {}, esc);
  assert.match(html, /1 of 2 things a customer would do worked \(1 Bubs couldn&#39;t test, which isn&#39;t a fault in the app\)/);
  assert.match(html, /<li class="bt-u"><span class="bt-m" aria-label="couldn't test">\?<\/span> Customer books a class/);
  assert.match(html, /couldn't test past “See “You&#39;re booked””/);
  assert.doesNotMatch(html, /stopped at “See/);
  assert.equal(shotsOf(rep)[1].unsure, true);
});

test("reports from before keep ok as the only result", () => {
  assert.equal(resultOf({ ok: true }), "passed");
  assert.equal(resultOf({ ok: false }), "failed");
  assert.equal(resultOf({ ok: false, result: "<b>" }), "failed");
});

test("Finish this asks once before it starts a paid run (1 Jan 2027: it had no confirm step)", () => {
  const data = { browser: null, finish: { gaps: [{ kind: "task", what: "developer: admin", detail: "ended unfinished" }] } };
  const first = browserCard("0123456789ab", data, {}, {}, esc);
  assert.match(first, /data-finish="0123456789ab"/);
  assert.doesNotMatch(first, /data-finishgo/);
  const asked = browserCard("0123456789ab", data, {}, { confirm: true, limit: 0.25 }, esc);
  assert.match(asked, /This starts a new paid run/);
  assert.match(asked, /up to about \$0\.25/);
  assert.match(asked, /data-finishgo="0123456789ab"/);
  assert.match(asked, /data-finishno="0123456789ab"/);
  assert.doesNotMatch(asked, /data-finish="/);
});
