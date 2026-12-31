import test from "node:test";
import assert from "node:assert/strict";
import { chatGroups, chatLine, teamRows, aiLabel, progressOf } from "../src/fullwin.js";
import { composerState } from "../src/chat.js";
import { normalize } from "../src/squad.js";

const NOW = new Date(2026, 11, 27, 15, 0).getTime();
const H = 3600000;

test("chats are grouped Today, Yesterday and Earlier, and search looks at every request in a chat", () => {
  const chats = [
    { id: "a", title: "Cafe system", runs: ["a", "a2"], last: "a2", updated: NOW - H },
    { id: "b", title: "Diwali offer", runs: ["b"], last: "b", updated: NOW - 20 * H },
    { id: "c", title: "Pricing copy", runs: ["c"], last: "c", updated: NOW - 80 * H },
  ];
  const runs = [{ id: "a2", goal: "Add a QR menu" }, { id: "a", goal: "Cafe system" }, { id: "b", goal: "Diwali offer" }, { id: "c", goal: "Pricing copy" }];
  const g = chatGroups(chats, runs, "", NOW);
  assert.deepEqual(g.map((x) => [x.label, x.chats.map((c) => c.id)]), [["Today", ["a"]], ["Yesterday", ["b"]], ["Earlier", ["c"]]]);
  assert.deepEqual(chatGroups(chats, runs, "qr", NOW).flatMap((x) => x.chats.map((c) => c.id)), ["a"]);
  assert.deepEqual(chatGroups(chats, runs, "nothing like it", NOW), []);
});

test("a chat's line says what it is doing", () => {
  const c = { id: "a", runs: ["a", "b"], last: "b" };
  assert.deepEqual(chatLine(c, [{ id: "b", status: "running" }]), { dot: "run", text: "Team working" });
  assert.equal(chatLine(c, [{ id: "b", status: "running" }], [{ id: "x" }]).text, "Needs your OK");
  assert.deepEqual(chatLine(c, [{ id: "b", status: "done" }]), { dot: "ok", text: "2 messages" });
  assert.equal(chatLine(c, [{ id: "b", status: "failed" }]).dot, "bad");
  assert.match(chatLine(c, [{ id: "b", status: "cancelled" }]).text, /^Stopped/);
});

test("the team panel lists Pip first, then each owner with their part", () => {
  const sq = normalize("app", {
    goal: "Cafe system", run: { id: "r1", status: "running" },
    roster: { manager: { name: "Captain", team: "lead" }, developer: { name: "Forge", team: "engineering" }, designer: { name: "Palette", team: "product" } },
    agents: { developer: { state: "working" } },
    tasks: [{ id: "t1", title: "Backend and admin", agent: "developer", state: "done" }, { id: "t2", title: "Screens", agent: "designer", state: "running" }],
    metrics: { tasks_done: 1, tasks_total: 2 },
  });
  const rows = teamRows(sq);
  assert.deepEqual(rows.map((r) => r.name), ["Captain", "Forge", "Palette"]);
  assert.equal(rows[1].line, "Done: Backend and admin");
  assert.equal(rows[2].line, "Working: Screens");
  assert.equal(rows[2].cls, "run");
  assert.deepEqual(progressOf(sq), { head: "1 of 2", sub: "parts done so far", pct: 50, cls: "" });
  assert.equal(teamRows(null).length, 0);
  assert.equal(progressOf(null), null);
});

test("the AI chip names the model, or what is missing", () => {
  assert.equal(aiLabel(null, null, false, { state: "starting" }).name, "Getting ready…");
  assert.equal(aiLabel(null, null, false, { state: "missing" }).cls, "warn");
  assert.equal(aiLabel({ provider: "anthropic", model: "claude-haiku-5-5" }, { run_cost_limit: 0.25 }, true).name, "claude-haiku-5-5");
  assert.equal(aiLabel({ provider: "anthropic", model: "x" }, { run_cost_limit: 0.25 }, true).limit, "$0.25 a request");
  assert.match(aiLabel({ provider: "anthropic", key_missing: true }, null, true).name, /add a key/);
  assert.match(aiLabel({ provider: "mock", offline: true }, null, true).name, /Demo/);
});

test("with Desktop's own engine the box waits for it instead of asking to start an app", () => {
  const off = { state: "offline" };
  const c = composerState(off, null, false, { appOnline: false, engine: { state: "starting", note: "" } });
  assert.equal(c.enabled, false);
  assert.equal(c.action, null);
  assert.equal(c.mode, "starting");
  const m = composerState(off, null, false, { appOnline: false, engine: { state: "missing", note: "No engine inside." } });
  assert.equal(m.mode, "noengine");
  assert.equal(m.note, "No engine inside.");
  // external backend: as before
  assert.equal(composerState(off, null, false, { appOnline: false, engine: null }).action, "start");
  // once the engine is up the usual rules apply
  assert.equal(composerState({ state: "online", kind: "app" }, null, false, { appOnline: true, engine: { state: "running" } }).enabled, true);
});

