// Put it online (Bubs app 2.0.0b52 planned), under a finished run's answer in a project chat, and the Hosting
// part of Settings.
//
// A finished app gets a public address on the person's own hosting account: Cloudflare for a static site,
// Fly.io for an app with a server (with a lasting disk for SQLite). The card shows one review before
// anything goes: the address, the host and a cost estimate, what is uploaded, what is left out (secret files,
// local databases, .git), the secrets the app needs (names only) and the security check on exactly those
// files. Only the person's own press of Publish sends it, and a "fix" finding locks Publish.
//
// Pure functions: window.js loads through Rust and calls these to draw.

const BUSY = ["uploading", "building", "starting", "checking"];
const STEP = {
  uploading: "Uploading the files",
  building: "Building on the host (a few minutes)",
  starting: "Switching the address to the new version",
  checking: "Opening the address to check it",
};

export const isBusy = (st) => !!(st && st.job && BUSY.includes(st.job.status));

/** What the card needs from the person before Publish can be pressed, or "" when it is ready. */
export function publishBlock(rv, ticks) {
  if (!rv) return "Checking…";
  if (!rv.connected) return `Connect ${rv.host_label} in Settings, Hosting first.`;
  const hard = (rv.problems || []).filter((p) => !p.startsWith("The security check isn't available"));
  if (hard.length) return hard[0];
  if (rv.cost && rv.cost.monthly > 0 && !(ticks && ticks.cost)) return "Tick that you understand this may cost money.";
  const sec = rv.security || {};
  if (!sec.available) return "The security check isn't available, so this needs Publish anyway.";
  if (sec.fix) return "Fix the security problems first, or choose Publish anyway.";
  return "";
}

/** The ids "Publish anyway" must name: every open "fix" finding, or "no-check" when there was no check. */
export function anywayIds(rv) {
  const sec = (rv && rv.security) || {};
  if (!sec.available) return ["no-check"];
  return (sec.findings || []).filter((f) => f.level === "fix").map((f) => f.id);
}

/** The press sent to the app. Secrets typed on the card go once, to the host's secret store. */
export function pressBody(rv, form, anyway) {
  const secrets = {};
  for (const n of rv.secrets || []) if (form.secrets && form.secrets[n]) secrets[n] = form.secrets[n];
  return {
    confirm: true, digest: rv.digest, name: rv.name, host: rv.host, copy_data: !!rv.copy_data,
    accept_cost: !!form.cost, secrets, ...(anyway ? { publish_anyway: anywayIds(rv) } : {}),
  };
}

export function money(n) {
  return n > 0 ? `about $${Number(n).toFixed(2)} a month` : "free";
}

/**
 * The card. pid: the project. st: its publish state (online, job). rv: the review when open (null: closed).
 * form: { cost, secrets: {name: value}, busy, note, error, anyway }. esc: the page's escaper.
 */
export function publishCard(rid, pid, st, rv, form, esc) {
  if (!pid || st === undefined) return "";
  form = form || {};
  const attr = `data-pubrun="${esc(rid)}" data-pubpid="${esc(pid)}"`;
  if (rv) return reviewCard(rid, pid, rv, form, esc, attr);
  const job = st && st.job, on = st && st.online;
  let h = `<div class="pub-card${job && job.status === "failed" ? " failed" : ""}" ${attr}>`;
  if (isBusy(st)) {
    const log = (job.log || []).slice(-5);
    return h + `<p class="pub-head">Putting it online…</p><p class="muted">${esc(STEP[job.status] || "")}</p>`
      + (log.length ? `<pre class="pub-log">${esc(log.join("\n"))}</pre>` : "") + `</div>`;
  }
  if (job && job.status === "failed") {
    return h + `<p class="pub-head">${job.kind === "update" ? "The update didn't go online" : "It didn't go online"}</p>`
      + `<p class="muted">${esc(job.kept || "")}</p><pre class="pub-log">${esc(job.error || "")}</pre>`
      + `<div class="row-btns"><button type="button" class="btn" data-pubopen="1">Try again</button></div></div>`;
  }
  if (on && on.state === "online") {
    const live = job && job.live;
    return h + `<p class="pub-head">Online</p><p class="pub-addr">${esc(on.address)}</p>`
      + `<p class="muted">${on.host === "fly" ? "Fly.io" : "Cloudflare"} · ${esc(money(on.cost))}</p>`
      + (live ? `<p class="muted"><span class="pub-tag ${live.ok ? "ok" : "warn"}">${live.ok ? "Live check passed" : "Some pages didn't load"}</span> ${esc(live.text || "")}</p>` : "")
      + `<div class="row-btns"><button type="button" class="btn primary" data-pubopen="1">Update online copy</button>`
      + `<button type="button" class="btn quiet" data-publink="${esc(on.address)}">Open</button>`
      + `<button type="button" class="btn quiet" data-puboffline="1">Take offline</button></div>`
      + (form.note ? `<p class="hint">${esc(form.note)}</p>` : "") + `</div>`;
  }
  if (on && on.state === "offline") {
    return h + `<p class="pub-head">Offline</p><p class="muted">${esc(on.address)} isn't being served. Its data is kept.</p>`
      + `<div class="row-btns"><button type="button" class="btn" data-pubopen="1">Put it online again</button>`
      + `<button type="button" class="btn quiet danger" data-pubdelete="${esc(on.name)}">${form.armDelete ? "Delete it for good? Click again" : "Delete from the host"}</button></div></div>`;
  }
  return h + `<div class="row-btns"><button type="button" class="btn primary" data-pubopen="1">Put it online</button></div>`
    + `<p class="hint">Gives this app a public address on your own hosting account. You see everything first, and only you can press Publish.</p></div>`;
}

