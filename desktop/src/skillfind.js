// Find more skills (Skills page): search published skills, read one before installing it, install it for this
// project or for all projects, and see, turn off or remove what is installed.
//
// The plain search is free (Bubs' own checked list and GitHub's public search, no AI). The AI search is off
// until the person turns it on, and it shows its cost first; it runs only after a second yes. Every found
// skill is untrusted text: the review shows its source, exact version, licence, Bubs' safety check and the
// whole text, and a skill that fails the check has no install button. Nothing is ever run.
//
// Pure functions for the drawing; findSkills() wires them to Rust (skill_find, skill_review, skill_install,
// skill_uninstall, skill_suggest, skill_find_ai_cost, skill_find_ai, skills_page, skill_pack, skill_off).
// The Bubs app's web page serves this same file (/vendor/skillfind.js) with an invoke() that calls its API.

import { mdHtml } from "./fileshelp.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => (n < 0.01 ? "under $0.01" : `$${n.toFixed(2)}`);

/** The line under the search box: what a search costs. */
export function costLine(ai, cost) {
  const free = `<span class="sf-free">Free</span><span>Searches GitHub and Bubs' own list. No AI, no key used.</span>`;
  if (cost && cost.usd == null) return `${free}<span class="sf-ai off" title="${esc(cost.why || "")}">AI search isn't available with your AI</span>`;
  const est = cost && cost.usd != null ? ` · about ${money(cost.usd)}, at most ${money(cost.at_most)}` : "";
  return `${free}<label class="sf-ai"><input type="checkbox" id="sf-ai"${ai ? " checked" : ""}> Ask AI too<b>${esc(est)}</b>, asked first</label>`;
}

/** A signal chip. kind: plain | known | warn | bad | ok. */
const sig = (s) => `<span class="sg ${esc(s.kind)}">${esc(s.text)}</span>`;

/** One search result. */
export function resultCard(r, selected) {
  const safety = r.safety === "pass" ? sig({ kind: "ok", text: "✓ No risky content" })
    : r.safety === "warn" ? sig({ kind: "warn", text: "! Read the warnings" })
    : r.safety === "fail" ? sig({ kind: "bad", text: "✕ Risky content found" }) : "";
  const key = `${r.repo}|${r.path || ""}`;
  const btn = r.installable === false
    ? `<button type="button" class="btn" disabled>Install</button><span class="why">Bubs found risky content</span>`
    : `<button type="button" class="btn primary" data-sf-open="${esc(key)}">Read and install</button><span class="why">Fits ${esc(r.score)} of 100</span>`;
  const from = r.path ? `${r.repo} · ${r.path}` : r.repo;
  return `<article class="sf-res${selected ? " on" : ""}" data-sf-key="${esc(key)}">
    <div class="sf-head"><b>${esc(r.name)}</b><small>${esc(from)}</small></div>
    <div class="sf-btn">${btn}</div>
    <p>${esc(r.about || "No description.")}</p>
    <div class="sf-sig">${(r.signals || []).map(sig).join("")}${safety}${r.source === "ai" ? sig({ kind: "plain", text: "Found by AI search" }) : ""}</div>
  </article>`;
}

/** The results list, or why there are none. */
export function resultsHtml(st) {
  if (st.searching) return `<p class="hint">Searching…</p>`;
  if (st.err) return `<p class="err">${esc(st.err)}</p>`;
  if (!st.results) return `<p class="hint">Type what you need, like “stripe payments”, “pdf forms” or “postgres”, and press Enter.</p>`;
  const sel = st.rev && `${st.rev.repo}|${st.rev.path || ""}`;
  const note = st.note ? `<p class="hint">${esc(st.note)}</p>` : "";
  if (!st.results.length) return `${note}<p class="hint">No skills found for “${esc(st.query)}”. Try other words${st.cost && st.cost.usd != null ? ", or ask AI too" : ""}.</p>`;
  return `${note}<h3 class="gt">${st.results.length} found · sorted by fit${st.paid ? " · AI search used" : ""}</h3>${st.results.map((r) => resultCard(r, sel === `${r.repo}|${r.path || ""}`)).join("")}`;
}

