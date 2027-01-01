// Payments, email and WhatsApp (app 2.0.0b54): the Services part of the technology card, and a project's
// Services panel, where keys are typed, never shown again, and going live takes words and a tick.
import { test } from "node:test";
import assert from "node:assert/strict";
import { techCard, answerFor, firstServices, pickService } from "../src/techask.js";
import { servicesPanel, keysPayload, liveReady, editMode, CONFIRM } from "../src/services.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const Q = {
  kind: "tech", question: "Which technology?", options: [{ id: "node-sqlite", label: "Node", why: "w", recommended: true }], more: [],
  services: {
    question: "Which services should the app use?", note: "Everything starts in test mode.",
    parts: [
      { id: "payments", label: "Payments", options: [{ id: "none", label: "None", why: "" }, { id: "razorpay", label: "Razorpay", why: "UPI", recommended: true }, { id: "stripe", label: "Stripe", why: "Cards" }] },
      { id: "email", label: "Email", options: [{ id: "none", label: "None", why: "" }, { id: "resend", label: "Resend", why: "Free", recommended: true }] },
      { id: "whatsapp", label: "WhatsApp", options: [{ id: "none", label: "None", why: "" }, { id: "link", label: "Chat link", why: "Free", recommended: true }] },
    ],
  },
};

test("the card asks the services with the recommended ones picked, and sends them", () => {
  const html = techCard(Q, { pick: "node-sqlite" }, esc);
  assert.match(html, /Which services should the app use\?/);
  assert.match(html, /data-tech-svc="payments:razorpay"[^>]*aria-pressed="true"/);
  assert.match(html, /Everything starts in test mode/);
  assert.deepEqual(firstServices(Q), { payments: "razorpay", email: "resend", whatsapp: "link" });
  const st = pickService({ pick: "node-sqlite" }, "payments:stripe");
  assert.deepEqual(answerFor(Q, "node-sqlite", st).services, { payments: "stripe", email: "resend", whatsapp: "link" });
  assert.equal(answerFor({ ...Q, services: null }, "node-sqlite", {}).services, undefined);   // an older app
});

const VIEW = {
  where: "a file only you can read in Bubs' own folder", public_url: null,
  providers: [
    { id: "razorpay", part: "payments", mode: "test", keys: {
      test: [{ name: "RAZORPAY_KEY_ID", set: true, shown: "rzp_test_••••ab12" }, { name: "RAZORPAY_KEY_SECRET", set: false, shown: "" }],
      live: [{ name: "RAZORPAY_KEY_ID", set: false, shown: "" }] },
      missing_test: ["RAZORPAY_KEY_SECRET"], live_blockers: ["live keys missing: RAZORPAY_KEY_ID", "the app has no public address yet"], webhook: "/webhooks/razorpay" },
    { id: "link", part: "whatsapp", mode: "on", keys: { test: [{ name: "WHATSAPP_NUMBER", set: true, shown: "+91 98765 43210" }] }, live_blockers: [] },
  ],
};

test("the panel shows test mode, masked keys only, and why it can't go live yet", () => {
  const html = servicesPanel(VIEW, { typed: {}, open: {}, live: {} }, esc);
  assert.match(html, /Payments · Razorpay/);
  assert.match(html, /Test mode/);
  assert.match(html, /rzp_test_••••ab12 \(saved; type to replace\)/);
  assert.match(html, /type="password"/);
  assert.match(html, /data-svc-open="razorpay"[^>]*disabled/);
  assert.match(html, /Not yet: live keys missing/);
  assert.match(html, /AI helpers can't read them/);
  assert.match(html, /WhatsApp · Chat link/);
  assert.doesNotMatch(html, /data-svc-open="link"/);          // the chat link has no live mode
});

test("going live needs the exact words and the tick, in a box that says what changes", () => {
  const ready = { ...VIEW, providers: [{ ...VIEW.providers[0], live_blockers: [] }] };
  const st = { typed: {}, open: { razorpay: true }, live: { razorpay: { confirm: "i understand", tested: true } } };
  let html = servicesPanel(ready, st, esc);
  assert.match(html, /Real payments will be taken/);
  assert.match(html, /data-svc-golive="razorpay" disabled/);
  assert.equal(liveReady(st, "razorpay"), false);
  st.live.razorpay.confirm = CONFIRM;
  assert.equal(liveReady(st, "razorpay"), true);
  html = servicesPanel(ready, st, esc);
  assert.doesNotMatch(html, /data-svc-golive="razorpay" disabled/);
  const live = { ...ready, providers: [{ ...ready.providers[0], mode: "live" }] };
  assert.match(servicesPanel(live, { open: {}, live: {} }, esc), /Back to test mode/);
  assert.equal(editMode(live.providers[0], {}), "live");
});

test("only typed keys are sent, and nothing when none were typed", () => {
  assert.equal(keysPayload("razorpay", "test", { RAZORPAY_KEY_ID: "  " }), null);
  assert.deepEqual(keysPayload("razorpay", "test", { RAZORPAY_KEY_ID: " rzp_test_x ", RAZORPAY_KEY_SECRET: "" }),
    { provider: "razorpay", mode: "test", values: { RAZORPAY_KEY_ID: "rzp_test_x" } });
});

test("a project with no services says so, and names are escaped", () => {
  assert.match(servicesPanel({ providers: [] }, {}, esc), /use no payments, email or WhatsApp yet/);
  const bad = { providers: [{ id: "stripe", part: "payments", mode: "test", keys: { test: [{ name: "STRIPE_SECRET_KEY", set: true, shown: "<img onerror=x>" }] }, live_blockers: [] }] };
  assert.doesNotMatch(servicesPanel(bad, {}, esc), /<img/);
});

test("keys can go in before any build picked a service: Add a service shows an empty card (app 2.0.0b63)", async () => {
  const { shownProviders, addable, NAMES } = await import("../src/services.js");
  const empty = { where: "the keyring", public_url: null, providers: [] };
  let html = servicesPanel(empty, { typed: {}, added: [] }, esc);
  assert.match(html, /add one here to save its keys now/);
  assert.match(html, /data-svc-add="resend"/);
  assert.match(html, /data-svc-add="razorpay"/);
  html = servicesPanel(empty, { typed: {}, added: ["resend"] }, esc);
  assert.match(html, /data-svc-card="resend"/);
  assert.match(html, /data-svc-key="resend:RESEND_API_KEY"/);
  assert.match(html, /data-svc-save="resend"/);
  assert.doesNotMatch(html, /data-svc-add="resend"/);
  assert.deepEqual(shownProviders(empty, ["resend", "nope"]).map((p) => p.id), ["resend"]);
  const fromEngine = { providers: [{ id: "resend", part: "email", mode: "test", keys: { test: [], live: [] } }] };
  assert.equal(shownProviders(fromEngine, ["resend"]).length, 1);           // the engine's entry wins once saved
  assert.equal(addable(fromEngine, []).includes("resend"), false);
  assert.deepEqual(NAMES.cloud.includes("WHATSAPP_VERIFY_TOKEN"), true);
});
