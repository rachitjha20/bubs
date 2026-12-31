// Setting the AI up: provider, model, spending limit, more options and the key. Shared by Pip's panel and
// the full window, which hold the same fields with the same ids. The key goes to Rust once, on Save, and
// is never shown again: the page only hears where a key comes from.
import { esc } from "./render.js";
import { chatModels, modelNote } from "./firstrun.js";

/** The kinds of task that may each have an AI of their own (the app's team_ai, 2.0.0b19), in plain words. */
/** Whether the server address box shows: for "any other OpenAI-compatible server", or while the provider in
 *  use has an address of its own set (so it can be cleared). Switching provider clears it. */
export function baseShown(provider, cfg) {
  return provider === "openai-compatible" || (!!cfg.base_url && provider === cfg.provider);
}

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

/** role_ai to save, from {role id: {provider, model}} as picked: a helper left on its kind's AI is left out. */
export function roleAiPatch(picked) {
  const out = {};
  for (const [rid, p] of Object.entries(picked || {})) {
    const provider = String((p && p.provider) || "").trim(), model = String((p && p.model) || "").trim();
    if (provider && rid !== "captain") out[rid] = model ? { provider, model } : { provider };
  }
  return out;
}

/** The kind of job a role card belongs to (as the app's config.group_of): its team, or checking for the critic. */
export function kindOf(role) {
  if (!role) return "";
  if (role.id === "critic") return "checking";
  return TEAM_KINDS.some(([k]) => k === role.team) ? role.team : "";
}

/** Every model a setup can call that has no price, for a spending limit: [{model, provider, for}] (one per model).
 * A model left empty is the provider's default; one with no default is listed with model "". */
export function unpricedModels(cfg, picked) {
  const c = cfg || {}, provs = c.providers || [], have = new Set([...(c.priced || []), ...Object.keys(c.prices_yours || {})]);
  const p = picked || {}, out = new Map();
  const add = (provider, model, what) => {
    if (!provider || provider === "mock") return;
    const m = String(model || "").trim() || ((provs.find((x) => x.name === provider) || {}).default_model || "");
    if (m && have.has(m)) return;
    const key = m || `(${provider})`;
    if (!out.has(key)) out.set(key, { model: m, provider, for: [] });
    out.get(key).for.push(what);
  };
  add(p.provider, p.model, "main AI");
  for (const [z, m] of Object.entries(p.model_tiers || {})) if (m) add(p.provider, m, `${z} tasks`);
  for (const f of p.fallbacks || []) add(f.provider, f.model, "backup");
  if (p.split_ai) {
    for (const [k, e] of Object.entries(p.team_ai || {})) add(e.provider, e.model, (TEAM_KINDS.find(([x]) => x === k) || [k, k])[1]);
    for (const [r, e] of Object.entries(p.role_ai || {})) add(e.provider, e.model, ((c.roles || []).find((x) => x.id === r) || { name: r }).name);
  }
  return [...out.values()];
}

