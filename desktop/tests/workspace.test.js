import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { changedSince, treeRows, langFor, langName, previewStart, shownAddress, filesBase } from "../src/workspace.js";

const entries = [
  { path: "src", dir: true, mtime: 0 },
  { path: "src/app.js", dir: false, mtime: 5000 },
  { path: "src/old.js", dir: false, mtime: 100 },
  { path: "index.html", dir: false, mtime: 6000 },
  { path: "package.json", dir: false, mtime: 100 },
];

test("files the chat's requests wrote are marked changed, and their folders too", () => {
  assert.deepEqual(changedSince(entries, 4500), ["src/app.js", "index.html"]);
  assert.deepEqual(changedSince(entries, 0), [], "no chat on screen: nothing is marked");
  const closed = treeRows(entries, new Set(), changedSince(entries, 4500));
  assert.deepEqual(closed.map((r) => [r.path, r.changed]), [["src", true], ["index.html", true], ["package.json", false]]);
  const open = treeRows(entries, new Set(["src"]), []);
  assert.deepEqual(open.map((r) => [r.name, r.depth]), [["src", 0], ["app.js", 1], ["old.js", 1], ["index.html", 0], ["package.json", 0]]);
});

test("each file opens in its language, anything else as plain text", () => {
  assert.equal(langFor("a/b/App.TSX"), "tsx");
  assert.equal(langFor("main.rs"), "rust");
  assert.equal(langFor("server.py"), "python");
  assert.equal(langFor("Makefile"), "");
  assert.equal(langName(langFor("x.unknown")), "Plain text");
});

test("Preview starts on the team's page, or says what an app needs", () => {
  assert.equal(previewStart(entries, false).url, "bubsfiles://localhost/");
  assert.equal(previewStart(entries, true).url, "http://bubsfiles.localhost/");
  assert.equal(previewStart([{ path: "public", dir: true }, { path: "public/index.html" }], false).url, "bubsfiles://localhost/public/");
  const app = previewStart([{ path: "package.json" }], false);
  assert.equal(app.url, "");
  assert.match(app.note, /npm run dev/);
  assert.match(previewStart([], false).note, /Nothing to preview/);
  assert.equal(shownAddress(filesBase(false) + "about.html", false), "Team's files / about.html");
  assert.equal(shownAddress("http://localhost:5173/", false), "http://localhost:5173/");
});

test("the window's page may frame only the team's files and this computer, and calls nothing else", () => {
  const conf = JSON.parse(readFileSync(new URL("../src-tauri/tauri.conf.json", import.meta.url)));
  const csp = conf.app.security.csp;
  const frame = csp.split(";").map((s) => s.trim()).find((s) => s.startsWith("frame-src"));
  assert.ok(frame, "frame-src is set");
  for (const src of frame.split(/\s+/).slice(1)) assert.match(src, /^(bubsfiles:|http:\/\/bubsfiles\.localhost|https?:\/\/(localhost|127\.0\.0\.1|\[::1\]):\*)$/, src);
  assert.match(csp, /script-src 'self';/);
  const cap = JSON.parse(readFileSync(new URL("../src-tauri/capabilities/main.json", import.meta.url)));
  assert.deepEqual(cap.windows, ["main", "app"], "the preview window gets no capability");
});

test("the bundled editor is the one the pinned sources build, under the MIT licence", () => {
  const js = readFileSync(new URL("../src/vendor/codemirror.js", import.meta.url), "utf8");
  assert.match(js.slice(0, 200), /MIT licence/);
  assert.ok(js.length < 1200000, "the editor stays small");
  const lic = readFileSync(new URL("../src/vendor/codemirror-LICENSES.txt", import.meta.url), "utf8");
  for (const p of ["@codemirror/view", "@codemirror/state", "@lezer/common", "codemirror 6.0.2"]) assert.ok(lic.includes(p), p);
  assert.ok(!/\((?!MIT\))[A-Za-z0-9.-]+\)\n=/.test(lic), "every bundled package is MIT");
});