function reviewCard(rid, pid, rv, form, esc, attr) {
  const sec = rv.security || {}, c = rv.cost || { parts: [] };
  const fixes = (sec.findings || []).filter((f) => f.level === "fix");
  const row = (k, v) => `<div class="pub-f"><span class="pub-k">${k}</span><div>${v}</div></div>`;
  let h = `<div class="pub-card review" ${attr}><p class="pub-head">Put it online</p><p class="muted">Check this, then press Publish. ${esc(rv.who_can_see)} can see the app.</p>`;
  h += row("Address", `<input class="pub-name" data-pubname="1" value="${esc(rv.name)}" spellcheck="false" aria-label="Address name"><span class="mono">${esc(rv.address.replace("https://" + rv.name, ""))}</span>`);
  h += row("Host and cost", `${esc(rv.host_label)}${rv.connected ? ` <span class="muted">(your account "${esc(rv.account || "")}")</span>` : ` <span class="pub-tag bad">not connected</span>`}<br><b>${esc(c.text)}</b>`
    + (c.parts.length ? ` <span class="muted">· ${c.parts.map((p) => `${esc(p.what)} $${p.monthly.toFixed(2)}`).join(" + ")}, an estimate from ${esc(rv.host_label)}'s prices on ${esc(c.as_of)}.${c.free_usage ? ` The free $${c.free_usage} a month may cover it.` : ""}</span>` : "")
    + (c.monthly > 0 ? `<label class="pub-tick"><input type="checkbox" data-pubcost="1" ${form.cost ? "checked" : ""}> I understand this may cost money on my ${esc(rv.host_label)} account</label>` : ""));
  if ((rv.app && rv.app.data || []).includes("sqlite")) {
    h += row("Your data", `Kept on a 1 GB disk, so it survives restarts and updates.<label class="pub-tick"><input type="checkbox" data-pubdata="1" ${rv.copy_data ? "checked" : ""}> Copy my current data too (off: it starts empty)</label>`);
  }
  if (rv.writes_dockerfile) h += row("How it starts", `<span class="mono">${esc(rv.app.start || "")}</span> on port ${esc(rv.app.port)} <span class="muted">· Bubs writes a Dockerfile for the host; your folder isn't changed.</span>`);
  h += row(rv.update ? "Changed" : "Uploaded", `${rv.file_count} file${rv.file_count === 1 ? "" : "s"} · ${Math.max(1, Math.round(rv.bytes / 1024))} KB${rv.update && rv.changed ? ` · ${rv.changed.length} changed since it went online` : ""}`
    + `<details><summary class="muted">See the list</summary><p class="mono small">${(rv.files || []).map((f) => esc(f.path)).join("<br>")}${rv.more_files ? `<br>…and ${rv.more_files} more` : ""}</p></details>`);
  h += row("Left out", (rv.left_out || []).length ? `<span class="mono">${rv.left_out.slice(0, 10).map((f) => `${esc(f.path)} <span class="muted">(${esc(f.why)})</span>`).join(" · ")}</span>${rv.left_out.length > 10 ? ` <span class="muted">and ${rv.left_out.length - 10} more</span>` : ""}` : `<span class="muted">Nothing</span>`);
  if ((rv.secrets || []).length) {
    h += row("App secrets", rv.secrets.map((n) => `<label class="pub-secret"><span class="mono">${esc(n)}</span>${(rv.saved_secrets || []).includes(n) ? `<span class="muted">saved in Services</span>` : `<input type="password" autocomplete="off" data-pubsecret="${esc(n)}" placeholder="${form.secrets && form.secrets[n] ? "Typed (hidden). Type again to change it" : "Value"}" value="">`}</label>`).join("")
      + `<p class="hint">Sent to ${esc(rv.host_label)}'s secret store only. Bubs keeps no copy.</p>`);
  }
  const modes = rv.service_modes || {};
  if (Object.keys(modes).length) h += row("Services", Object.entries(modes).map(([k, m]) => `${esc(k[0].toUpperCase() + k.slice(1))}: <span class="pub-tag ${m === "live" ? "warn" : "ok"}">${m === "live" ? "LIVE" : "test mode"}</span>`).join(" "));
  h += row("Security check", !sec.available ? `<span class="pub-tag warn">Not available in this version</span>`
    : !(sec.findings || []).length ? `<span class="pub-tag ok">No problems found</span> <span class="muted">· on these ${rv.file_count} files, just now</span>`
    : `<span class="pub-tag ${fixes.length ? "bad" : "warn"}">${esc(sec.text)}</span><ul class="pub-finds">${sec.findings.map((f) => `<li>${esc(f.title)}${f.where ? `: <span class="mono">${esc(f.where)}${f.line ? ` line ${f.line}` : ""}</span>` : ""}${f.evidence ? ` <span class="mono">${esc(f.evidence)}</span>` : ""}</li>`).join("")}</ul>`);
  if ((rv.problems || []).length) h += `<p class="error">${rv.problems.map(esc).join("<br>")}</p>`;
  const block = publishBlock(rv, form);
  const canAnyway = rv.connected && !(rv.problems || []).some((p) => !p.startsWith("The security check isn't available"))
    && (!sec.available || sec.fix > 0);
  h += `<div class="row-btns">${fixes.length ? `<button type="button" class="btn" data-pubfix="1">Ask Bubs to fix these</button>` : ""}`
    + `<button type="button" class="btn primary" data-pubgo="1" ${block || form.busy ? "disabled" : ""}>${form.busy ? "Publishing…" : "Publish"}</button>`
    + (canAnyway ? `<button type="button" class="btn quiet" data-pubanyway="1">${form.anyway ? "Publish with these open? Click again" : "Publish anyway…"}</button>` : "")
    + `<button type="button" class="btn quiet" data-pubcancel="1">Cancel</button></div>`;
  if (form.anyway) h += `<p class="hint">Anyone with the address will see the app with ${fixes.length ? fixes.map((f) => esc(f.title)).join("; ") : "nothing checked"}.</p>`;
  if (form.error) h += `<p class="error">${esc(form.error)}</p>`;
  else if (block && !form.busy) h += `<p class="hint">${esc(block)}</p>`;
  return h + `</div>`;
}

