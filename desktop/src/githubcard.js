// GitHub projects (Bubs app, planned 2.0.0b60), under a finished run's answer in a project chat that is
// linked to a GitHub repository, and the GitHub part of Settings.
//
// The card shows one review before anything leaves: the repository and who can see it, the bubs/ branch and
// the base it asks to merge into, the title and description, every changed file with its lines added and
// removed (click one to see the change), what is left out (secret files, local databases) and the security
// check on exactly the files that go. Only the person's own press of Send sends it. Bubs never pushes to the
// main branch and never force-pushes.
//
// Pure functions: window.js loads through Rust and calls these to draw.

const HARD = (rv) => (rv.problems || []).filter((p) => !p.startsWith("The security check isn't available"));

/** What the card needs from the person before Send can be pressed, or "" when it is ready. */
export function sendBlock(rv) {
  if (!rv) return "Checking…";
  if (!rv.connected) return "Connect GitHub in Settings first.";
  const hard = HARD(rv);
  if (hard.length) return hard[0];
  const sec = rv.security || {};
  if (!sec.available) return "The security check isn't available, so this needs Send anyway.";
  if (sec.fix) return "Fix the security problems first, or choose Send anyway.";
  return "";
}

/** The ids "Send anyway" must name: every open "fix" finding, or "no-check" when there was no check. */
export function sendAnywayIds(rv) {
  const sec = (rv && rv.security) || {};
  if (!sec.available) return ["no-check"];
  return (sec.findings || []).filter((f) => f.level === "fix").map((f) => f.id);
}

/** The press sent to the app: exactly what the review showed, so a changed file or text is caught. */
export function sendBody(rv, anyway) {
  return { confirm: true, digest: rv.digest, title: rv.title, body: rv.body, branch: rv.branch,
    ...(anyway ? { send_anyway: sendAnywayIds(rv) } : {}) };
}

/** True when the person edited the title or description since the review: it must be checked again. */
export function textChanged(rv, form) {
  if (!rv || rv.update || !form) return false;
  return (form.title != null && form.title !== rv.title) || (form.body != null && form.body !== rv.body);
}

function prLine(p, esc) {
  const tag = { open: "ok", merged: "ok", closed: "warn" }[p.state] || "warn";
  return `<p class="gh-pr"><button type="button" class="linkish" data-ghlink="${esc(p.url || "")}">#${esc(p.number)} ${esc(p.title || "")}</button> <span class="pub-tag ${tag}">${esc(p.state)}</span> <span class="mono muted">${esc(p.branch || "")}</span></p>`;
}

/**
 * The card. st: the project's GitHub state (undefined: not loaded yet; linked false: not a GitHub project).
 * rv: the review when open (null: closed). form: { busy, note, error, anyway, title, body, diffs: {path: text},
 * open: Set of paths }. esc: the page's escaper.
 */
export function githubCard(rid, pid, st, rv, form, esc) {
  if (!pid || !st) return "";
  form = form || {};
  const attr = `data-ghrun="${esc(rid)}" data-ghpid="${esc(pid)}"`;
  if (!st.linked) {
    if (!st.can_link) return "";
    return `<div class="pub-card gh-card" ${attr}><p class="pub-head">GitHub</p><p class="muted">This folder is a copy of ${esc(st.found)}. Link it to send changes as pull requests.</p>`
      + `<div class="row-btns"><button type="button" class="btn" data-ghlinkproj="1">Link to GitHub</button></div>${form.error ? `<p class="error">${esc(form.error)}</p>` : ""}</div>`;
  }
  if (rv) return reviewCard(rv, form, esc, attr);
  const open = (st.prs || []).find((p) => p.state === "open" && p.branch === st.branch);
  const n = st.changes || 0;
  return `<div class="pub-card gh-card" ${attr}><p class="pub-head">GitHub: ${esc(st.full_name)}</p>`
    + `<p class="muted">On branch <span class="mono">${esc(st.branch || "?")}</span> · ${n ? `${n} changed file${n === 1 ? "" : "s"} not sent yet` : "nothing waiting to send"}${st.can_push ? "" : " · your account can't push here"}</p>`
    + (st.prs || []).slice(0, 4).map((p) => prLine(p, esc)).join("")
    + `<div class="row-btns"><button type="button" class="btn primary" data-ghopen="1" ${n && !form.busy ? "" : "disabled"}>${open ? "Send changes to the pull request" : "Send as pull request"}</button>`
    + `<button type="button" class="btn quiet" data-ghlatest="1" ${form.busy ? "disabled" : ""}>${form.armLatest ? "Switch to the main branch and update? Click again" : "Get latest"}</button></div>`
    + (form.note ? `<p class="hint" aria-live="polite">${esc(form.note)}</p>` : "")
    + (form.error ? `<p class="error">${esc(form.error)}</p>` : "")
    + `<p class="hint">Bubs sends only from its own bubs/ branches, never to ${esc(st.default_branch || "main")}, and only when you press Send.</p></div>`;
}

