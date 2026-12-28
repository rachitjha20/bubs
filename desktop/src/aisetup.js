// Setting the AI up: provider, model, spending limit, more options and the key. Shared by Pip's panel and
// the full window, which hold the same fields with the same ids. The key goes to Rust once, on Save, and
// is never shown again: the page only hears where a key comes from.
import { esc } from "./render.js";
import { chatModels, modelNote } from "./firstrun.js";

/** The kinds of task that may each have an AI of their own (the app's team_ai, 2.0.0b19), in plain words. */
export const TEAM_KINDS = [
  ["engineering", "Code, data and security"], ["product", "Product and design"], ["strategy", "Strategy and research"],
  ["growth", "Marketing and sales"], ["operations", "Money, legal and people"], ["core", "Helpers (search, building)"],
  ["checking", "Checking the work"],
];

/** team_ai to save, from {kind: {provider, model}} as picked: a kind on the main AI is left out. */
export function teamAiPatch(picked) {
  const out = {};
  for (const [kind] of TEAM_KINDS) {
    const p = picked[kind] || {};
    const provider = String(p.provider || "").trim(), model = String(p.model || "").trim();
    if (provider) out[kind] = model ? { provider, model } : { provider };
  }
  return out;
}

/** Providers the saved setup uses (main, backup, each kind's) that need a key and have none. */
export function missingKeys(cfg) {
  const c = cfg || {}, provs = c.providers || [];
  const used = [c.provider, ...(c.fallbacks || []).map((f) => f.provider), ...Object.values(c.team_ai || {}).map((e) => e.provider)];
  return [...new Set(used.filter(Boolean))].filter((n) => { const p = provs.find((x) => x.name === n); return p && p.needs_key && p.key === "missing"; });
}

