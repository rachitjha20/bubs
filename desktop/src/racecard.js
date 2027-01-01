// Two AIs race on one request (Bubs app 2.0.0b59), shown under racer A's answer in the chat.
//
// The app does the race: each racer works in its own copy of the chat's folder, a checker picks the better
// result (Bubs' own checks first, then one AI comparison that doesn't know which AI made which), and only the
// pick is copied into the folder. This card shows both racers side by side, why the pick was made, and one
// button to use the other racer's work instead. The changes card below it shows what the copy changed.
//
// Pure functions: window.js loads the race through Rust and calls these to draw.

const STATUS = {
  racing: "The two AIs are racing", checking: "Checking both results", picked: "Pick made: choose whose work to keep",
  applied: "The pick is in your folder", "no-winner": "Neither racer finished", cancelled: "Race stopped",
  failed: "The race failed", interrupted: "The race was cut off when Bubs stopped",
};
const RUN = { ok: "finished", partial: "partly finished", failed: "failed", cancelled: "stopped", running: "working",
  waiting: "waiting its turn", starting: "starting", interrupted: "cut off" };
const BY = { facts: "Bubs' own checks decided", checker: "the checker decided, without knowing which AI made which",
  cost: "everything else was even, so the cheaper one" };

const money = (x) => (x == null ? "" : `$${Number(x).toFixed(3)}`);

/** One line for the card's top. */
export function raceHeadline(r) {
  if (!r) return "";
  return STATUS[r.status] || "Two AIs race";
}

/** Can this racer's work be copied in now? */
export function canUse(r, side) {
  const x = r && r[side];
  return !!(r && r.done && r.has_folder && x && x.copy_kept && r.applied !== side && ["ok", "partial"].includes(x.status));
}

function racerBox(r, side, esc) {
  const x = r[side];
  const who = [x.provider, x.model].filter(Boolean).join(" ") || "the main AI";
  const bits = [RUN[x.status] || x.status, x.cost_usd != null ? money(x.cost_usd) : "", `${x.files} file${x.files === 1 ? "" : "s"} changed`].filter(Boolean);
  const checks = [];
  if (x.browser_test) checks.push(x.browser_test.ok ? "browser test passed" : `browser test: ${x.browser_test.problems} problem${x.browser_test.problems === 1 ? "" : "s"}`);
  if (x.security_fixes_open) checks.push(`${x.security_fixes_open} security fix${x.security_fixes_open === 1 ? "" : "es"} open`);
  if (x.checker_score != null) checks.push(`checker ${x.checker_score}/10`);
  const tags = [r.winner === side ? "checker's pick" : "", r.applied === side ? "in your folder" : ""].filter(Boolean);
  return `<div class="race-side${r.winner === side ? " race-pick" : ""}">
    <div class="race-who"><b>Racer ${side.toUpperCase()}</b>${tags.map((t) => ` <span class="race-tag">${esc(t)}</span>`).join("")}</div>
    <div class="hint">${esc(who)}</div>
    <div>${esc(bits.join(" · "))}</div>
    ${checks.length ? `<div class="hint">${esc(checks.join(" · "))}</div>` : ""}
    ${(x.missing || []).length ? `<div class="hint">Missing: ${esc(x.missing.join("; "))}</div>` : ""}
    <div class="race-acts">${canUse(r, side) ? `<button type="button" class="btn" data-racepick="${esc(side)}" data-race="${esc(r.id)}">Use ${side.toUpperCase()}'s work</button>` : ""}</div>
  </div>`;
}

/** The whole card. st: {busy, note} for this race. */
export function raceCard(r, st, esc) {
  if (!r || !r.id) return "";
  st = st || {};
  const foot = !r.has_folder ? "This chat had no folder, so only the answers differ."
    : r.applied ? `Your folder has racer ${r.applied.toUpperCase()}'s work. "What this changed" below can undo it.`
    : r.done ? "Nothing is in your folder yet: pick whose work to keep."
    : "Each racer works in its own copy of the folder. Your files aren't touched until the pick.";
  return `<section class="race-card" data-racecard="${esc(r.id)}">
    <h4>${esc(raceHeadline(r))}</h4>
    ${r.why ? `<p>${esc(r.why)}${r.by && BY[r.by] ? ` <span class="hint">(${esc(BY[r.by])})</span>` : ""}</p>` : ""}
    ${r.ai_error ? `<p class="hint">The checker couldn't compare them, so Bubs' own checks decided.</p>` : ""}
    <div class="race-sides">${racerBox(r, "a", esc)}${racerBox(r, "b", esc)}</div>
    <p class="hint">${esc(foot)} Whole race: ${esc(money(r.cost_usd))} (the checker ${esc(money(r.checker_cost_usd))}).</p>
    <div class="race-acts">
      ${!r.done ? `<button type="button" class="btn quiet" data-racestop="${esc(r.id)}" ${st.busy ? "disabled" : ""}>Stop the race</button>` : ""}
      ${r.done && (r.a.copy_kept || r.b.copy_kept) ? `<button type="button" class="btn quiet" data-racedelete="${esc(r.id)}" ${st.busy ? "disabled" : ""}>Delete the racers' copies</button>` : ""}
    </div>
    ${st.note ? `<p class="hint" role="status">${esc(st.note)}</p>` : ""}
  </section>`;
}

/** What a pick did, in words. */
export function pickNote(p) {
  if (!p) return "";
  let t = `Copied ${p.copied} file${p.copied === 1 ? "" : "s"} into your folder.`;
  const s = p.skipped || [];
  if (s.length) t += ` Left ${s.length} alone, because you changed ${s.length === 1 ? "it" : "them"} during the race: ${s.slice(0, 3).map((x) => x.path).join(", ")}${s.length > 3 ? "…" : ""}.`;
  return t;
}
