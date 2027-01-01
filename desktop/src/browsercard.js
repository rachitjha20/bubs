// The browser test and Finish this (Bubs app 2.0.0b36), under a build's final answer.
//
// The Bubs app opens what the team built in a browser on this computer, tries what a customer would do, and
// keeps a screenshot of each thing it judged. This card shows those results as the app recorded them (a
// tick or a cross per journey and page, with the step where it stopped), and when Bubs' own checks found
// gaps, a "Finish this" button that sends the team back for only those.
//
// Pure functions: window.js loads the report and the screenshots (as data: URLs) and calls these to draw.

/** The screenshots worth showing, journeys first, each with what it shows and whether it passed. */
export function shotsOf(rep) {
  if (!rep || !rep.ran) return [];
  const out = [];
  for (const j of rep.journeys || []) if (j.shot) out.push({ name: j.shot, ok: !!j.ok, unsure: resultOf(j) === "unsure", cap: j.name, kind: "journey" });
  for (const p of rep.pages || []) {
    if (p.phone_shot) out.push({ name: p.phone_shot, ok: !(p.problems || []).length, cap: `${p.title || p.path} (phone)`, kind: "page" });
  }
  return out.slice(0, 12);
}

/** The security check's counts (Bubs app 2.0.0b44): problems still there, fixed by the one fix round, notes. */
export function securityCounts(sec) {
  if (!sec) return null;
  const all = sec.findings || [];
  return {
    left: all.filter((f) => f.level === "fix" && f.ours !== false).length + (sec.open || []).filter((o) => o.level === "fix").length,
    fixed: (sec.fixed || []).length,
    notes: all.filter((f) => f.level === "note" || f.ours === false).length,
  };
}

/** The security check as part of the card. It never says the build is secure: a check, not a guarantee. */
export function securityPart(sec, esc) {
  const n = securityCounts(sec);
  if (!n) return "";
  const all = sec.findings || [];
  const left = all.filter((f) => f.level === "fix" && f.ours !== false).concat((sec.open || []).filter((o) => o.level === "fix"));
  const other = all.filter((f) => f.level === "note" || f.ours === false);
  const row = (f) => `<li><b>${esc(f.title)}</b> <span class="muted">${esc(f.file ? `${f.file}:${f.line}` : f.path || "")}${f.evidence ? ` · ${esc(f.evidence)}` : ""}</span></li>`;
  const head = n.left
    ? `<span class="bt-n"><span class="bt-m" aria-hidden="true">✗</span> Security check: ${n.left} problem${n.left === 1 ? "" : "s"} left</span>`
    : `<span class="bt-y"><span class="bt-m" aria-hidden="true">✓</span> Security check: none of the common mistakes found</span>`;
  const fr = sec.fix_round || {};
  let html = `<div class="bt-sec"><p class="bt-head">${head}${n.fixed ? ` <span class="muted">· the team fixed ${n.fixed} when Bubs sent them back</span>` : ""}</p>`;
  html += `<p class="hint">Bubs read ${sec.files || 0} files for keys in the page or the code, data and admin pages open to anyone, and queries built from what visitors type${sec.probes ? `, then asked the running app for ${sec.probes} address${sec.probes === 1 ? "" : "es"} without signing in` : ""}.${fr.skipped ? ` The fix round didn't run: ${esc(fr.skipped)}.` : ""}</p>`;
  if (left.length) html += `<ul class="bt-list">${left.map(row).join("")}</ul>`;
  if ((sec.fixed || []).length) html += `<details class="bt-more"><summary>Fixed in this run (${sec.fixed.length})</summary><ul class="bt-list">${sec.fixed.map(row).join("")}</ul></details>`;
  if (other.length) html += `<details class="bt-more"><summary>Worth a look (${other.length})</summary><ul class="bt-list">${other.map(row).join("")}</ul></details>`;
  return html + `<p class="hint">${esc(sec.caveat || "This is a check for common mistakes, not a guarantee.")}</p></div>`;
}

/** passed, failed or unsure (Bubs' own test couldn't find its way: not a fault in the app). */
export function resultOf(j) {
  if (j && (j.result === "passed" || j.result === "failed" || j.result === "unsure")) return j.result;
  return j && j.ok ? "passed" : "failed";
}

const MARK = { passed: ["✓", "worked", "bt-y"], failed: ["✗", "failed", "bt-n"], unsure: ["?", "couldn't test", "bt-u"] };

