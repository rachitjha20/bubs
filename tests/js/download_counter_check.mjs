// Runs functions/api/dl.js against a stand-in D1 database. Used by tests/test_download_counter.py.
import { onRequestPost, onRequest } from "../../functions/api/dl.js";

const rows = new Map();
let calls = 0;
const DL = {
  prepare(sql) {
    return {
      bind(day, s, k, v, cap) {
        return {
          async run() {
            calls++;
            if (!/ON CONFLICT/.test(sql)) throw new Error("expected an upsert");
            const key = [day, s, k, v].join("|");
            const n = rows.get(key) || 0;
            if (n < cap) rows.set(key, n + 1);
          },
        };
      },
    };
  },
};
const req = (body, origin = "https://bubs.getarq.in", extra = {}) =>
  new Request("https://bubs.getarq.in/api/dl", { method: "POST", headers: { Origin: origin, "Content-Type": "text/plain", ...extra }, body });
const out = {};
const good = JSON.stringify({ s: "linux", k: "deb", v: "0.15.1" });
out.ok = (await onRequestPost({ request: req(good), env: { DL } })).status;
out.foreign = (await onRequestPost({ request: req(good, "https://evil.example"), env: { DL } })).status;
out.noorigin = (await onRequestPost({ request: req(good, ""), env: { DL } })).status;
out.badsys = (await onRequestPost({ request: req(JSON.stringify({ s: "<x>", k: "deb", v: "0.15.1" })), env: { DL } })).status;
out.badver = (await onRequestPost({ request: req(JSON.stringify({ s: "linux", k: "deb", v: "1; DROP" })), env: { DL } })).status;
out.notjson = (await onRequestPost({ request: req("hello"), env: { DL } })).status;
out.big = (await onRequestPost({ request: req("x".repeat(500)), env: { DL } })).status;
out.nodb = (await onRequestPost({ request: req(good), env: {} })).status;
const broken = { prepare() { throw new Error("db down"); } };
out.dbdown = (await onRequestPost({ request: req(good), env: { DL: broken } })).status;
out.get = onRequest().status;
out.callsAfterChecks = calls;
for (let i = 0; i < 2100; i++) await onRequestPost({ request: req(good), env: { DL } });
out.capped = [...rows.values()][0];
out.rowKeys = [...rows.keys()].map((k) => k.split("|").slice(1).join("|"));
console.log(JSON.stringify(out));
