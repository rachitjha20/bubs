// The Skills page's pure parts (desktop/src/skillsview.js, also served to the web app as /vendor/skillsview.js).
import { test } from "node:test";
import assert from "node:assert/strict";
import { filterRoles, chipCounts, packChip, readerHtml, stripLoad, ownForm, learnedHtml } from "../src/skillsview.js";

const roles = [
  { id: "developer", name: "Dev", team: "engineering", does: "Builds it", used: ["developer-web"],
    packs: [{ id: "developer", kind: "core", title: "Core", words: [] }, { id: "developer-web", kind: "topic", title: "Web", words: ["react", "css", "html", "forms"] }] },
  { id: "copywriter", name: "Quill", team: "growth", does: "Writes words", used: [],
    packs: [{ id: "copywriter", kind: "core", title: "Core", words: [] }, { id: "own:copywriter/tone", kind: "own", title: "Tone", words: [] }] },
];

test("search finds a role by a skill's load word, and filters by team, mine and used", () => {
  assert.deepEqual(filterRoles(roles, "react", "all").map((r) => r.id), ["developer"]);
  assert.deepEqual(filterRoles(roles, "", "growth").map((r) => r.id), ["copywriter"]);
  assert.deepEqual(filterRoles(roles, "", "mine").map((r) => r.id), ["copywriter"]);
  assert.deepEqual(filterRoles(roles, "", "used").map((r) => r.id), ["developer"]);
  assert.deepEqual(chipCounts(roles), { all: 2, mine: 1, used: 1, engineering: 1, growth: 1 });
});

test("a pack chip shows its first words, a used tick and turned-off state, and escapes text", () => {
  const h = packChip({ id: "developer-web", kind: "topic", title: "Web<b>", words: ["react", "css", "html", "forms"], off: true }, true, false);
  assert.match(h, /class="pk topic off used"/);
  assert.match(h, /react, css, html…/);
  assert.match(h, /✓/);
  assert.ok(!h.includes("<b>"));
});

test("the reader: core packs can't be turned off, topic packs show their words, own packs can be edited", () => {
  const dev = roles[0];
  assert.match(readerHtml(null), /Pick a skill/);
  const core = readerHtml({ id: "developer", kind: "core", title: "Core", words: [], text: "Do it well." }, dev, false);
  assert.match(core, /reads this with every task/);
  assert.ok(!core.includes("data-pack-off"));
  const topic = readerHtml({ id: "developer-web", kind: "topic", title: "Web", words: ["react"], text: "# Web\nLoad words: react.\nUse it.", credit: "From X (MIT)" }, dev, true);
  assert.match(topic, /data-pack-off="developer-web"/);
  assert.match(topic, /Sent with your last chat/);
  assert.match(topic, /From X \(MIT\)/);
  assert.ok(!topic.includes("Load words"));
  const own = readerHtml({ id: "own:copywriter/tone", kind: "own", title: "Tone", words: [], text: "Be warm." }, roles[1], false, "del");
  assert.match(own, /Delete it\? Click again/);
  assert.match(own, /data-own-edit/);
});

test("stripLoad, the own-skill form and the learned card", () => {
  assert.equal(stripLoad("A.\nLoad words: a, b.\nB.").includes("Load words"), false);
  assert.match(ownForm(roles[0], { title: "x<", text: "", slug: "" }, "Too long"), /x&lt;[\s\S]*Too long/);
  const l = learnedHtml([{ id: "s1", label: "Svelte", status: "pending", sources: ["a", "b"] }, { id: "s2", label: "Go", status: "kept", sources: [] }], "PIP");
  assert.match(l, /Keep the Svelte skill\?/);
  assert.match(l, /2 official pages/);
  assert.match(l, /data-learned-read="s2"/);
});
