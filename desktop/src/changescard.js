// What this request changed, and undo (Bubs app 2.0.0b40), under a run's final answer.
//
// The Bubs app keeps what each request's own file saves changed in its folder. This card lists those files
// (new, changed, deleted, with the lines added and removed), opens one to show each line that changed, and
// has one button that puts them all back as they were. The app puts a file back only if it is still exactly
// as the request left it: a file you (or a later request) changed since is named and left alone, unless you
// pick "Undo anyway" for it. An undo can be redone.
//
// Pure functions: window.js loads the record through Rust and calls these to draw.

const WORD = { added: "new", changed: "changed", deleted: "deleted" };

/** One line on what the request changed, or what an undo left. */
export function changesHeadline(c) {
  if (!c) return "";
  const files = c.files || [];
  if (c.state === "undone") return "Undone: the files are back as they were before this request.";
  if (c.state === "partly-undone") {
    const back = files.filter((f) => f.undone).length;
    return `Partly undone: ${back} of ${files.length} file${files.length === 1 ? " is" : "s are"} back as they were.`;
  }
  if (!files.length) return "Bubs' own saves didn't change any file.";
  const n = c.counts || {};
  const parts = [n.added && `${n.added} new`, n.changed && `${n.changed} changed`, n.deleted && `${n.deleted} deleted`].filter(Boolean).join(", ");
  return `This request changed ${files.length} file${files.length === 1 ? "" : "s"}${parts ? `: ${parts}` : ""}.`;
}

/** The diff as lines with a kind each: add, del, hunk or same. The two header lines are left out. */
export function diffLines(text) {
  return String(text || "").split("\n").filter((l, i) => !(i < 2 && (l.startsWith("--- ") || l.startsWith("+++ "))))
    .map((l) => ({ kind: l.startsWith("@@") ? "hunk" : l[0] === "+" ? "add" : l[0] === "-" ? "del" : "same", text: l }));
}

/** What an undo did, in words. */
export function undoNote(r, redo) {
  if (!r) return "";
  const s = (r.skipped || []).length;
  let t = `${redo ? "Brought back" : "Put back"} ${r.files} file${r.files === 1 ? "" : "s"}.`;
  if (s) t += ` Left ${s} alone: ${(r.skipped || []).slice(0, 3).map((x) => `${x.path} (${x.why})`).join("; ")}${s > 3 ? "…" : ""}.`;
  return t;
}

/**
 * The card. c: the change view from the run_changes command (null: no card). diffs: path -> {loading,
 * text, diff, note, cut} for the files opened. open: Set of paths shown open. st: { busy, note, error }.
 * esc: the page's escaper.
 */
export function changesCard(rid, c, diffs, open, st, esc) {
  if (!c || c.running) return "";
  const files = c.files || [], other = c.other || [];
  if (!files.length && !other.length) return "";
  st = st || {};
  let html = `<div class="ch-card" data-chrun="${esc(rid)}"><p class="ch-head">What this changed</p><p class="muted ch-sum">${esc(changesHeadline(c))}</p>`;
  if (files.length) {
    html += `<ul class="ch-files">${files.map((f) => {
      const isOpen = open && open.has(f.path), d = diffs && diffs[f.path];
      const nums = f.text && (f.added_lines || f.removed_lines) ? `<span class="ch-n"><span class="ch-plus">+${f.added_lines}</span> <span class="ch-minus">−${f.removed_lines}</span></span>` : "";
      const state = f.undone ? `<span class="muted">put back</span>` : f.now === "changed-since" ? `<span class="muted">changed since</span>` : "";
      let body = "";
      if (isOpen) {
        if (!d || d.loading) body = `<p class="muted ch-wait">Loading…</p>`;
        else if (d.error) body = `<p class="ch-err">${esc(d.error)}</p>`;
        else if (!d.text) body = `<p class="muted">${esc(d.note || "Nothing to show line by line.")}</p>`;
        else body = `<div class="ch-diff" role="region" aria-label="Changes to ${esc(f.path)}">${diffLines(d.diff).map((l) => `<span class="ch-${l.kind}">${esc(l.text) || " "}</span>`).join("")}</div>${d.cut ? `<p class="muted">Long change: only the start is shown.</p>` : ""}`;
        if (!f.undone && f.now === "changed-since") {
          body += `<div class="ch-since"><span class="muted">Changed after this request, by you or a later one, so Undo leaves it alone.</span> <button type="button" class="btn" data-undofile="${esc(f.path)}" data-chrun="${esc(rid)}" ${st.busy ? "disabled" : ""}>Undo anyway</button></div>`;
        }
      }
      return `<li><button type="button" class="ch-row" data-chfile="${esc(f.path)}" data-chrun="${esc(rid)}" aria-expanded="${isOpen ? "true" : "false"}"><span class="ch-tag ch-${esc(f.change)}">${WORD[f.change] || esc(f.change)}</span><span class="ch-path${f.undone ? " ch-undone" : ""}">${esc(f.path)}</span>${nums}${state}${f.by ? `<span class="muted">by ${esc(f.by.replace(/[-_]+/g, " "))}</span>` : ""}</button>${body}</li>`;
    }).join("")}${c.more_files ? `<li class="muted">and ${c.more_files} more</li>` : ""}</ul>`;
  }
  if (other.length) {
    html += `<details class="bt-more"><summary>${other.length} more file${other.length === 1 ? "" : "s"} changed while it ran, not by Bubs' own saves</summary><p class="muted">A command the team ran, or you. Undo leaves these alone.</p><ul class="bt-list">${other.slice(0, 30).map((f) => `<li><span class="ch-path">${esc(f.path)}</span> <span class="muted">${WORD[f.change] || esc(f.change)}</span></li>`).join("")}${other.length > 30 ? `<li class="muted">and ${other.length - 30} more</li>` : ""}</ul></details>`;
  }
  const can = c.can_undo || 0, since = c.changed_since || 0;
  if (can || c.redo) {
    html += `<div class="ch-acts">`;
    if (can) html += `<button type="button" class="btn primary" data-undo="${esc(rid)}" ${st.busy ? "disabled" : ""}>${st.busy === "undo" ? "Undoing…" : "Undo this request"}</button><span class="hint">Puts ${can} file${can === 1 ? "" : "s"} back as before${since ? `; ${since} you changed since stay${since === 1 ? "s" : ""}` : ""}. You can redo it.</span>`;
    if (c.redo) html += `<button type="button" class="btn" data-redo="${esc(rid)}" ${st.busy ? "disabled" : ""}>${st.busy === "redo" ? "Redoing…" : "Redo"}</button><span class="hint">Brings this request's changes back.</span>`;
    html += `</div>`;
  }
  if (st.note) html += `<p class="muted ch-note" role="status">${esc(st.note)}</p>`;
  if (st.error) html += `<p class="ch-err">${esc(st.error)}</p>`;
  return html + `</div>`;
}