export function aiSetup({ ui, $, invoke, redraw }) {
  let cfgBusy = false;
  // The models each provider's key can use, asked for once per provider (no tokens spent).
  const lists = {}, asking = new Set();
  async function modelsFor(name, again = false) {
    if (!name || name === "mock" || asking.has(name) || (lists[name] && !again)) return;
    asking.add(name);
    try { lists[name] = await invoke("provider_models", { provider: name }); }
    catch (e) { lists[name] = { ok: false, models: [], detail: String(e) }; }
    asking.delete(name);
    drawAppSetup();
  }
  async function loadAppConfig() {
    if (cfgBusy) return;
    cfgBusy = true;
    try { ui.appCfg = await invoke("app_config"); } catch (err) { ui.appCfg = null; setAppNote(String(err), true); }
    cfgBusy = false;
    drawAppSetup();
  }
  function setAppNote(text, err = false) { ui.appNote = text; ui.appNoteErr = err; const n = $("#app-note"); n.textContent = text; n.classList.toggle("err", err); }
  function keyText(p) {
    if (!p) return "";
    if (!p.needs_key) return "This provider needs no key.";
    if (p.key === "missing") return "No key saved for it yet.";
    return `A key is saved (${p.key}). Paste a new one to replace it.`;
  }
  function drawAppSetup() {
    const c = ui.appCfg || {};
    const st = $("#app-state");
    const online = !!c.online, auto = (c.autostart && c.autostart.state) || "unknown";
    st.className = "app-state " + (online ? "on" : "off");
    const using = ui.appSetup && ui.appSetup.offline ? "the offline demo model (no AI yet)"
      : ui.appSetup && ui.appSetup.provider ? `${ui.appSetup.provider}${ui.appSetup.model ? ", " + ui.appSetup.model : ""}` : "";
    const own = (c.engine || (ui.settings && ui.settings.engine)) !== "external";
    const eng = c.engine_info || ui.engine || {};
    st.innerHTML = `<span class="dot"></span>` + (own
      ? (online ? `<b>Ready</b>${using ? ` on ${esc(using)}` : ""}.` : `<b>${eng.state === "missing" ? "No engine." : "Starting…"}</b> ${esc(eng.note || "Bubs is starting its engine. This takes a few seconds.")}`)
      : online ? `<b>Running</b>${using ? ` on ${esc(using)}` : ""}.`
      : c.installed === false ? "<b>Not installed.</b> Install the Bubs app first (the Bubs README has a one-line installer)."
      : "<b>Not running.</b> Start it to type requests in the team chat.");
    $("#btn-app-start").hidden = own || online || c.installed === false;
    $("#btn-app-stop").hidden = own || !online;
    const box = $("#app-autostart");
    box.checked = auto === "on";
    box.disabled = c.installed === false || auto === "unknown" || auto === "no-app";
    box.closest("label").hidden = own || c.installed === false;
    $("#ai-fields").hidden = !online;
    const sel = $("#app-provider");
    const provs = c.providers || [];
    const opts = provs.map((p) => `<option value="${esc(p.name)}">${esc(p.name === "mock" ? "Offline demo (no AI)" : p.name)}</option>`).join("");
    if (sel.dataset.html !== opts) { sel.innerHTML = opts; sel.dataset.html = opts; }
    if (document.activeElement !== sel && !sel.dataset.touched) sel.value = c.provider || "";
    const cur = provs.find((p) => p.name === sel.value);
    const model = $("#app-model");
    if (document.activeElement !== model && !model.dataset.touched) model.value = sel.value === c.provider ? (c.model || "") : "";
    model.placeholder = (cur && cur.default_model) || "the provider's default";
    // A menu of the models the key can use; typing a name is only the way out when there's no list.
    modelsFor(sel.value);
    const res = lists[sel.value], list = res && res.ok ? chatModels(res.models) : [];
    const pick = $("#app-model-pick");
    const want = model.value.trim();
    const mOpts = list.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("")
      + (want && !list.includes(want) ? `<option value="${esc(want)}">${esc(want)} (not in your key's list)</option>` : "")
      + `<option value="__typed">Type another name…</option>`;
    if (pick.dataset.html !== mOpts) { pick.innerHTML = mOpts; pick.dataset.html = mOpts; }
    if (document.activeElement !== pick && !pick.dataset.typing) pick.value = want ? want : list[0] || "__typed";
    if (!want && list[0] && !model.dataset.touched && document.activeElement !== model) model.value = list[0];
    pick.closest("label").hidden = sel.value === "mock" || !list.length;
    $("#app-model-typed").hidden = sel.value === "mock" || (!!list.length && pick.value !== "__typed");
    $("#app-model-note").textContent = sel.value === "mock" ? "" : modelNote(res && res.ok ? { ...res, models: list } : res, want);
    $("#app-model-note").classList.toggle("err", !!(res && res.ok && want && !list.includes(want)));
    const put = (id, v) => { const el = $("#" + id); if (document.activeElement !== el && !el.dataset.touched) el.value = v; };
    put("app-limit", String(c.run_cost_limit ?? 0));
    put("app-max-tokens", c.max_tokens ? String(c.max_tokens) : "");
    put("app-max-ceiling", c.max_tokens_ceiling ? String(c.max_tokens_ceiling) : "");
    $("#app-max-ceiling").closest("label").hidden = !c.max_tokens_ceiling;
    const tiers = c.model_tiers || {};
    for (const size of ["small", "medium", "large"]) put("app-tier-" + size, tiers[size] || "");
    const fb = (c.fallbacks || [])[0] || {};
    const fbSel = $("#app-fb-provider");
    const fbOpts = `<option value="">None</option>` + provs.filter((p) => p.name !== "mock").map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");
    if (fbSel.dataset.html !== fbOpts) { fbSel.innerHTML = fbOpts; fbSel.dataset.html = fbOpts; }
    put("app-fb-provider", fb.provider || "");
    put("app-fb-model", fb.model || "");
    const fbp = provs.find((p) => p.name === fbSel.value);
    $("#app-fb-model").placeholder = (fbp && fbp.default_model) || "";
    for (const size of ["small", "medium", "large"]) $("#app-tier-" + size).placeholder = $("#app-model").value || $("#app-model").placeholder;
    // One AI per kind of task: a provider (or the main AI) and a model for each.
    const team = c.team_ai || {}, tbox = $("#app-team-ai");
    tbox.hidden = !c.team_ai_supported;
    for (const el of [tbox.previousElementSibling, tbox.previousElementSibling.previousElementSibling]) el.hidden = !c.team_ai_supported;
    const tOpts = `<option value="">Main AI</option>` + provs.filter((p) => p.name !== "mock").map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");
    if (tbox.dataset.html !== tOpts) {
      tbox.innerHTML = TEAM_KINDS.map(([k, label]) => `<div class="field team-row"><span>${esc(label)}</span><div class="team-pick">
        <select id="app-team-${k}" aria-label="AI for ${esc(label)}">${tOpts}</select>
        <input id="app-team-${k}-model" type="text" spellcheck="false" autocomplete="off" aria-label="Model for ${esc(label)}"></div></div>`).join("");
      tbox.dataset.html = tOpts;
      for (const [k] of TEAM_KINDS) for (const id of [`app-team-${k}`, `app-team-${k}-model`]) $("#" + id).addEventListener("input", (e) => { e.target.dataset.touched = "1"; drawAppSetup(); });
    }
    for (const [k] of TEAM_KINDS) {
      put(`app-team-${k}`, (team[k] && team[k].provider) || "");
      put(`app-team-${k}-model`, (team[k] && team[k].model) || "");
      const tp = provs.find((p) => p.name === $(`#app-team-${k}`).value);
      const mi = $(`#app-team-${k}-model`);
      mi.disabled = !tp;
      mi.placeholder = tp ? (tp.default_model || "its default model") : "";
    }
    // Keys: for the main AI by default, or any other provider in use.
    const kf = $("#app-key-for");
    const keyed = provs.filter((p) => p.needs_key);
    const kOpts = keyed.map((p) => `<option value="${esc(p.name)}">${esc(p.name)}${p.key === "missing" ? " (no key yet)" : ""}</option>`).join("");
    if (kf.dataset.html !== kOpts) { kf.innerHTML = kOpts; kf.dataset.html = kOpts; }
    if (!kf.dataset.touched || !keyed.some((p) => p.name === kf.value)) {
      const want = missingKeys(c)[0] || sel.value;
      kf.value = keyed.some((p) => p.name === want) ? want : (keyed[0] ? keyed[0].name : "");
    }
    const kp = provs.find((p) => p.name === kf.value);
    const missing = missingKeys(c);
    $("#app-key-state").textContent = (kp ? keyText(kp) + ` It's kept in ${c.keys_file || "the app's keys file"}, which only you can read, and isn't shown again.` : keyText(cur))
      + (missing.length ? ` Still without a key: ${missing.join(", ")}.` : "");
    kf.closest("label").hidden = !keyed.length;
    $("#app-key").closest("label").hidden = !kp;
    $("#btn-key-save").closest(".row-btns").hidden = !kp;
    $("#app-note").textContent = ui.appNote;
    $("#app-note").classList.toggle("err", ui.appNoteErr);
  }
  const AI_FIELDS = ["app-provider", "app-model", "app-limit", "app-max-tokens", "app-max-ceiling", "app-tier-small", "app-tier-medium", "app-tier-large", "app-fb-provider", "app-fb-model"];
  for (const id of AI_FIELDS) $("#" + id).addEventListener("input", (e) => { e.target.dataset.touched = "1"; if (id === "app-provider") drawAppSetup(); });
  $("#app-key-for").addEventListener("input", (e) => { e.target.dataset.touched = "1"; drawAppSetup(); });
  $("#app-model-pick").addEventListener("change", (e) => {
    const m = $("#app-model");
    if (e.target.value === "__typed") { e.target.dataset.typing = "1"; m.value = ""; m.dataset.touched = "1"; drawAppSetup(); m.focus(); return; }
    delete e.target.dataset.typing;
    m.value = e.target.value; m.dataset.touched = "1"; drawAppSetup();
  });
  async function appAction(fn) {
    setAppNote("…");
    try { setAppNote(await fn()); } catch (err) { setAppNote(String(err), true); }
    try { ui.appSetup = (await invoke("snapshot")).app_setup || ui.appSetup; } catch { /* keep the last */ }
    ui.chatKey = "";
    setTimeout(loadAppConfig, 2500);
    redraw();
  }
  $("#btn-app-start").onclick = () => appAction(() => invoke("start_app"));
  $("#btn-app-stop").onclick = () => appAction(() => invoke("stop_app"));
  $("#app-autostart").onchange = (e) => appAction(() => invoke("set_app_autostart", { on: e.target.checked }));
  $("#btn-app-save").onclick = () => appAction(async () => {
    const v = (id) => $("#" + id).value.trim();
    const patch = { provider: v("app-provider"), model: v("app-model"), run_cost_limit: Number(v("app-limit") || 0),
      model_tiers: { small: v("app-tier-small"), medium: v("app-tier-medium"), large: v("app-tier-large") },
      fallbacks: v("app-fb-provider") ? [{ provider: v("app-fb-provider"), model: v("app-fb-model") }] : [] };
    if (v("app-max-tokens")) patch.max_tokens = Math.round(Number(v("app-max-tokens")));
    if (v("app-max-ceiling") && ui.appCfg && ui.appCfg.max_tokens_ceiling) patch.max_tokens_ceiling = Math.round(Number(v("app-max-ceiling")));
    if (ui.appCfg && ui.appCfg.team_ai_supported) {
      patch.team_ai = teamAiPatch(Object.fromEntries(TEAM_KINDS.map(([k]) => [k, { provider: v(`app-team-${k}`), model: v(`app-team-${k}-model`) }])));
    }
    ui.appCfg = { ...ui.appCfg, ...(await invoke("set_app_config", { patch })) };
    for (const id of AI_FIELDS) delete $("#" + id).dataset.touched;
    for (const [k] of TEAM_KINDS) { delete $(`#app-team-${k}`).dataset.touched; delete $(`#app-team-${k}-model`).dataset.touched; }
    const need = missingKeys(ui.appCfg);
    return need.length ? `Saved. Add a key for ${need.join(", ")} below, or requests that need it will fail.` : "Saved. New requests use it.";
  });
  $("#btn-key-save").onclick = () => appAction(async () => {
    const el = $("#app-key"), key = el.value;
    el.value = "";                                    // the key leaves the page now, and isn't kept here
    const who = $("#app-key-for").value || $("#app-provider").value;
    const r = await invoke("save_key", { provider: who, key });
    delete $("#app-key-for").dataset.touched;
    modelsFor(who, true);
    return r;
  });
  $("#app-key").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#btn-key-save").click(); } });
  return { loadAppConfig, drawAppSetup };
}
