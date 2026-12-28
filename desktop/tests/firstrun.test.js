import { test } from "node:test";
import assert from "node:assert/strict";
import { describeApproval, approvalCard, folderName } from "../src/approvals.js";
import { needsSetup, chatModels, pickModel, modelNote, moreProviders } from "../src/firstrun.js";
import { groupChats } from "../src/chats.js";
import { esc } from "../src/render.js";

test("a file approval says what it does, which file, in which folder, and what goes in it", () => {
  const d = describeApproval({ id: "a1b2c3d4", kind: "tool", summary: "write_file (write)", folder: "/home/me/Projects/cafe",
    preview: { path: "menu.md", content: { text: "# Menu\nTea 20", chars: 14, lines: 2 } } });
  assert.equal(d.title, "Save a file");
  assert.equal(d.path, "menu.md");
  assert.equal(d.where, "/home/me/Projects/cafe");
  assert.equal(d.body, "# Menu\nTea 20");
  assert.equal(d.more, "2 lines, 14 characters");
  const html = approvalCard(d, esc);
  assert.match(html, /Save a file/);
  assert.match(html, /menu\.md/);
  assert.match(html, /<b>cafe<\/b>/);
  assert.match(html, /Allow once/);
  assert.doesNotMatch(html, /write_file/);
});

test("an approval's text is escaped, and unknown tools still read as words", () => {
  const d = describeApproval({ id: "a1", kind: "tool", summary: "web_fetch (network)", preview: { url: "https://x.test/<b>" } });
  assert.equal(d.title, "Use web fetch");
  assert.deepEqual(d.args, [["url", "https://x.test/<b>"]]);
  assert.doesNotMatch(approvalCard(d, esc), /<b>"?<\/dd>|x\.test\/<b>/);
  const t = describeApproval({ id: "a2", kind: "task", summary: "t1 [finance] Price it", preview: { task: "Price the bread" } }, [{ id: "finance", name: "Penny" }]);
  assert.equal(t.who, "Penny");
  assert.equal(t.body, "Price the bread");
});

test("the folder name is the last part of the path", () => {
  assert.equal(folderName("/home/me/Projects/cafe/"), "cafe");
  assert.equal(folderName(""), "");
});

test("setup opens for the demo model or a missing key, not once the AI is ready", () => {
  const provs = [{ name: "anthropic", needs_key: true, key: "missing" }, { name: "ollama", needs_key: false, key: "" }, { name: "mock", needs_key: false }];
  assert.equal(needsSetup({ provider: "mock", providers: provs }), true);
  assert.equal(needsSetup({ provider: "anthropic", providers: provs }), true);
  assert.equal(needsSetup({ provider: "ollama", providers: provs }), false);
  assert.equal(needsSetup({ provider: "anthropic", providers: [{ name: "anthropic", needs_key: true, key: "keys file" }] }), false);
  assert.equal(needsSetup(null), false);
  assert.deepEqual(moreProviders([...provs, { name: "groq" }]).map((p) => p.name), ["groq"]);
});

test("the model menu keeps writing models, in the provider's order, and preselects sensibly", () => {
  const list = chatModels(["gpt-5.5", "text-embedding-3-large", "whisper-1", "gpt-5.5", "gpt-image-2", "tts-1", "o9"]);
  assert.deepEqual(list, ["gpt-5.5", "o9"]);
  assert.equal(pickModel(["a", "b"], "b", "a"), "b");
  assert.equal(pickModel(["a", "b"], "typo", "b"), "b");
  assert.equal(pickModel(["claude-opus-5-5-20261101", "x"], "", "claude-opus-5-5"), "claude-opus-5-5-20261101");
  assert.equal(pickModel([], "", "z"), "");
  assert.match(modelNote({ ok: true, models: ["a"] }, "claud-opus-5.5"), /isn't one of them/);
  assert.match(modelNote({ ok: false, models: [], detail: "no API key" }), /no API key/);
});

test("a chat knows its folder from its newest run that had one", () => {
  const chats = groupChats([
    { id: "r2", goal: "more", after: "r1", started_at: 2, folder: null },
    { id: "r1", goal: "cafe site", started_at: 1, folder: "/home/me/cafe" },
  ]);
  assert.equal(chats[0].folder, "/home/me/cafe");
});