function reviewCard(rv, form, esc, attr) {
  const sec = rv.security || {};
  const fixes = (sec.findings || []).filter((f) => f.level === "fix");
  const row = (k, v) => `<div class="pub-f"><span class="pub-k">${k}</span><div>${v}</div></div>`;
  const openSet = form.open || new Set();
  let h = `<div class="pub-card gh-card review" ${attr}><p class="pub-head">${rv.update ? `Send changes to pull request #${esc(rv.pr && rv.pr.number)}` : "Send as pull request"}</p>`
    + `<p class="muted">Check this, then press Send. ${esc(rv.who_can_see)}.</p>`;
  h += row("Repository", `${esc(rv.repo)}${rv.connected ? ` <span class="muted">as ${esc(rv.account || "")}</span>` : ` <span class="pub-tag bad">not connected</span>`}`);
  h += row("Branch", `<span class="mono">${esc(rv.branch)}</span> into <span class="mono">${esc(rv.base)}</span>${rv.new_branch ? ` <span class="muted">(new)</span>` : ""}`);
  h += row("Title", rv.update ? esc(rv.title) : `<input class="gh-title" data-ghtitle="1" maxlength="200" value="${esc(form.title != null ? form.title : rv.title)}" aria-label="Pull request title">`);
  h += row("Description", rv.update ? `<span class="muted">Kept as it is on GitHub.</span>`
    : `<textarea class="gh-body" data-ghbody="1" rows="6" aria-label="Pull request description">${esc(form.body != null ? form.body : rv.body)}</textarea>`);
  h += row("Changed", `${rv.file_count} file${rv.file_count === 1 ? "" : "s"}` + (rv.files || []).map((f) => {
    const on = openSet.has(f.path);
    const counts = `${f.added != null ? ` +${f.added}` : ""}${f.removed != null ? ` −${f.removed}` : ""}`;
    return `<div class="gh-file"><button type="button" class="linkish mono" data-ghdiff="${esc(f.path)}" aria-expanded="${on}">${esc(f.path)}</button> <span class="muted">${esc(f.status)}${esc(counts)}</span>`
      + (on ? `<pre class="pub-log gh-diff">${esc((form.diffs || {})[f.path] || "Loading…")}</pre>` : "") + `</div>`;
  }).join("") + (rv.more_files ? `<p class="muted">…and ${rv.more_files} more</p>` : ""));
  h += row("Left out", (rv.left_out || []).length ? `<span class="mono">${rv.left_out.map((f) => `${esc(f.path)} <span class="muted">(${esc(f.why)})</span>`).join(" · ")}</span><p class="hint">Left in your folder, never sent.</p>` : `<span class="muted">Nothing</span>`);
  h += row("Security check", !sec.available ? `<span class="pub-tag warn">Not available in this version</span>`
    : !(sec.findings || []).length ? `<span class="pub-tag ok">No problems found</span> <span class="muted">· on the changed files, just now</span>`
    : `<span class="pub-tag ${fixes.length ? "bad" : "warn"}">${esc(sec.text)}</span><ul class="pub-finds">${sec.findings.map((f) => `<li>${esc(f.title)}${f.where ? `: <span class="mono">${esc(f.where)}${f.line ? ` line ${f.line}` : ""}</span>` : ""}</li>`).join("")}</ul>`);
  if ((rv.problems || []).length) h += `<p class="error">${rv.problems.map(esc).join("<br>")}</p>`;
  const block = sendBlock(rv);
  const canAnyway = rv.connected && !HARD(rv).length && (!sec.available || sec.fix > 0);
  h += `<div class="row-btns"><button type="button" class="btn primary" data-ghgo="1" ${block || form.busy ? "disabled" : ""}>${form.busy ? "Sending…" : "Send"}</button>`
    + (canAnyway ? `<button type="button" class="btn quiet" data-ghanyway="1">${form.anyway ? "Send with these open? Click again" : "Send anyway…"}</button>` : "")
    + `<button type="button" class="btn quiet" data-ghcancel="1">Cancel</button></div>`;
  if (form.anyway) h += `<p class="hint">${esc(rv.who_can_see)} will see the changes with ${fixes.length ? fixes.map((f) => esc(f.title)).join("; ") : "nothing checked"}.</p>`;
  if (form.error) h += `<p class="error">${esc(form.error)}</p>`;
  else if (form.note) h += `<p class="hint">${esc(form.note)}</p>`;
  else if (block && !form.busy) h += `<p class="hint">${esc(block)}</p>`;
  return h + `</div>`;
}

/** Settings, GitHub: connected or not, and a box for the token. */
export function githubPart(d, st, esc) {
  if (!d) return `<p class="hint">GitHub shows here once the Bubs app is running.</p>`;
  st = st || {};
  return `<p class="sub-h">GitHub ${d.connected ? `<span class="pub-tag ok">Connected${d.account ? ` as ${esc(d.account)}` : ""}</span>` : ""}</p>`
    + (d.git && !d.git.found ? `<p class="error">${esc(d.git.text)}</p>` : "")
    + `<p class="hint">${esc(d.token_help)}</p>`
    + `<label class="field key-field"><span>Token</span><input type="password" autocomplete="off" spellcheck="false" data-ghtoken="1" placeholder="${d.connected ? "Paste a new token to replace it" : "Paste the token"}"></label>`
    + `<div class="row-btns"><button type="button" data-ghsave="1" ${st.busy ? "disabled" : ""}>${st.busy ? "Checking…" : "Save and check"}</button>`
    + `<button type="button" class="quiet" data-ghtokenpage="${esc(d.token_page || "")}">Make a token</button>`
    + (d.connected ? `<button type="button" class="quiet" data-ghforget="1">Disconnect</button>` : "") + `</div>`
    + (st.note ? `<p class="hint" aria-live="polite">${esc(st.note)}</p>` : "") + (st.error ? `<p class="error">${esc(st.error)}</p>` : "");
}
