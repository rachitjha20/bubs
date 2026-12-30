// The Skills page (Bubs app 2.0.0b42, Desktop 0.18.0): what each teammate knows, when it is read, and your
// own skills.
//
// Every teammate has a core skill (always sent with its tasks), topic skills that are sent only when a
// request names one of their words (React, Laravel, PostgreSQL...), skills Bubs learned from the web (kept
// only once you say so), and skills you write yourself. A topic skill or one of yours can be turned off.
// The page also says which skills your last chat really sent, from what the Bubs app recorded per task.
//
// Pure functions for the drawing; skillsPage() wires it to Rust (skills_page, skill_pack, skill_off,
// own_skill_save, own_skill_delete, keep_skill). The Bubs app's web page serves this same file
// (/vendor/skillsview.js) and passes an invoke() that calls its API instead.

import { mdHtml } from "./fileshelp.js";

export const TEAMS = [
  ["engineering", "Build"], ["product", "Product and design"], ["growth", "Growth"], ["strategy", "Strategy"],
  ["operations", "Operations"], ["core", "Checking and core"], ["custom", "Your own teammates"],
];
const TEAM_NAME = Object.fromEntries(TEAMS);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Roles that match the search and filter. A search matches a name, what the role does, a skill's title or one
 *  of its words ("react" finds Dev's Web skill). filter: "all", a team id, "mine" (has your own skill), "used". */
export function filterRoles(roles, query, filter) {
  const q = String(query || "").trim().toLowerCase();
  return (roles || []).filter((r) => {
    if (filter === "mine" && !r.packs.some((p) => p.kind === "own")) return false;
    if (filter === "used" && !(r.used || []).length) return false;
    if (filter && !["all", "mine", "used"].includes(filter) && r.team !== filter) return false;
    if (!q) return true;
    const hay = [r.name, r.id, r.does, ...r.packs.flatMap((p) => [p.title, ...(p.words || [])])].join(" ").toLowerCase();
    return q.split(/\s+/).every((w) => hay.includes(w));
  });
}

/** Counts for the filter chips. */
export function chipCounts(roles) {
  const c = { all: roles.length, mine: 0, used: 0 };
  for (const r of roles) {
    c[r.team] = (c[r.team] || 0) + 1;
    if (r.packs.some((p) => p.kind === "own")) c.mine++;
    if ((r.used || []).length) c.used++;
  }
  return c;
}

/** A pack's chip on a role card: its title and the first few words that load it. */
export function packChip(p, used, selected) {
  const words = p.kind === "topic" && p.words.length ? `<small>${esc(p.words.slice(0, 3).join(", "))}${p.words.length > 3 ? "…" : ""}</small>` : "";
  const cls = ["pk", p.kind, p.off ? "off" : "", used ? "used" : "", selected ? "on" : ""].filter(Boolean).join(" ");
  return `<button type="button" class="${cls}" data-pack="${esc(p.id)}" title="${esc(p.off ? "Turned off. Click to read it." : "Click to read it.")}">${used ? `<i aria-label="used in your last chat">✓</i>` : ""}${esc(p.title)}${words}</button>`;
}

/** One role's card. */
export function roleCard(r, avatar, sel) {
  const used = new Set(r.used || []);
  return `<article class="rc${sel && sel.role === r.id ? " on" : ""}" data-role="${esc(r.id)}">
    <header><span class="rc-av">${avatar}</span><b>${esc(r.name)}</b><small>${esc(roleWord(r))}</small>${used.size ? `<span class="rc-used">Used in your last chat</span>` : ""}</header>
    <p>${esc(r.does)}</p>
    <div class="packs">${r.packs.map((p) => packChip(p, used.has(p.id), sel && sel.pack === p.id)).join("")}<button type="button" class="pk add" data-own-new="${esc(r.id)}">+ Mine</button></div>
  </article>`;
}

function roleWord(r) {
  return r.id.split("-").map((w, i) => (i ? w : w[0].toUpperCase() + w.slice(1))).join(" ").replace("Db ", "Database ").replace("Qa ", "QA ");
}

/** The reader on the right: one pack in plain words, the words that load it, whether the last chat used it. */
export function readerHtml(pack, role, used, busy) {
  if (!pack) {
    return `<div class="sk-empty"><b>Pick a skill to read it.</b><p>Each teammate always reads its core skill. A topic skill is read only when a request mentions one of its words, so it costs nothing the rest of the time.</p></div>`;
  }
  const who = role ? role.name : "";
  const head = pack.kind === "core" ? `${esc(who)}'s core skill` : pack.kind === "own" ? `${esc(pack.title)} <small>yours, for ${esc(who)}</small>` : `${esc(who)}'s ${esc(pack.title)} skill`;
  const loads = pack.kind === "core" ? `<p><b>${esc(who)} reads this with every task.</b></p>`
    : pack.words && pack.words.length ? `<p><b>${esc(who)} reads this when a request mentions</b></p><div class="packs">${pack.words.map((w) => `<span class="pk word">${esc(w)}</span>`).join("")}</div>`
    : `<p><b>${esc(who)} reads this with every task.</b> Add a line like “Load words: stripe, payments.” to send it only when a request names one of them.</p>`;
  const usedLine = used ? `<p class="sk-used">✓ Sent with your last chat</p>` : "";
  const words = Math.max(1, Math.round(String(pack.text || "").split(/\s+/).length / 10) * 10);
  const acts = pack.kind === "core" ? ""
    : `<div class="sk-acts">${pack.kind === "own" ? `<button type="button" class="btn" data-own-edit="${esc(pack.id)}">Edit</button><button type="button" class="btn quiet" data-own-del="${esc(pack.id)}">${busy === "del" ? "Delete it? Click again" : "Delete"}</button>` : ""}
      <button type="button" class="btn" data-pack-off="${esc(pack.id)}">${pack.off ? "Turn on again" : "Turn off for me"}</button></div>`;
  return `<div class="sk-read"><h3>${head}</h3><p class="meta">About ${words} words${pack.off ? " · <b>turned off</b>" : ""}</p>
    <div class="loads">${loads}${usedLine}</div>${acts}
    <div class="ws-md sk-text">${mdHtml(stripLoad(pack.text || ""))}</div>
    ${pack.credit ? `<p class="src">${esc(pack.credit)}</p>` : ""}</div>`;
}

/** The "Load words" sentence is for Bubs; the reader shows it as chips instead. */
export function stripLoad(text) {
  return String(text).replace(/\s*Load words:[^.]*\.\s*/, " ").replace(/ \n/g, "\n");
}

/** The form for a skill of your own (new, or editing one). */
export function ownForm(role, draft, err) {
  return `<form class="sk-form" id="sk-form" autocomplete="off"><h3>${draft.slug ? "Edit your skill" : `A skill of your own for ${esc(role.name)}`}</h3>
    <label>Name<input id="sk-title" maxlength="80" value="${esc(draft.title)}" placeholder="House rules"></label>
    <label>What ${esc(role.name)} should know or do<textarea id="sk-text" rows="10" maxlength="3900" placeholder="Use tabs, not spaces.&#10;Every page has a footer with our phone number.&#10;&#10;Optional, so it is read only when it matters:&#10;Load words: invoice, billing.">${esc(draft.text)}</textarea></label>
    <p class="hint">Sent with ${esc(role.name)}'s tasks, after Bubs' safety rules (which still win). Up to 4000 characters. Kept on this computer in the Bubs folder.</p>
    ${err ? `<p class="err">${esc(err)}</p>` : ""}
    <div class="sk-acts"><button type="submit" class="btn primary">Save</button><button type="button" class="btn quiet" data-own-cancel>Cancel</button></div></form>`;
}

/** The card for skills Bubs learned from the web and is waiting on. */
export function learnedHtml(list, pip) {
  const waiting = (list || []).filter((k) => k.status === "pending");
  const kept = (list || []).filter((k) => k.status === "kept");
  let html = waiting.map((k) => `<div class="learned"><span>${pip}</span><div><b>Keep the ${esc(k.label)} skill?</b><small>Pip read ${k.sources.length} official page${k.sources.length === 1 ? "" : "s"} for this. The team uses it again only if you keep it.</small></div>
    <span class="acts"><button type="button" class="btn" data-learned-read="${esc(k.id)}">Read</button><button type="button" class="btn quiet" data-skill-drop="${esc(k.id)}">Remove</button><button type="button" class="btn primary" data-skill-keep="${esc(k.id)}">Keep it</button></span></div>`).join("");
  if (kept.length) html += `<p class="sk-kept">Learned from the web and kept: ${kept.map((k) => `<button type="button" class="ws-link" data-learned-read="${esc(k.id)}">${esc(k.label)}</button>`).join(", ")}</p>`;
  return html;
}

export function skillsPage({ invoke, $, avatar, pip, chatRuns, onError }) {
  const st = { data: null, q: "", filter: "all", sel: null, pack: null, own: null, ownErr: "", delArmed: 0, learned: null, loading: false };
  const role = (id) => st.data && st.data.roles.find((r) => r.id === id);

  async function load() {
    st.loading = true; draw();
    try { st.data = await invoke("skills_page", { runs: chatRuns() }); } catch (e) { st.data = st.data || { roles: [], learned: [] }; onError(String(e)); }
    st.loading = false;
    if (st.sel) { const p = role(st.sel.role) && role(st.sel.role).packs.find((x) => x.id === st.sel.pack); if (!p) { st.sel = null; st.pack = null; } else if (st.pack) st.pack.off = p.off; }
    draw();
  }
  async function read(roleId, packId) {
    st.own = null; st.learned = null; st.delArmed = 0;
    st.sel = { role: roleId, pack: packId };
    draw();
    try {
      const p = await invoke("skill_pack", { id: packId });
      const meta = role(roleId).packs.find((x) => x.id === packId) || {};
      st.pack = { ...p, off: !!meta.off, slug: meta.slug };
    } catch (e) { st.pack = null; onError(String(e)); }
    draw();
  }
  function draw() {
    const box = $("#skills-view");
    if (!box || box.hidden) return;
    const d = st.data;
    $("#sk-learned").innerHTML = d ? learnedHtml(d.learned, pip) : "";
    const counts = d ? chipCounts(d.roles) : { all: 0 };
    const chips = [["all", "All"], ...TEAMS.filter(([id]) => counts[id]), ["mine", "Mine"], ["used", "Used last chat"]]
      .filter(([id]) => id === "all" || counts[id])
      .map(([id, name]) => `<button type="button" class="chip${st.filter === id ? " on" : ""}" data-sk-filter="${id}">${esc(name)} <small>${counts[id] || 0}</small></button>`).join("");
    $("#sk-chips").innerHTML = chips;
    let list = "";
    if (!d) list = `<p class="hint">${st.loading ? "Reading the team's skills…" : ""}</p>`;
    else {
      const shown = filterRoles(d.roles, st.q, st.filter);
      const groups = TEAMS.map(([id, name]) => [name, shown.filter((r) => r.team === id)]).concat([["Other", shown.filter((r) => !TEAM_NAME[r.team])]]);
      list = groups.filter(([, rs]) => rs.length).map(([name, rs]) => `<h3 class="gt">${esc(name)}</h3><div class="cards">${rs.map((r) => roleCard(r, avatar(r), st.sel)).join("")}</div>`).join("")
        || `<p class="hint">No teammate or skill matches “${esc(st.q)}”.</p>`;
    }
    const cards = $("#sk-cards");
    if (cards.dataset.html !== list) { cards.innerHTML = list; cards.dataset.html = list; }
    let right;
    if (st.own) right = ownForm(role(st.own.role), st.own, st.ownErr);
    else if (st.learned) right = `<div class="sk-read"><h3>${esc(st.learned.label)} <small>learned from the web</small></h3><p class="meta">${st.learned.status === "kept" ? "Kept" : "Waiting for you"}</p>
      <div class="ws-md sk-text">${mdHtml(st.learned.body || "")}</div>${st.learned.sources.length ? `<p class="src">Read from: ${st.learned.sources.map(esc).join(", ")}</p>` : ""}
      <div class="sk-acts">${st.learned.status === "kept" ? "" : `<button type="button" class="btn primary" data-skill-keep="${esc(st.learned.id)}">Keep it</button>`}<button type="button" class="btn quiet" data-skill-drop="${esc(st.learned.id)}">Remove</button></div></div>`;
    else right = readerHtml(st.pack, st.sel && role(st.sel.role), st.sel && (role(st.sel.role)?.used || []).includes(st.sel.pack), st.delArmed && Date.now() - st.delArmed < 4000 ? "del" : "");
    $("#sk-reader").innerHTML = right;
  }
  async function saveOwn() {
    const o = st.own, title = $("#sk-title").value.trim(), text = $("#sk-text").value;
    try {
      const r = await invoke("own_skill_save", { role: o.role, title, text, slug: o.slug || null });
      st.own = null; st.ownErr = "";
      await load();
      read(o.role, r.id);
    } catch (e) { st.ownErr = String(e); draw(); }
  }

  document.addEventListener("click", async (e) => {
    if (!e.target.closest("#skills-view")) return;
    const f = e.target.closest("[data-sk-filter]");
    if (f) { st.filter = f.dataset.skFilter; draw(); return; }
    const pk = e.target.closest("[data-pack]");
    if (pk) { read(pk.closest("[data-role]").dataset.role, pk.dataset.pack); return; }
    const nw = e.target.closest("[data-own-new]");
    if (nw) { st.sel = null; st.pack = null; st.learned = null; st.own = { role: nw.dataset.ownNew, title: "", text: "" }; st.ownErr = ""; draw(); setTimeout(() => $("#sk-title")?.focus(), 10); return; }
    if (e.target.closest("[data-own-cancel]")) { st.own = null; draw(); return; }
    const ed = e.target.closest("[data-own-edit]");
    if (ed && st.pack) { st.own = { role: st.sel.role, title: st.pack.title, text: stripTitle(st.pack.text, st.pack.title), slug: st.pack.slug }; draw(); return; }
    const del = e.target.closest("[data-own-del]");
    if (del && st.pack) {
      if (!st.delArmed || Date.now() - st.delArmed > 4000) { st.delArmed = Date.now(); draw(); return; }
      try { await invoke("own_skill_delete", { role: st.sel.role, slug: st.pack.slug }); st.sel = null; st.pack = null; st.delArmed = 0; } catch (err) { onError(String(err)); }
      load(); return;
    }
    const off = e.target.closest("[data-pack-off]");
    if (off && st.pack) {
      try { await invoke("skill_off", { id: st.pack.id, off: !st.pack.off }); st.pack.off = !st.pack.off; } catch (err) { onError(String(err)); }
      load(); return;
    }
    const lr = e.target.closest("[data-learned-read]");
    if (lr) { st.sel = null; st.pack = null; st.own = null; try { st.learned = await invoke("learned_skill", { id: lr.dataset.learnedRead }); } catch (err) { onError(String(err)); } draw(); return; }
    const keep = e.target.closest("[data-skill-keep]"), drop = e.target.closest("[data-skill-drop]");
    if (keep || drop) {
      try { await invoke("keep_skill", { id: (keep || drop).dataset[keep ? "skillKeep" : "skillDrop"], keep: !!keep }); } catch (err) { onError(String(err)); }
      st.learned = null; load();
    }
  });
  document.addEventListener("submit", (e) => { if (e.target.id === "sk-form") { e.preventDefault(); saveOwn(); } });
  document.addEventListener("input", (e) => { if (e.target.id === "sk-q") { st.q = e.target.value; draw(); } });

  return { load, draw };
}

function stripTitle(text, title) {
  return String(text || "").replace(new RegExp("^#\\s*" + title.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\s*\\n+"), "").trim();
}