/** The check's lines, worst first. */
export function checkHtml(check) {
  const order = { fail: 0, warn: 1, info: 2 };
  const mark = { fail: "✕", warn: "!", info: "·" };
  const items = [...(check.items || [])].sort((a, b) => order[a.level] - order[b.level]);
  const head = check.verdict === "pass" ? `<li class="ok"><b>✓</b>Nothing risky found: it doesn't ask to run programs, send keys or hide things from you</li>` : "";
  return `<ul class="sf-chk">${head}${items.map((i) => `<li class="${esc(i.level)}"><b>${mark[i.level] || "·"}</b>${esc(i.says)}${i.where ? ` <small>(${esc(i.where)})</small>` : ""}</li>`).join("")}</ul>`;
}

/** The review panel on the right: everything the person reads before saying yes. */
export function reviewHtml(rev, project, busy, err) {
  if (!rev) return `<div class="sk-empty"><b>Pick a skill to read it before installing.</b><p>Bubs shows where it comes from, the exact version, its licence, what its safety check found and the whole text. Scripts are never copied or run.</p></div>`;
  if (rev.loading) return `<div class="sk-empty"><b>Reading ${esc(rev.repo)}…</b><p>Bubs is fetching the skill at its latest version and checking it.</p></div>`;
  const lic = rev.licence ? esc(rev.licence) : rev.own_terms ? `<b class="bad">Its own terms, not an open licence: read ${esc(rev.licence_file || "the licence file")}</b>` : `<b class="bad">No licence named</b>`;
  const files = Object.keys(rev.files || {});
  const text = Object.entries(rev.files || {}).map(([p, t]) => p.endsWith("SKILL.md") ? fenceFront(t) : `\n\n**${p}**\n\n${t}`).join("\n\n");
  const inst = rev.installed;
  const upd = inst && inst.sha !== rev.sha
    ? `<div class="sf-upd"><b>A newer version is out.</b> ${(rev.changes || []).map((c) => `${esc(c.path)}: ${esc(c.change)}`).join(", ") || "Same files."}${(rev.changes || []).filter((c) => c.diff).map((c) => `<pre class="sf-diff">${esc(c.diff)}</pre>`).join("")}</div>` : "";
  const acts = rev.installable === false
    ? `<p class="err">Bubs found risky content in this skill, so it can't be installed. You can still read it.</p>`
    : `<div class="sf-acts">${project ? `<button type="button" class="btn primary" data-sf-install="project">${inst ? "Use in this project" : "Install for this project"} (${esc(project.name)})</button>` : ""}
        <button type="button" class="btn${project ? "" : " primary"}" data-sf-install="all">${inst && inst.sha === rev.sha ? "Use in all my projects" : "Install for all my projects"}</button>
        <button type="button" class="btn quiet" data-sf-close>Not now</button></div>`;
  return `<div class="sk-read sf-review"><h3>${inst && inst.sha === rev.sha ? `${esc(rev.name)} is installed` : `${inst ? "Update" : "Install"} ${esc(rev.name)}?`}</h3>
    <p class="meta">Read it before it joins your team. Bubs never runs anything on install.</p>
    <dl class="sf-facts"><dt>From</dt><dd><b>github.com/${esc(rev.repo)}</b>${rev.path ? ` · ${esc(rev.path)}` : ""}</dd>
      <dt>Exact copy</dt><dd><code>${esc(String(rev.sha).slice(0, 7))}</code></dd>
      <dt>Licence</dt><dd>${lic}</dd>
      <dt>Signals</dt><dd>${(rev.signals || []).map((s) => esc(s.text)).join(" · ") || "None reported"}</dd>
      <dt>Size</dt><dd>About ${esc(Math.max(10, Math.round((rev.words || 0) / 10) * 10))} words in ${files.length} file${files.length === 1 ? "" : "s"}</dd></dl>
    ${upd}
    <h4>Bubs' safety check</h4>${checkHtml(rev.check || {})}
    <h4>The whole skill, word for word</h4><div class="ws-md sk-text sf-text">${mdHtml(text)}</div>
    <p class="sf-copy"><b>Bubs copies:</b> ${files.map(esc).join(", ")}. ${(rev.left_out || []).length ? `${rev.left_out.length} other file${rev.left_out.length === 1 ? "" : "s"} (scripts, programs, pictures) left out.` : "Nothing else."}</p>
    ${(rev.other_skills || []).length ? `<p class="hint">This repository has more skills: ${rev.other_skills.map((p) => `<button type="button" class="ws-link" data-sf-other="${esc(p)}">${esc(p)}</button>`).join(", ")}</p>` : ""}
    ${err ? `<p class="err">${esc(err)}</p>` : ""}${busy ? `<p class="hint">Installing…</p>` : acts}</div>`;
}

