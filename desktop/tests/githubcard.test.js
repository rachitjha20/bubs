// GitHub projects (app, planned 2.0.0b59): the card under a project chat's answer and Settings, GitHub.
import { test } from "node:test";
import assert from "node:assert/strict";
import { githubCard, githubPart, sendBlock, sendAnywayIds, sendBody, textChanged } from "../src/githubcard.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const RV = {
  repo: "octo/shop", html_url: "https://github.com/octo/shop", private: false, connected: true, account: "octo",
  who_can_see: "Anyone (it's a public repository): octo/shop", branch: "bubs/add-menu-01011200", new_branch: true,
  base: "main", update: false, pr: null, title: "Add a menu page", body: "## What was asked\n\n- Add a menu",
  files: [{ path: "menu.html", status: "added", added: 2, removed: 0 }, { path: "<b>.js", status: "changed", added: 1, removed: 1 }],
  file_count: 2, left_out: [{ path: ".env", status: "added", why: "secret file" }],
  security: { available: true, fix: 0, note: 0, findings: [], text: "No problems found" }, problems: [],
  digest: "d1", can_send: true,
};
const ST = { linked: true, full_name: "octo/shop", default_branch: "main", can_push: true, branch: "main", changes: 2,
  prs: [{ number: 7, title: "Old <x>", state: "merged", branch: "bubs/old", url: "https://github.com/octo/shop/pull/7" }] };

test("the review shows where it goes, every file, what stays, and escapes names", () => {
  const h = githubCard("r1", "p1", ST, RV, {}, esc);
  assert.match(h, /bubs\/add-menu-01011200<\/span> into <span class="mono">main/);
  assert.match(h, /Anyone \(it&#39;s a public repository\)/);
  assert.match(h, /menu\.html<\/button> <span class="muted">added \+2 −0/);
  assert.match(h, /\.env <span class="muted">\(secret file\)/);
  assert.match(h, /Left in your folder, never sent/);
  assert.match(h, /No problems found/);
  assert.ok(!h.includes("<b>.js"));
  assert.match(h, /data-ghgo="1" >Send/);
  assert.equal(sendBlock(RV), "");
});

test("a press carries exactly what was reviewed; edited text must be checked again", () => {
  assert.deepEqual(sendBody(RV, false), { confirm: true, digest: "d1", title: RV.title, body: RV.body, branch: RV.branch });
  assert.ok(!textChanged(RV, {}));
  assert.ok(textChanged(RV, { title: "Something else" }));
  assert.ok(!textChanged({ ...RV, update: true }, { title: "x" }));
});

test("a fix finding locks Send; Send anyway names every one", () => {
  const rv = { ...RV, can_send: false, security: { available: true, fix: 1, findings: [{ id: "f1", level: "fix", title: "Key in code", where: "app.js" }, { id: "f2", level: "note", title: "n" }], text: "1 to fix" } };
  const h = githubCard("r1", "p1", ST, rv, {}, esc);
  assert.match(h, /data-ghgo="1" disabled/);
  assert.match(h, /Send anyway…/);
  assert.deepEqual(sendAnywayIds(rv), ["f1"]);
  assert.deepEqual(sendBody(rv, true).send_anyway, ["f1"]);
  assert.deepEqual(sendAnywayIds({ security: { available: false } }), ["no-check"]);
  const no = { ...RV, can_send: false, connected: false };
  assert.equal(sendBlock(no), "Connect GitHub in Settings first.");
  const hard = { ...RV, problems: ["Your GitHub account can't push to octo/shop."] };
  assert.ok(!githubCard("r1", "p1", ST, hard, {}, esc).includes("Send anyway"));
});

test("the closed card: branch, changes waiting, pull requests, and the main branch is never a target", () => {
  const h = githubCard("r1", "p1", ST, null, {}, esc);
  assert.match(h, /2 changed files not sent yet/);
  assert.match(h, /#7 Old &lt;x&gt;/);
  assert.match(h, /merged/);
  assert.match(h, /never to main/);
  assert.match(h, /Send as pull request/);
  const open = { ...ST, branch: "bubs/new", prs: [{ number: 8, state: "open", branch: "bubs/new", title: "t" }] };
  assert.match(githubCard("r1", "p1", open, null, {}, esc), /Send changes to the pull request/);
  assert.match(githubCard("r1", "p1", { ...ST, changes: 0 }, null, {}, esc), /data-ghopen="1" disabled/);
  assert.equal(githubCard("r1", "p1", { linked: false, can_link: false }, null, {}, esc), "");
  assert.match(githubCard("r1", "p1", { linked: false, can_link: true, found: "octo/shop" }, null, {}, esc), /Link to GitHub/);
  assert.equal(githubCard("r1", null, ST, null, {}, esc), "");
});

test("opened file shows its change", () => {
  const h = githubCard("r1", "p1", ST, RV, { open: new Set(["menu.html"]), diffs: { "menu.html": "+<h1>Menu</h1>" } }, esc);
  assert.match(h, /aria-expanded="true"/);
  assert.match(h, /\+&lt;h1&gt;Menu/);
});

test("Settings, GitHub: never a token, only where it is", () => {
  const h = githubPart({ connected: true, account: "octo", token: "OS keyring", token_help: "Make a fine-grained token", token_page: "https://github.com/settings/personal-access-tokens/new", git: { found: true } }, {}, esc);
  assert.match(h, /Connected as octo/);
  assert.match(h, /type="password"/);
  assert.match(h, /Disconnect/);
  assert.match(githubPart({ connected: false, git: { found: false, text: "Git isn't installed" } }, {}, esc), /Git isn&#39;t installed/);
  assert.match(githubPart(null, {}, esc), /once the Bubs app is running/);
});
