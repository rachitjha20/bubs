// Which technology a build uses (app 2.0.0b33). Before the team starts a build, the app may ask once:
// three choices with one recommended, "You choose", or "Something else" (typed). The answer goes back with
// the same request, and in a project it is kept, so the question doesn't come back. When Bubs has no skill
// for the choice, a switch offers to read the official docs on the web first; what it learns waits for
// a "Keep" before later requests use it.
//
// The same card asks the look (app 2.0.0b35): its own look (recommended), Material, Apple style or Astryx.
// A request that already names a look comes with that one preselected.
//
// And where the app keeps its data (app 2.0.0b46): SQLite (recommended, nothing to install) or PostgreSQL, and
// no cache or Redis (optional: the app must work without it). Each says whether Bubs can test it on this
// computer. Not shown for a stack with no server (React only, plain HTML).
//
// Pure functions: the page keeps the state (window.js, app.js) and calls these to draw and to answer.

/** The looks, for a project's settings (the card gets them from the app). */
export const STYLES = [
  { id: "custom", label: "Its own look" },
  { id: "material", label: "Material (Google)" },
  { id: "apple", label: "Apple style" },
  { id: "astryx", label: "Astryx (Meta)" },
];

/** The look shown picked at first: the recommended one. */
export function firstStyle(q) {
  const r = (q.styles || []).find((s) => s.recommended) || (q.styles || [])[0];
  return r ? r.id : null;
}

/** The database and cache shown picked at first: the recommended ones. */
export function firstData(q) {
  const d = q.data || {};
  const rec = (l) => { const r = (l || []).find((o) => o.recommended) || (l || [])[0]; return r ? r.id : null; };
  return { db: rec(d.databases), cache: rec(d.caches) };
}

/** Whether the data question applies to the current pick. */
export function dataOffered(q, pick) {
  const d = q.data;
  return !!(d && (d.databases || []).length && pick && !(d.no_data_for || []).includes(pick));
}

/** The answer to send for a picked option. */
export function answerFor(q, pick, state = {}) {
  if (q.kind === "learn") {
    return { ...(q.answer || { choice: "other", text: (q.tech && q.tech.label) || "" }), learn: pick === "learn" };
  }
  const opt = [...(q.options || []), ...(q.more || [])].find((o) => o.id === pick);
  const out = pick === "other" ? { choice: "other", text: (state.text || "").trim() } : { choice: pick };
  // Learning is on by default when Bubs has no skill for the pick and can read the web; the switch turns it off.
  const offered = pick === "other" ? q.can_learn : !!(opt && opt.learn);
  out.learn = offered && state.learn !== false;
  const style = state.style || firstStyle(q);
  if (style) out.style = style;
  if (dataOffered(q, pick)) {
    const f = firstData(q);
    const db = state.db || f.db, cache = state.cache || f.cache;
    if (db) out.db = db;
    if (cache) out.cache = cache;
  }
  if (state.project) out.remember = state.remember !== false;
  return out;
}

/** Whether the "read the docs first" switch shows for the current pick. */
export function learnOffered(q, pick) {
  if (!q.can_learn) return false;
  if (pick === "other") return true;
  const opt = [...(q.options || []), ...(q.more || [])].find((o) => o.id === pick);
  return !!(opt && opt.learn);
}