/** Providers the saved setup uses (main, backup, each kind's, each helper's) that need a key and have none. */
export function missingKeys(cfg) {
  const c = cfg || {}, provs = c.providers || [];
  const split = c.split_ai !== false;
  const used = [c.provider, ...(c.fallbacks || []).map((f) => f.provider),
    ...(split ? [...Object.values(c.team_ai || {}), ...Object.values(c.role_ai || {})].map((e) => e.provider) : [])];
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
    // Any other OpenAI-compatible server: its address (the app's base_url). Shown for that choice, or while an
    // address is set for the provider in use, so it can be changed or cleared.
    $("#app-base-wrap").hidden = !baseShown(sel.value, c);
    put("app-base", sel.value === c.provider ? (c.base_url || "") : "");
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
    // One AI for everything (the default), or different AIs: per kind of job, and per helper (app 2.0.0b47).
    drawSplit(c, provs);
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
  // A list of the models each provider's key can use, for the per-job and per-helper model boxes.
  function modelListId(name) {
    const id = "bubs-models-" + String(name).replace(/[^a-z0-9_-]/gi, "_");
    let dl = document.getElementById(id);
    if (!dl) { dl = document.createElement("datalist"); dl.id = id; document.body.appendChild(dl); }
    const res = lists[name], list = res && res.ok ? chatModels(res.models) : [];
    const html = list.map((m) => `<option value="${esc(m)}"></option>`).join("");
    if (dl.dataset.html !== html) { dl.innerHTML = html; dl.dataset.html = html; }
    return id;
  }
  function splitOn(c) {
    const many = $("#app-split-many"), one = $("#app-split-one");
    if (!many.dataset.touched && !one.dataset.touched) { many.checked = !!c.split_ai; one.checked = !c.split_ai; }
    return many.checked;
  }
  function modelBox(input, prov, provs) {
    const tp = provs.find((p) => p.name === prov);
    input.disabled = !tp;
    input.placeholder = tp ? (tp.default_model || "pick or type a model") : "";
    if (tp) { modelsFor(prov); input.setAttribute("list", modelListId(prov)); } else input.removeAttribute("list");
  }
  function drawSplit(c, provs) {
    const wrap = $("#app-split-wrap");
    wrap.hidden = !c.team_ai_supported;
    if (!c.team_ai_supported) return;
    const many = splitOn(c);
    $("#app-split-box").hidden = !many;
    const put = (id, v) => { const el = $("#" + id); if (document.activeElement !== el && !el.dataset.touched) el.value = v; };
    const team = c.team_ai || {}, tbox = $("#app-team-ai");
    const pOpts = provs.filter((p) => p.name !== "mock").map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("");
    const tOpts = `<option value="">The AI above</option>` + pOpts;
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
      modelBox($(`#app-team-${k}-model`), $(`#app-team-${k}`).value, provs);
    }
    // One helper's own AI: rows for the helpers picked so far, and a menu to add one.
    const roleWrap = $("#app-role-wrap"), roles = c.roles || [];
    roleWrap.hidden = !c.role_ai_supported || !roles.length;
    if (roleWrap.hidden) return;
    if (!ui.roleAi) ui.roleAi = JSON.parse(JSON.stringify(c.role_ai || {}));
    const rbox = $("#app-role-ai"), ids = Object.keys(ui.roleAi);
    const label = (r) => { const k = TEAM_KINDS.find(([x]) => x === kindOf(r)); return `${r.name}${k ? ` (${k[1]})` : ""}`; };
    const sig = ids.join(",") + "|" + pOpts;
    if (rbox.dataset.sig !== sig) {
      rbox.innerHTML = ids.map((rid) => {
        const r = roles.find((x) => x.id === rid) || { id: rid, name: rid };
        return `<div class="field team-row role-row" data-rid="${esc(rid)}"><span title="${esc(r.does || "")}">${esc(label(r))}</span><div class="team-pick role-pick">
          <select data-k="provider" aria-label="AI for ${esc(r.name)}">${pOpts}</select>
          <input data-k="model" type="text" spellcheck="false" autocomplete="off" aria-label="Model for ${esc(r.name)}">
          <button type="button" class="ghost role-del" aria-label="Back to its kind's AI: ${esc(r.name)}" title="Back to its kind's AI">×</button></div></div>`;
      }).join("");
      rbox.dataset.sig = sig;
      for (const row of rbox.querySelectorAll(".role-row")) {
        const rid = row.dataset.rid;
        for (const el of row.querySelectorAll("[data-k]")) {
          el.value = (ui.roleAi[rid] || {})[el.dataset.k] || "";
          el.addEventListener("input", () => { ui.roleAi[rid] = { ...ui.roleAi[rid], [el.dataset.k]: el.value }; ui.roleDirty = true; drawAppSetup(); });
        }
        row.querySelector(".role-del").addEventListener("click", () => { delete ui.roleAi[rid]; ui.roleDirty = true; drawAppSetup(); });
      }
    }
    for (const row of rbox.querySelectorAll(".role-row")) modelBox(row.querySelector('[data-k="model"]'), row.querySelector('[data-k="provider"]').value, provs);
    const add = $("#app-role-add");
    const free = roles.filter((r) => !(r.id in ui.roleAi));
    const aOpts = `<option value="">Pick a helper…</option>` + TEAM_KINDS.map(([k, kl]) => {
      const inKind = free.filter((r) => kindOf(r) === k);
      return inKind.length ? `<optgroup label="${esc(kl)}">${inKind.map((r) => `<option value="${esc(r.id)}">${esc(r.name)}</option>`).join("")}</optgroup>` : "";
    }).join("") + (free.some((r) => !kindOf(r)) ? `<optgroup label="Your own helpers">${free.filter((r) => !kindOf(r)).map((r) => `<option value="${esc(r.id)}">${esc(r.name)}</option>`).join("")}</optgroup>` : "");
    if (add.dataset.html !== aOpts) { add.innerHTML = aOpts; add.dataset.html = aOpts; }
    add.closest("label").hidden = !free.length;
    drawPrices(c);
  }
  // A spending limit needs a price for every model a request can call: say which have none, and take yours.
  function picked() {
    const v = (id) => { const el = $("#" + id); return el ? el.value.trim() : ""; };
    const c = ui.appCfg || {};
    const out = { provider: v("app-provider"), model: v("app-model"),
      model_tiers: { small: v("app-tier-small"), medium: v("app-tier-medium"), large: v("app-tier-large") },
      fallbacks: v("app-fb-provider") ? [{ provider: v("app-fb-provider"), model: v("app-fb-model") }] : [] };
    if (c.team_ai_supported) {
      out.split_ai = $("#app-split-many").checked;
      out.team_ai = teamAiPatch(Object.fromEntries(TEAM_KINDS.map(([k]) => [k, { provider: v(`app-team-${k}`), model: v(`app-team-${k}-model`) }])));
      if (c.role_ai_supported) out.role_ai = roleAiPatch(ui.roleAi || c.role_ai);
    }
    return out;
  }
  function drawPrices(c) {
    const box = $("#app-price-box");
    const limit = Number($("#app-limit").value || 0);
    const need = c.prices_known && limit > 0 ? unpricedModels(c, picked()) : [];
    box.hidden = !need.length;
    if (!need.length) return;
    const named = need.filter((n) => n.model), unnamed = need.filter((n) => !n.model);
    $("#app-price-note").textContent = (named.length ? `With a limit, Bubs needs a price for every model it may use, and has none for ${named.map((n) => `${n.model} (${n.for.join(", ")})`).join("; ")}. Add the price from the provider's price page, in US$ per million tokens, or a request stops before it starts.` : "")
      + (unnamed.length ? ` Pick a model for ${unnamed.map((n) => `${n.provider} (${n.for.join(", ")})`).join("; ")}: it has no default.` : "");
    const rows = $("#app-price-rows"), sig = named.map((n) => n.model).join("|");
    if (rows.dataset.sig !== sig) {
      const keep = Object.fromEntries([...rows.querySelectorAll("[data-m]")].map((el) => [el.dataset.m + "/" + el.dataset.k, el.value]));
      rows.innerHTML = named.map((n) => `<div class="field team-row"><span>${esc(n.model)}</span><div class="team-pick">
        <input data-m="${esc(n.model)}" data-k="input" type="number" min="0" max="10000" step="0.01" inputmode="decimal" placeholder="Input $/M" aria-label="Input price for ${esc(n.model)}">
        <input data-m="${esc(n.model)}" data-k="output" type="number" min="0" max="10000" step="0.01" inputmode="decimal" placeholder="Output $/M" aria-label="Output price for ${esc(n.model)}"></div></div>`).join("");
      for (const el of rows.querySelectorAll("[data-m]")) el.value = keep[el.dataset.m + "/" + el.dataset.k] || "";
      rows.dataset.sig = sig;
    }
  }
  function newPrices() {
    const out = {}, rows = $("#app-price-rows");
    if ($("#app-price-box").hidden) return null;
    for (const el of rows.querySelectorAll('[data-k="input"]')) {
      const o = rows.querySelector(`[data-k="output"][data-m="${CSS.escape(el.dataset.m)}"]`);
      if (el.value !== "" && o && o.value !== "") out[el.dataset.m] = { input: Number(el.value), output: Number(o.value) };
    }
    return Object.keys(out).length ? out : null;
  }
  const AI_FIELDS = ["app-provider", "app-model", "app-base", "app-limit", "app-max-tokens", "app-max-ceiling", "app-tier-small", "app-tier-medium", "app-tier-large", "app-fb-provider", "app-fb-model"];
  for (const id of AI_FIELDS) $("#" + id).addEventListener("input", (e) => { e.target.dataset.touched = "1"; if (id === "app-provider" || id === "app-limit" || id.startsWith("app-tier") || id.startsWith("app-fb") || id === "app-model") drawAppSetup(); });
  for (const id of ["app-split-one", "app-split-many"]) $("#" + id).addEventListener("change", () => { $("#app-split-one").dataset.touched = $("#app-split-many").dataset.touched = "1"; drawAppSetup(); });
  $("#app-role-add").addEventListener("change", (e) => {
    const rid = e.target.value;
    if (!rid) return;
    ui.roleAi = { ...(ui.roleAi || {}), [rid]: { provider: $("#app-provider").value, model: "" } };
    ui.roleDirty = true;
    e.target.value = "";
    drawAppSetup();
  });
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
    patch.base_url = baseShown(patch.provider, ui.appCfg || {}) ? (v("app-base") || null) : null;
    if (patch.provider === "openai-compatible" && !patch.base_url) throw "Give the server's address, like https://your-server.example/v1.";
    if (v("app-max-tokens")) patch.max_tokens = Math.round(Number(v("app-max-tokens")));
    if (v("app-max-ceiling") && ui.appCfg && ui.appCfg.max_tokens_ceiling) patch.max_tokens_ceiling = Math.round(Number(v("app-max-ceiling")));
    const cfg = ui.appCfg || {};
    if (cfg.team_ai_supported) {
      const pk = picked();
      if (cfg.role_ai_supported) Object.assign(patch, { split_ai: pk.split_ai, team_ai: pk.team_ai, role_ai: pk.role_ai });
      else patch.team_ai = pk.split_ai ? pk.team_ai : {};      // an app before 2.0.0b47 has no switch: one AI = no picks
    }
    const prices = cfg.prices_known ? newPrices() : null;
    if (prices) patch.prices = { ...(cfg.prices_yours || {}), ...prices };
    ui.appCfg = { ...ui.appCfg, ...(await invoke("set_app_config", { patch })) };
    for (const id of AI_FIELDS) delete $("#" + id).dataset.touched;
    for (const [k] of TEAM_KINDS) { delete $(`#app-team-${k}`).dataset.touched; delete $(`#app-team-${k}-model`).dataset.touched; }
    delete $("#app-split-one").dataset.touched; delete $("#app-split-many").dataset.touched;
    ui.roleAi = null; ui.roleDirty = false;
    $("#app-price-rows").dataset.sig = "";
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
