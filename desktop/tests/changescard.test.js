// What this request changed, and undo, under a run's answer (app 2.0.0b40).
import { test } from "node:test";
import assert from "node:assert/strict";
import { changesCard, changesHeadline, diffLines, undoNote } from "../src/changescard.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const C = {
  state: "changes", running: false, redo: false, can_undo: 3, changed_since: 1, more_files: 0,
  counts: { added: 2, changed: 1, deleted: 1 },
  files: [
    { path: "css/site.css", change: "added", now: "changed-since", undone: false, text: true, added_lines: 2, removed_lines: 0, by: "designer", can_undo: false },
    { path: "index.html", change: "changed", now: "as-left", undone: false, text: true, added_lines: 3, removed_lines: 1, by: "developer", can_undo: true },
    { path: "<b>x</b>.js", change: "added", now: "as-left", undone: false, text: true, added_lines: 4, removed_lines: 0, by: "developer", can_undo: true },
    { path: "notes.txt", change: "deleted", now: "as-left", undone: false, text: true, added_lines: 0, removed_lines: 1, by: "developer", can_undo: true },
  ],
  other: [{ path: "package-lock.json", change: "added" }],
};

test("the headline says what changed, and what an undo left", () => {
  assert.equal(changesHeadline(C), "This request changed 4 files: 2 new, 1 changed, 1 deleted.");
  assert.equal(changesHeadline({ ...C, state: "undone" }), "Undone: the files are back as they were before this request.");
  const part = { ...C, state: "partly-undone", files: C.files.map((f, i) => ({ ...f, undone: i > 0 })) };
  assert.equal(changesHeadline(part), "Partly undone: 3 of 4 files are back as they were.");
});

test("the card lists each file, escaped, with its lines and one undo button", () => {
  const html = changesCard("0123456789ab", C, {}, new Set(), {}, esc);
  assert.match(html, /What this changed/);
  assert.match(html, /&lt;b&gt;x&lt;\/b&gt;\.js/);
  assert.doesNotMatch(html, /<b>x<\/b>/);
  assert.match(html, /\+3<\/span> <span class="ch-minus">−1/);
  assert.match(html, /changed since/);
  assert.match(html, /data-undo="0123456789ab"/);
  assert.match(html, /Puts 3 files back as before; 1 you changed since stays\. You can redo it\./);
  assert.match(html, /1 more file changed while it ran, not by Bubs' own saves/);
  assert.doesNotMatch(html, /data-redo/);
});

test("an opened file shows its lines, and a file changed since offers Undo anyway", () => {
  const diffs = { "css/site.css": { text: true, diff: "--- before/css/site.css\n+++ after/css/site.css\n@@ -0,0 +1,2 @@\n+body{}\n+h1{}" } };
  const html = changesCard("0123456789ab", C, diffs, new Set(["css/site.css"]), {}, esc);
  assert.match(html, /<span class="ch-hunk">@@ -0,0 \+1,2 @@<\/span><span class="ch-add">\+body\{\}<\/span>/);
  assert.doesNotMatch(html, /before\/css/);
  assert.match(html, /data-undofile="css\/site.css"/);
  assert.match(changesCard("0123456789ab", C, { "css/site.css": { loading: true } }, new Set(["css/site.css"]), {}, esc), /Loading…/);
  assert.match(changesCard("0123456789ab", C, { "css/site.css": { text: false, note: "not a text file" } }, new Set(["css/site.css"]), {}, esc), /not a text file/);
});

test("after an undo: Redo, and the note says what was left alone", () => {
  const after = { ...C, state: "partly-undone", can_undo: 0, redo: true, files: C.files.map((f, i) => ({ ...f, undone: i > 0, can_undo: false })) };
  const note = undoNote({ files: 3, skipped: [{ path: "css/site.css", why: "it changed after this request" }] });
  assert.equal(note, "Put back 3 files. Left 1 alone: css/site.css (it changed after this request).");
  const html = changesCard("0123456789ab", after, {}, new Set(), { note }, esc);
  assert.match(html, /data-redo="0123456789ab"/);
  assert.doesNotMatch(html, /data-undo="/);
  assert.match(html, /put back/);
  assert.match(html, /ch-undone/);
  assert.match(html, /role="status">Put back 3 files/);
  assert.equal(undoNote({ files: 1, skipped: [] }, true), "Brought back 1 file.");
});

test("no card for a run still going, or one that changed nothing", () => {
  assert.equal(changesCard("0123456789ab", { ...C, running: true }, {}, new Set(), {}, esc), "");
  assert.equal(changesCard("0123456789ab", { ...C, files: [], other: [] }, {}, new Set(), {}, esc), "");
  assert.equal(changesCard("0123456789ab", null, {}, new Set(), {}, esc), "");
  assert.match(changesCard("0123456789ab", C, {}, new Set(), { busy: "undo" }, esc), /disabled>Undoing…/);
});

test("diff lines get a kind each", () => {
  assert.deepEqual(diffLines("--- a\n+++ b\n@@ -1 +1 @@\n-x\n+y\n z").map((l) => l.kind), ["hunk", "del", "add", "same"]);
});