/** The card, as HTML. state: {pick, text, learn, remember, more, busy, project}. */
export function techCard(q, state, esc) {
  const busy = state.busy ? "disabled" : "";
  if (q.kind === "learn") {
    return `<div class="tq" data-tq="1"><div class="tq-head"><b>${esc(q.question)}</b></div>
      <p class="tq-note">${esc(q.learn_note)}</p>
      <div class="acts"><button type="button" class="btn primary" data-tech="learn" ${busy}>Read the docs first</button>
      <button type="button" class="btn" data-tech="skip" ${busy}>Go without</button></div></div>`;
  }
  const row = (o) => `<button type="button" class="tq-opt${o.recommended ? " rec" : ""}${state.pick === o.id ? " on" : ""}" data-tech-pick="${esc(o.id)}" ${busy}>
      <b>${esc(o.label)}</b>${o.recommended ? `<span class="tq-tag">Recommended</span>` : ""}
      <small>${esc(o.why)}</small></button>`;
  const opts = (q.options || []).map(row).join("");
  const more = state.more ? (q.more || []).map(row).join("") : "";
  const auto = `<button type="button" class="tq-opt${state.pick === "auto" ? " on" : ""}" data-tech-pick="auto" ${busy}><b>You choose</b><small>The architect picks one, and every role sticks to it.</small></button>`;
  const other = `<button type="button" class="tq-opt${state.pick === "other" ? " on" : ""}" data-tech-pick="other" ${busy}><b>Something else</b><small>Type it.</small></button>`;
  const typed = state.pick === "other" ? `<input class="tq-text" id="tq-text" maxlength="120" placeholder="For example SvelteKit + SQLite" value="${esc(state.text || "")}" aria-label="The technology to use">` : "";
  const learn = learnOffered(q, state.pick)
    ? `<label class="tq-switch"><input type="checkbox" data-tech-learn="1" ${state.learn !== false ? "checked" : ""} ${busy}> Read its official docs on the web first and keep them as a skill <small>${esc(q.learn_note)}</small></label>`
    : (!q.can_learn && state.pick && state.pick !== "auto" ? `<p class="tq-note">${esc(q.learn_note)}</p>` : "");
  const remember = state.project ? `<label class="tq-switch"><input type="checkbox" data-tech-remember="1" ${state.remember !== false ? "checked" : ""} ${busy}> ${esc(q.remember || "Use this for every build in this project")} <small>You can change it in the project's settings.</small></label>` : "";
  const curStyle = state.style || firstStyle(q);
  const looks = (q.styles || []).length ? `<div class="tq-head tq-sub"><b>${esc(q.style_question || "And which look?")}</b></div>
    <div class="tq-opts tq-looks">${q.styles.map((s) => `<button type="button" class="tq-opt${s.recommended ? " rec" : ""}${curStyle === s.id ? " on" : ""}" data-tech-style="${esc(s.id)}" aria-pressed="${curStyle === s.id}" ${busy}>
      <b>${esc(s.label)}</b>${s.recommended ? `<span class="tq-tag">Recommended</span>` : ""}<small>${esc(s.why)}</small></button>`).join("")}</div>` : "";
  const fd = firstData(q), curDb = state.db || fd.db, curCache = state.cache || fd.cache;
  const dataRow = (o, cur, attr) => `<button type="button" class="tq-opt${o.recommended ? " rec" : ""}${cur === o.id ? " on" : ""}" ${attr}="${esc(o.id)}" aria-pressed="${cur === o.id}" ${busy}>
      <b>${esc(o.label)}</b>${o.recommended ? `<span class="tq-tag">Recommended</span>` : ""}<small>${esc(o.why)}</small>${o.test_note && cur === o.id ? `<small class="tq-test">${esc(o.test_note)}</small>` : ""}</button>`;
  const data = dataOffered(q, state.pick) ? `<div class="tq-head tq-sub"><b>${esc(q.data.question || "Where does it keep its data?")}</b></div>
    <div class="tq-opts tq-data">${q.data.databases.map((o) => dataRow(o, curDb, "data-tech-db")).join("")}</div>
    <div class="tq-opts tq-data">${(q.data.caches || []).map((o) => dataRow(o, curCache, "data-tech-cache")).join("")}</div>` : "";
  const ready = state.pick && (state.pick !== "other" || (state.text || "").trim());
  return `<div class="tq" data-tq="1"><div class="tq-head"><b>${esc(q.question)}</b><span>Nothing has started yet, and asking costs nothing.</span></div>
    <div class="tq-opts">${opts}${more}${auto}${other}</div>
    ${!state.more && (q.more || []).length ? `<button type="button" class="linkish" data-tech-more="1">More choices</button>` : ""}
    ${typed}${data}${looks}${learn}${remember}
    <div class="acts"><button type="button" class="btn primary" data-tech="go" ${ready && !state.busy ? "" : "disabled"}>Start with this</button>
    <button type="button" class="btn quiet" data-tech="cancel" ${busy}>Cancel</button></div></div>`;
}

/** The first pick shown: the recommended option. */
export function firstPick(q) {
  const r = (q.options || []).find((o) => o.recommended) || (q.options || [])[0];
  return r ? r.id : "auto";
}