/** A skill's YAML block shown as it is (in a code block), not read as Markdown. */
export function fenceFront(t) {
  const m = /^\ufeff?---\s*\n([\s\S]*?)\n---\s*(\n|$)/.exec(String(t || ""));
  return m ? "```yaml\n" + m[1].replace(/```/g, "ˋˋˋ") + "\n```\n" + t.slice(m[0].length) : String(t || "");
}

/** The Installed tab. */
export function installedHtml(list, projects, armed) {
  if (!list || !list.length) return `<p class="hint">Nothing installed yet. Skills you install from Find more skills show here, and you can turn one off or remove it any time.</p>`;
  const name = (id) => (projects || []).find((p) => p.id === id)?.name || "a project";
  return list.map((k) => `<article class="sf-res${k.off ? " off" : ""}"><div class="sf-head"><b>${esc(k.title)}</b><small>${esc(k.repo)} · ${esc(String(k.sha || "").slice(0, 7))}</small></div>
    <div class="sf-btn"><button type="button" class="btn" data-sf-read="${esc(k.id)}">Read</button><button type="button" class="btn" data-sf-toggle="${esc(k.id)}">${k.off ? "Turn on" : "Turn off"}</button><button type="button" class="btn quiet" data-sf-remove="${esc(k.slug)}">${armed === k.slug ? "Remove it? Click again" : "Remove"}</button></div>
    <p>${esc(String(k.summary || "").length > 220 ? String(k.summary).slice(0, 217) + "…" : k.summary || "")}</p>
    <div class="sf-sig">${sig({ kind: "plain", text: k.scope === "all" ? "All my projects" : "For " + (k.scope || []).map(name).join(", ") })}${k.licence ? sig({ kind: "plain", text: k.licence }) : k.own_terms ? sig({ kind: "warn", text: "Its own terms" }) : ""}${k.used ? sig({ kind: "ok", text: "✓ Used in your last chat" }) : ""}${k.off ? sig({ kind: "warn", text: "Turned off" }) : ""}${(k.words || []).length ? sig({ kind: "plain", text: "Read when a request mentions " + k.words.slice(0, 4).join(", ") }) : ""}</div></article>`).join("");
}

/** The banner with skills that may help the latest request. */
export function suggestHtml(goal, list, pip) {
  if (!goal || !list || !list.length) return "";
  const short = goal.length > 70 ? goal.slice(0, 67) + "…" : goal;
  return `<div class="learned sf-sugg"><span>${pip || ""}</span><div><b>For “${esc(short)}”, ${list.length} skill${list.length === 1 ? "" : "s"} might help</b><small>Matched on your computer from your request's words. Nothing was sent anywhere.</small>
    <div class="sf-sig">${list.map((s) => `<button type="button" class="pk" data-sf-open="${esc(`${s.repo}|${s.path || ""}`)}">${esc(s.name)} <small>${esc((s.why || []).join(", "))}</small></button>`).join("")}</div></div></div>`;
}

export function findSkills({ invoke, $, project, projects, lastGoal, pip, onError }) {
  const st = { tab: "team", query: "", results: null, searching: false, err: "", note: "", ai: false, cost: null, paid: false,
    confirm: false, rev: null, busy: false, revErr: "", installed: null, armed: "", reading: null, sugg: null, suggFor: "" };

  async function loadCost() { if (st.cost) return; try { st.cost = await invoke("skill_find_ai_cost", {}); } catch (_) { st.cost = { usd: null, why: "" }; } }
  async function loadInstalled() {
    try { st.installed = (await invoke("skills_page", { runs: [] })).installed || []; } catch (e) { st.installed = st.installed || []; onError(String(e)); }
  }
  async function loadSuggest() {
    const g = (lastGoal && lastGoal()) || "";
    if (!g || g === st.suggFor) return;
    st.suggFor = g;
    try { st.sugg = (await invoke("skill_suggest", { goal: g, project: project()?.id || null })).suggestions || []; } catch (_) { st.sugg = []; }
  }
  async function show(tab) {
    st.tab = tab; draw();
    if (tab === "find") { await Promise.all([loadCost(), loadSuggest()]); draw(); setTimeout(() => $("#sf-q")?.focus(), 10); }
    if (tab === "installed") { await loadInstalled(); draw(); }
  }
  async function search(paid) {
    const q = ($("#sf-q")?.value || "").trim();
    if (q.length < 2) { st.err = "Type at least two letters."; st.results = null; return draw(); }
    if (st.ai && !paid) { st.query = q; st.confirm = true; return draw(); }
    st.query = q; st.searching = true; st.err = ""; st.note = ""; st.confirm = false; draw();
    try {
      const free = await invoke("skill_find", { q });
      let results = free.results || [];
      st.note = free.note || "";
      st.paid = false;
      if (paid) {
        const ai = await invoke("skill_find_ai", { q, yes: true });
        const seen = new Set(results.map((r) => `${r.repo}|${r.path || ""}`.toLowerCase()));
        results = results.concat((ai.results || []).filter((r) => !seen.has(`${r.repo}|${r.path || ""}`.toLowerCase())))
          .sort((a, b) => b.score - a.score);
        st.paid = true;
      }
      st.results = results;
    } catch (e) { st.err = String(e); st.results = null; }
    st.searching = false; draw();
  }
  async function open(key) {
    const [repo, path] = key.split("|");
    st.rev = { loading: true, repo }; st.revErr = ""; st.reading = null; draw();
    try { st.rev = await invoke("skill_review", { repo, path: path || "", q: ($("#sf-q")?.value || "").trim().slice(0, 200) }); } catch (e) { st.rev = null; st.revErr = ""; onError(String(e)); }
    draw();
  }
  async function install(scope) {
    const r = st.rev, p = project();
    st.busy = true; st.revErr = ""; draw();
    try {
      await invoke("skill_install", { repo: r.repo, path: r.path || "", sha: r.sha, scope, project: scope === "project" ? p?.id : null });
      st.busy = false;
      r.installed = { sha: r.sha };
      st.installed = null;
      st.rev = null;
      await show("installed");
      return;
    } catch (e) { st.revErr = String(e); }
    st.busy = false; draw();
  }

  function draw() {
    const box = $("#skills-view");
    if (!box || box.hidden) return;
    document.querySelectorAll("[data-sk-tab]").forEach((b) => b.classList.toggle("on", b.dataset.skTab === st.tab));
    const n = st.installed ? st.installed.length : null;
    const cnt = $("#sf-count"); if (cnt) cnt.textContent = n ? String(n) : "";
    $("#sk-team").hidden = st.tab !== "team";
    $("#sk-reader").hidden = st.tab !== "team";
    $("#sf-pane").hidden = st.tab === "team";
    $("#sf-reader").hidden = st.tab === "team";
    if (st.tab === "team") return;
    if (st.tab === "find") {
      $("#sf-find").hidden = false; $("#sf-inst").hidden = true;
      $("#sf-sugg").innerHTML = suggestHtml(st.suggFor, st.sugg, pip);
      $("#sf-cost").innerHTML = costLine(st.ai, st.cost);
      $("#sf-confirm").innerHTML = st.confirm && st.cost && st.cost.usd != null
        ? `<div class="sf-confirm"><b>Run an AI search for “${esc(st.query)}”?</b> It uses your ${esc(st.cost.provider)} key (${esc(st.cost.model || "your model")}) and costs about ${money(st.cost.usd)}, at most ${money(st.cost.at_most)}. The free search runs too.
           <span class="sf-acts"><button type="button" class="btn primary" data-sf-paid>Yes, search with AI</button><button type="button" class="btn" data-sf-freeonly>Free search only</button></span></div>` : "";
      $("#sf-results").innerHTML = resultsHtml(st);
      $("#sf-reader").innerHTML = st.reading ? readHtml(st.reading) : reviewHtml(st.rev, project(), st.busy, st.revErr);
    } else {
      $("#sf-find").hidden = true; $("#sf-inst").hidden = false;
      $("#sf-inst").innerHTML = st.installed ? installedHtml(st.installed, projects ? projects() : [], st.armed) : `<p class="hint">Reading what's installed…</p>`;
      $("#sf-reader").innerHTML = st.reading ? readHtml(st.reading) : `<div class="sk-empty"><b>Installed skills</b><p>Each one is read by the team only when a request mentions one of its words, and only in the projects you installed it for. Turn one off to stop it without removing it.</p></div>`;
    }
  }
  function readHtml(p) {
    return `<div class="sk-read"><h3>${esc(p.title)} <small>installed</small></h3><p class="meta">${esc(p.credit || "")}</p>
      <div class="ws-md sk-text">${mdHtml(p.text || "")}</div></div>`;
  }

  document.addEventListener("click", async (e) => {
    const tab = e.target.closest("[data-sk-tab]");
    if (tab && tab.closest("#skills-view")) { show(tab.dataset.skTab); return; }
    if (!e.target.closest("#sf-pane, #sf-reader")) return;
    const o = e.target.closest("[data-sf-open]");
    if (o) { open(o.dataset.sfOpen); return; }
    if (e.target.closest("[data-sf-paid]")) { search(true); return; }
    if (e.target.closest("[data-sf-freeonly]")) { st.ai = false; st.confirm = false; search(false); return; }
    const ins = e.target.closest("[data-sf-install]");
    if (ins && st.rev) { install(ins.dataset.sfInstall); return; }
    if (e.target.closest("[data-sf-close]")) { st.rev = null; draw(); return; }
    const other = e.target.closest("[data-sf-other]");
    if (other && st.rev) { open(`${st.rev.repo}|${other.dataset.sfOther}`); return; }
    const rd = e.target.closest("[data-sf-read]");
    if (rd) { try { st.reading = await invoke("skill_pack", { id: rd.dataset.sfRead }); } catch (err) { onError(String(err)); } draw(); return; }
    const tg = e.target.closest("[data-sf-toggle]");
    if (tg) {
      const k = (st.installed || []).find((x) => x.id === tg.dataset.sfToggle);
      try { await invoke("skill_off", { id: k.id, off: !k.off }); } catch (err) { onError(String(err)); }
      await loadInstalled(); draw(); return;
    }
    const rm = e.target.closest("[data-sf-remove]");
    if (rm) {
      if (st.armed !== rm.dataset.sfRemove) { st.armed = rm.dataset.sfRemove; draw(); setTimeout(() => { st.armed = ""; draw(); }, 4000); return; }
      try { await invoke("skill_uninstall", { slug: rm.dataset.sfRemove, project: null }); } catch (err) { onError(String(err)); }
      st.armed = ""; st.reading = null; await loadInstalled(); draw();
    }
  });
  document.addEventListener("change", (e) => { if (e.target.id === "sf-ai") { st.ai = e.target.checked; st.confirm = false; draw(); } });
  document.addEventListener("keydown", (e) => { if (e.target.id === "sf-q" && e.key === "Enter") { e.preventDefault(); search(false); } });

  return { show, draw, state: st };
}