/** One line on what happened, in plain words. */
export function headline(rep) {
  if (!rep) return "";
  if (!rep.ran) return `Bubs didn't test it in a browser: ${rep.detail || "no reason given"}`;
  const j = (rep.journeys || []).length, pages = (rep.pages || []).length;
  const unsure = (rep.journeys || []).filter((x) => resultOf(x) === "unsure").length;
  const tried = j ? `${rep.passed || 0} of ${j} thing${j === 1 ? "" : "s"} a customer would do worked` +
    (unsure ? ` (${unsure} Bubs couldn't test, which isn't a fault in the app)` : "") : "no customer journeys were tried";
  return `Bubs opened it in ${rep.browser || "a browser"} and tried it itself: ${tried}, on ${pages} page${pages === 1 ? "" : "s"}.`;
}

/**
 * The card. data: { browser, finish } from the browser_report command; shots: name -> data: URL (loaded
 * after); state: { finishing, error, canFinish (false once a later message in the chat follows this run) }. esc: the page's escaper.
 */
export function browserCard(rid, data, shots, state, esc) {
  if (!data) return "";
  const rep = data.browser, gaps = (data.finish && data.finish.gaps) || [];
  const sec = securityPart(data.security, esc);
  if (!rep && !gaps.length && !sec) return "";
  let html = `<div class="bt-card" data-btrun="${esc(rid)}">${sec}`;
  if (rep) {
    html += `<p class="bt-head">${esc(headline(rep))}${rep.journeys_note ? ` <span class="muted">${esc(rep.journeys_note)}.</span>` : ""}</p>`;
    if ((rep.journeys || []).length) {
      html += `<ul class="bt-list">${rep.journeys.map((j) => { const r = resultOf(j), [m, say, cls] = MARK[r]; return `<li class="${cls}"><span class="bt-m" aria-label="${say}">${m}</span> ${esc(j.name)}${r === "passed" ? "" : ` <span class="muted">${r === "unsure" ? "couldn't test past" : "stopped at"} “${esc(j.failed_at || "")}”: ${esc(j.why || "")}</span>`}</li>`; }).join("")}</ul>`;
    }
    const probs = (rep.problems || []).filter((p) => !p.startsWith("journey "));
    if (probs.length) html += `<details class="bt-more"><summary>${probs.length} problem${probs.length === 1 ? "" : "s"} on the pages</summary><ul class="bt-list">${probs.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></details>`;
    if ((rep.notes || []).length) html += `<details class="bt-more"><summary>How it looks (${rep.notes.length})</summary><ul class="bt-list">${rep.notes.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></details>`;
    const s = shotsOf(rep);
    if (s.length) {
      html += `<div class="bt-shots">${s.map((x) => `<figure class="${x.ok ? "bt-y" : x.unsure ? "bt-u" : "bt-n"}"><button type="button" class="bt-shot" data-btshot="${esc(x.name)}" data-btrun="${esc(rid)}" aria-label="${esc(x.cap)}, larger">${shots && shots[x.name] ? `<img alt="" src="${esc(shots[x.name])}">` : `<span class="bt-wait"></span>`}</button><figcaption>${x.ok ? "✓" : x.unsure ? "?" : "✗"} ${esc(x.cap)}</figcaption></figure>`).join("")}</div>`;
    }
  }
  const st = state || {};
  if (gaps.length && st.canFinish !== false) {
    html += `<div class="bt-finish"><p><b>${gaps.length} gap${gaps.length === 1 ? "" : "s"} left</b> <span class="muted">from Bubs' own checks of this run</span></p>
      <ul class="bt-list">${gaps.slice(0, 5).map((g) => `<li>${esc(g.detail)}</li>`).join("")}${gaps.length > 5 ? `<li class="muted">and ${gaps.length - 5} more</li>` : ""}</ul>
      ${st.confirm && !st.finishing ? `<div class="bt-confirm" role="group" aria-label="Start Finish this">
        <p><b>This starts a new paid run</b> on your AI key${st.limit ? `, up to about $${Number(st.limit).toFixed(2)} (your cost limit)` : ", inside your cost limit"}.</p>
        <div class="acts"><button type="button" class="btn" data-finishno="${esc(rid)}">Not now</button>
        <button type="button" class="btn primary" data-finishgo="${esc(rid)}">Start it</button></div></div>`
      : `<button type="button" class="btn primary" data-finish="${esc(rid)}" ${st.finishing ? "disabled" : ""}>${st.finishing ? "Sending the team back…" : "Finish this…"}</button>`}
      <p class="hint">Only these gaps, in the same folder, keeping the technology and the look. A new run, inside your cost limit.</p>
      ${st.error ? `<p class="bt-err">${esc(st.error)}</p>` : ""}</div>`;
  }
  return html + "</div>";
}

/** The run id a final message belongs to: "h-<run>-final" in history, or the live run's "final". */
export function runOfFinal(m, liveRun) {
  if (!m || m.kind !== "final") return null;
  const h = /^h-([0-9a-f]{12})-final$/.exec(m.id || "");
  if (h) return h[1];
  return m.id === "final" && liveRun ? liveRun : null;
}