/** The request "Ask Bubs to fix these" starts in the same project. */
export function fixGoal(rv) {
  const fx = ((rv && rv.security && rv.security.findings) || []).filter((f) => f.level === "fix");
  return "Fix these security check findings before I put the app online, without changing anything else:\n"
    + fx.map((f) => `- ${f.title}${f.where ? ` in ${f.where}${f.line ? ` line ${f.line}` : ""}` : ""}${f.fix ? `: ${f.fix}` : ""}`).join("\n");
}

/** Settings, Hosting: each host, whether it's connected, and a box for its token. */
export function hostingPart(d, st, esc) {
  if (!d) return `<p class="hint">Hosting shows here once the Bubs app is running.</p>`;
  st = st || {};
  return (d.hosts || []).map((h) => `<div class="host-row" data-host="${esc(h.host)}">
    <p class="sub-h">${esc(h.label)} ${h.connected ? `<span class="pub-tag ok">Connected${h.account ? ` as "${esc(h.account)}"` : ""}</span>` : ""}</p>
    <p class="hint">For ${esc(h.for)}. ${esc(h.token_help)}</p>
    ${h.host === "fly" && h.tool && !h.tool.found ? `<p class="hint">Fly.io needs its official flyctl program. Bubs can download it from Fly.io's GitHub releases into its own folder and check it against its checksum.</p><div class="row-btns"><button type="button" data-getflyctl="1" ${st.busy === "flyctl" ? "disabled" : ""}>${st.busy === "flyctl" ? "Downloading…" : "Get flyctl"}</button></div>` : ""}
    <label class="field key-field"><span>Token</span><input type="password" autocomplete="off" spellcheck="false" data-hosttoken="${esc(h.host)}" placeholder="${h.connected ? "Paste a new token to replace it" : "Paste the token"}"></label>
    ${h.host === "cloudflare" ? `<label class="field"><span>Account ID</span><input type="text" spellcheck="false" data-hostacc="cloudflare" placeholder="Only if Bubs asks for it"></label>` : ""}
    <div class="row-btns"><button type="button" data-hostsave="${esc(h.host)}" ${st.busy === h.host ? "disabled" : ""}>${st.busy === h.host ? "Checking…" : "Save and check"}</button>${h.connected ? `<button type="button" class="quiet" data-hostforget="${esc(h.host)}">Disconnect</button>` : ""}</div>
  </div>`).join("") + (st.note ? `<p class="hint" aria-live="polite">${esc(st.note)}</p>` : "") + (st.error ? `<p class="error">${esc(st.error)}</p>` : "");
}
