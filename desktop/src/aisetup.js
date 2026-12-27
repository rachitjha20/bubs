// Setting the AI up: provider, model, spending limit, more options and the key. Shared by Pip's panel and
// the full window, which hold the same fields with the same ids. The key goes to Rust once, on Save, and
// is never shown again: the page only hears where a key comes from.
import { esc } from "./render.js";

export function aiSetup({ ui, $, invoke, redraw }) {
  let cfgBusy = false;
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
    $("#app-key-state").textContent = keyText(cur) + (cur && cur.needs_key ? ` It's kept in ${c.keys_file || "the app's keys file"}, which only you can read, and isn't shown again.` : "");
    $("#app-key").closest("label").hidden = !(cur && cur.needs_key);
    $("#btn-key-save").closest(".row-btns").hidden = !(cur && cur.needs_key);
    $("#app-note").textContent = ui.appNote;
    $("#app-note").classList.toggle("err", ui.appNoteErr);
  }
  const AI_FIELDS = ["app-provider", "app-model", "app-limit", "app-max-tokens", "app-max-ceiling", "app-tier-small", "app-tier-medium", "app-tier-large", "app-fb-provider", "app-fb-model"];
  for (const id of AI_FIELDS) $("#" + id).addEventListener("input", (e) => { e.target.dataset.touched = "1"; if (id === "app-provider") drawAppSetup(); });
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
    ui.appCfg = { ...ui.appCfg, ...(await invoke("set_app_config", { patch })) };
    for (const id of AI_FIELDS) delete $("#" + id).dataset.touched;
    return "Saved. New requests use it.";
  });
  $("#btn-key-save").onclick = () => appAction(async () => {
    const el = $("#app-key"), key = el.value;
    el.value = "";                                    // the key leaves the page now, and isn't kept here
    return await invoke("save_key", { provider: $("#app-provider").value, key });
  });
  $("#app-key").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#btn-key-save").click(); } });
  return { loadAppConfig, drawAppSetup };
}
