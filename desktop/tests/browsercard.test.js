// The browser test and Finish this under a build's answer (app 2.0.0b36).
import { test } from "node:test";
import assert from "node:assert/strict";
import { browserCard, runOfFinal, shotsOf, headline, resultOf } from "../src/browsercard.js";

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
