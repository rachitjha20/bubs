// Put it online (app 2.0.0b52 planned): the review card and Settings, Hosting.
import { test } from "node:test";
import assert from "node:assert/strict";
import { publishCard, publishBlock, anywayIds, pressBody, hostingPart, fixGoal, isBusy } from "../src/publishcard.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const RV = {
  host: "fly", host_label: "Fly.io", connected: true, account: "my-apps", name: "pet-food-shop",
  address: "https://pet-food-shop.fly.dev", kind: "server", who_can_see: "Anyone with the address",
  app: { lang: "python", start: "python app.py", port: 5000, data: ["sqlite"], db_dir: "data" }, writes_dockerfile: true,
  cost: { monthly: 2.34, text: "About $2.34 a month", parts: [{ what: "small machine", monthly: 2.19 }, { what: "1 GB disk", monthly: 0.15 }], free_usage: 5, as_of: "2026-12-30" },
  files: [{ path: "app.py", size: 300 }, { path: "templates/<i>.html", size: 90 }], file_count: 2, bytes: 390,
  left_out: [{ path: ".env", why: "secret file" }, { path: "data/shop.db", why: "local database" }],
  copy_data: false, secrets: ["MAIL_API_KEY"], saved_secrets: [], service_modes: {},
  security: { available: true, fix: 0, note: 0, findings: [], text: "No problems found" },
  problems: [], update: false, changed: null, digest: "abc:fly:pet-food-shop", can_publish: true,
};

test("the review shows the address, cost, what goes and what stays, and escapes names", () => {
  const h = publishCard("r1", "p1", { online: null, job: null }, RV, {}, esc);
  assert.match(h, /About \$2\.34 a month/);
  assert.match(h, /I understand this may cost money on my Fly\.io account/);
  assert.match(h, /\.env <span class="muted">\(secret file\)/);
  assert.match(h, /data\/shop\.db <span class="muted">\(local database\)/);
  assert.match(h, /Kept on a 1 GB disk/);
  assert.match(h, /MAIL_API_KEY/);
  assert.match(h, /No problems found/);
  assert.ok(!h.includes("<i>.html"));
  assert.match(h, /data-pubgo="1" disabled/);          // the cost is not ticked yet
  assert.equal(publishBlock(RV, {}), "Tick that you understand this may cost money.");
  assert.equal(publishBlock(RV, { cost: true }), "");
  assert.match(publishCard("r1", "p1", {}, RV, { cost: true }, esc), /data-pubgo="1" >Publish/);
});

test("a fix finding locks Publish and Publish anyway names each one", () => {
  const rv = { ...RV, cost: { ...RV.cost, monthly: 0, parts: [] }, can_publish: false,
    security: { available: true, fix: 1, note: 1, text: "1 to fix before publishing", findings: [
      { id: "f1", level: "fix", title: "A key is in the page code", where: "js/app.js", line: 12, evidence: "sk-…9f2a", fix: "move it" },
      { id: "f2", level: "note", title: "No rate limit", where: "app.py" }] } };
  const h = publishCard("r1", "p1", {}, rv, {}, esc);
  assert.match(h, /data-pubgo="1" disabled/);
  assert.match(h, /Ask Bubs to fix these/);
  assert.match(h, /Publish anyway…/);
  assert.deepEqual(anywayIds(rv), ["f1"]);
  assert.deepEqual(pressBody(rv, {}, true).publish_anyway, ["f1"]);
  assert.match(fixGoal(rv), /A key is in the page code in js\/app\.js line 12: move it/);
  assert.ok(!fixGoal(rv).includes("No rate limit"));
  assert.deepEqual(anywayIds({ security: { available: false } }), ["no-check"]);
});

test("the press carries only reviewed parts, typed secrets once, and a real confirm", () => {
  const b = pressBody(RV, { cost: true, secrets: { MAIL_API_KEY: "v", OTHER: "x" } }, false);
  assert.equal(b.confirm, true);
  assert.equal(b.digest, RV.digest);
  assert.deepEqual(b.secrets, { MAIL_API_KEY: "v" });
  assert.equal(b.accept_cost, true);
  assert.equal(b.publish_anyway, undefined);
});

test("not connected or a problem: no Publish, and it says why", () => {
  assert.equal(publishBlock({ ...RV, connected: false }, { cost: true }), "Connect Fly.io in Settings, Hosting first.");
  assert.match(publishBlock({ ...RV, problems: ["This app has a server. Use Fly.io."] }, { cost: true }), /Use Fly\.io/);
  const h = publishCard("r1", "p1", {}, { ...RV, problems: ["Move the database"] }, { cost: true }, esc);
  assert.ok(!h.includes("Publish anyway"));
});

test("online, busy, failed and offline states", () => {
  assert.match(publishCard("r", "p", { online: null, job: null }, null, {}, esc), /Put it online/);
  const busy = { job: { status: "building", log: ["Building on Fly.io's builder"] } };
  assert.ok(isBusy(busy));
  assert.match(publishCard("r", "p", busy, null, {}, esc), /Building on the host/);
  const failed = { online: { state: "online" }, job: { status: "failed", kind: "update", error: "health check failed", kept: "Your app is still online, on the version from before." } };
  const f = publishCard("r", "p", failed, null, {}, esc);
  assert.match(f, /The update didn't go online/);
  assert.match(f, /still online/);
  assert.match(f, /Try again/);
  const on = { online: { state: "online", host: "fly", address: "https://x.fly.dev", cost: 2.34, name: "x" }, job: { status: "online", live: { ok: true, text: "loaded 3 pages (no forms were sent)" } } };
  const o = publishCard("r", "p", on, null, {}, esc);
  assert.match(o, /Live check passed/);
  assert.match(o, /Update online copy/);
  assert.match(o, /Take offline/);
  const off = publishCard("r", "p", { online: { ...on.online, state: "offline" } }, null, {}, esc);
  assert.match(off, /Delete from the host/);
  assert.equal(publishCard("r", null, {}, null, {}, esc), "");
});

test("Hosting shows connected accounts and never a token", () => {
  const d = { hosts: [
    { host: "cloudflare", label: "Cloudflare", for: "static sites", connected: true, account: "my-apps", token: "OS keyring", token_help: "help", token_page: "https://x" },
    { host: "fly", label: "Fly.io", for: "apps with a server", connected: false, token: "missing", token_help: "help", token_page: "https://y", tool: { found: false } }] };
  const h = hostingPart(d, {}, esc);
  assert.match(h, /Connected as "my-apps"/);
  assert.match(h, /Get flyctl/);
  assert.match(h, /type="password"/);
  assert.ok(!/value="[^"]+" data-hosttoken/.test(h));
});
