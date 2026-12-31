// Anonymous download-click counter for the Bubs website (Cloudflare Pages Function, POST /api/dl).
//
// site/count.js sends {"s": system, "k": kind, "v": version} when someone clicks a link to a release
// file. This adds 1 to that day's total in D1 and keeps nothing else: no IP address, cookie, visitor
// id, browser string or referrer is read or stored. The download link itself goes straight to GitHub,
// so this can fail, be blocked or be switched off without stopping any download.
//
// Table (created once, see docs/website-counter.md):
//   CREATE TABLE downloads (day TEXT, system TEXT, kind TEXT, version TEXT, n INTEGER,
//                           PRIMARY KEY (day, system, kind, version));

const SYSTEMS = new Set(["linux", "windows", "mac", "any"]);
const KINDS = new Set(["appimage", "deb", "rpm", "snap", "exe", "msi", "dmg", "app-zip", "checksums", "other"]);
const ORIGINS = new Set(["https://bubs.getarq.in", "https://bubs-d50.pages.dev"]);
const DAILY_CAP = 2000; // per day, system, kind and version: stops anyone running the totals up forever

const done = () => new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });

export async function onRequestPost({ request, env }) {
  try {
    if (!ORIGINS.has(request.headers.get("Origin") || "")) return done();
    const len = Number(request.headers.get("Content-Length") || "0");
    if (len > 200) return done();
    const text = await request.text();
    if (text.length > 200) return done();
    const b = JSON.parse(text);
    const s = String(b.s || ""), k = String(b.k || ""), v = String(b.v || "");
    if (!SYSTEMS.has(s) || !KINDS.has(k) || !/^\d{1,3}\.\d{1,3}\.\d{1,3}([ab]\d{1,3})?$/.test(v)) return done();
    if (!env.DL) return done();
    const day = new Date().toISOString().slice(0, 10);
    await env.DL.prepare(
      "INSERT INTO downloads (day, system, kind, version, n) VALUES (?1, ?2, ?3, ?4, 1) " +
      "ON CONFLICT (day, system, kind, version) DO UPDATE SET n = n + 1 WHERE n < ?5"
    ).bind(day, s, k, v, DAILY_CAP).run();
  } catch (e) {
    // Counting is best effort. Never report an error to the visitor.
  }
  return done();
}

export function onRequest() {
  return new Response(null, { status: 405, headers: { Allow: "POST", "Cache-Control": "no-store" } });
}