test("the shared message renderer draws every kind of message without missing names", async () => {
  const { makeRender } = await import("../src/render.js");
  const sq = normalize("app", { goal: "g", run: { id: "r", status: "running" }, roster: { manager: { team: "lead" }, dev: { name: "Forge", team: "engineering" } },
    tasks: [{ id: "t1", title: "Build", agent: "dev", state: "running" }] });
  const r = makeRender({ squad: sq, open: new Set(), approvals: [], answering: new Set() });
  assert.equal(r.agentPhase(sq.agents.find((a) => a.id === "dev"), sq), "active");
  for (const m of [{ kind: "request", from: "you", text: "hi" }, { kind: "plan", from: "manager", text: "Plan.", items: [{ id: "t1", title: "Build", phase: "active", agent: sq.agents[1] }] },
    { kind: "progress", from: "dev", task: "t1", text: "x", since: Date.now() }, { kind: "done", from: "dev", text: "ok" }, { kind: "final", from: "manager", summary: "Done", text: "a", status: "done" }]) {
    assert.match(r.msgHTML({ id: "m", ...m }), /<li class="msg/);
  }
});

test("an AI per kind of task: only kinds off the main AI are saved, and missing keys are named", async () => {
  const { teamAiPatch, missingKeys, TEAM_KINDS } = await import("../src/aisetup.js");
  assert.equal(TEAM_KINDS.length, 7);
  assert.deepEqual(teamAiPatch({ engineering: { provider: "openai", model: " gpt-x " }, growth: { provider: "", model: "ignored" }, checking: { provider: "gemini" } }),
    { engineering: { provider: "openai", model: "gpt-x" }, checking: { provider: "gemini" } });
  assert.deepEqual(teamAiPatch({}), {});
  const cfg = { provider: "anthropic", fallbacks: [{ provider: "groq" }], team_ai: { engineering: { provider: "openai" }, core: { provider: "ollama" } },
    providers: [{ name: "anthropic", needs_key: true, key: "environment variable" }, { name: "openai", needs_key: true, key: "missing" },
      { name: "groq", needs_key: true, key: "missing" }, { name: "ollama", needs_key: false, key: "missing" }] };
  assert.deepEqual(missingKeys(cfg), ["groq", "openai"].sort((a, b) => ["anthropic", "groq", "openai"].indexOf(a) - ["anthropic", "groq", "openai"].indexOf(b)));
  assert.deepEqual(missingKeys(null), []);
});

test("one AI or different AIs: a helper's own AI, keys only while split, and models without a price (b47)", async () => {
  const { roleAiPatch, kindOf, unpricedModels, missingKeys } = await import("../src/aisetup.js");
  assert.deepEqual(roleAiPatch({ security: { provider: "qwen", model: " qwen4-max " }, critic: { provider: "" }, captain: { provider: "openai" } }),
    { security: { provider: "qwen", model: "qwen4-max" } });
  assert.equal(kindOf({ id: "critic", team: "core" }), "checking");
  assert.equal(kindOf({ id: "developer", team: "engineering" }), "engineering");
  assert.equal(kindOf({ id: "mine", team: "custom" }), "");
  const provs = [{ name: "anthropic", needs_key: true, key: "environment variable", default_model: "claude-opus-5-5" },
    { name: "qwen", needs_key: true, key: "missing" }, { name: "deepseek", needs_key: true, key: "missing" }];
  const cfg = { providers: provs, provider: "anthropic", role_ai: { security: { provider: "qwen" } }, team_ai: { growth: { provider: "deepseek" } },
    priced: ["claude-opus-5-5", "deepseek-flash"], prices_yours: { "my-qwen": { input: 1, output: 2 } }, roles: [{ id: "security", name: "Shield" }] };
  assert.deepEqual(missingKeys({ ...cfg, split_ai: true }), ["deepseek", "qwen"]);
  assert.deepEqual(missingKeys({ ...cfg, split_ai: false }), []);     // one AI: the other picks are kept but unused
  const pick = { provider: "anthropic", model: "", split_ai: true, team_ai: { growth: { provider: "deepseek", model: "deepseek-flash" } },
    role_ai: { security: { provider: "qwen", model: "qwen-unknown" }, critic: { provider: "qwen", model: "my-qwen" } } };
  assert.deepEqual(unpricedModels(cfg, pick), [{ model: "qwen-unknown", provider: "qwen", for: ["Shield"] }]);
  assert.deepEqual(unpricedModels(cfg, { ...pick, split_ai: false }), []);
  // A provider with no default model and no model picked can't be priced: it's named so a model gets picked.
  assert.deepEqual(unpricedModels(cfg, { provider: "qwen", model: "" }), [{ model: "", provider: "qwen", for: ["main AI"] }]);
});

test("the server address box shows for any other OpenAI-compatible server, and while an address is set", async () => {
  const { baseShown } = await import("../src/aisetup.js");
  assert.equal(baseShown("openai-compatible", {}), true);
  assert.equal(baseShown("anthropic", {}), false);
  assert.equal(baseShown("anthropic", { provider: "anthropic", base_url: "https://proxy.example/v1" }), true);
  assert.equal(baseShown("groq", { provider: "anthropic", base_url: "https://proxy.example/v1" }), false);
});
