// A project's Services panel (app 2.0.0b54): the keys for the payments, email and WhatsApp of the apps
// Bubs builds. Keys are typed here and go to the app, which keeps them outside the project folder; what
// comes back is names, whether each is set and the last 4 characters. Everything starts in test mode, and
// only the person's own "Go live" (typed words and a tick) switches a service to live.
//
// Pure functions: window.js keeps the state and calls these to draw and to build what it sends.

export const LABELS = {
  stripe: "Payments · Stripe", razorpay: "Payments · Razorpay", resend: "Email · Resend", smtp: "Email · SMTP",
  link: "WhatsApp · Chat link", cloud: "WhatsApp · Order updates",
};
export const CONFIRM = "I understand";
/** Each service's key names and part (the same lists as the engine's appsecrets.NAMES). */
export const NAMES = {
  stripe: ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"],
  razorpay: ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"],
  resend: ["RESEND_API_KEY", "EMAIL_FROM"],
  smtp: ["SMTP_URL", "EMAIL_FROM"],
  link: ["WHATSAPP_NUMBER"],
  cloud: ["WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_NUMBER"],
};
const PART = { stripe: "payments", razorpay: "payments", resend: "email", smtp: "email", link: "whatsapp", cloud: "whatsapp" };

/** The providers the panel shows: the engine's list, then any the person added here and hasn't saved keys for yet
 * (app 2.0.0b63: keys can go in before the first build picks the service). */
export function shownProviders(view, added) {
  const provs = [...((view && view.providers) || [])];
  for (const id of added || []) {
    if (!NAMES[id] || provs.some((p) => p.id === id)) continue;
    const keys = NAMES[id].map((name) => ({ name, set: false, shown: "" }));
    provs.push({ id, part: PART[id], mode: id === "link" ? "on" : "test", keys: { test: keys, live: id === "link" ? [] : keys },
      missing_test: [...NAMES[id]], live_blockers: ["add test keys first"], webhook: null });
  }
  return provs;
}

/** The services not on the panel yet, for its "Add a service" buttons. */
export function addable(view, added) {
  const have = new Set(shownProviders(view, added).map((p) => p.id));
  return Object.keys(NAMES).filter((id) => !have.has(id));
}
const LIVE_SAYS = {
  payments: ["Real cards, UPI and netbanking will be charged.", "Refunds are done in the payment service's own dashboard."],
  email: ["Real customers will get the app's emails."],
  whatsapp: ["Real customers who agreed will get WhatsApp messages, and Meta charges per message."],
};
const HINTS = {
  STRIPE_SECRET_KEY: "sk_test_… from the Stripe dashboard, Developers, API keys",
  STRIPE_WEBHOOK_SECRET: "whsec_… shown when you add the webhook address",
  RAZORPAY_KEY_ID: "rzp_test_… from Razorpay, Account & Settings, API keys",
  RAZORPAY_KEY_SECRET: "shown once next to the key id",
  RAZORPAY_WEBHOOK_SECRET: "the secret you type when you add the webhook",
  RESEND_API_KEY: "re_… from Resend, API Keys",
  EMAIL_FROM: "Shop <orders@yourshop.in>",
  SMTP_URL: "smtp://user:password@smtp.example.com:587",
  WHATSAPP_NUMBER: "+91 98765 43210",
  WHATSAPP_TOKEN: "a permanent system-user token from Meta Business",
  WHATSAPP_PHONE_NUMBER_ID: "from WhatsApp Manager, API Setup",
  WHATSAPP_APP_SECRET: "from your Meta app, Settings, Basic",
  WHATSAPP_VERIFY_TOKEN: "any words you also type in Meta's webhook setup",
};

/** Which key set the card edits: the chat link has one; others start on test, or live once live. */
export function editMode(p, state) {
  if (p.id === "link") return "test";
  return (state.edit || {})[p.id] || (p.mode === "live" ? "live" : "test");
}

/** What to send for one card's typed keys: only filled fields, or null when nothing was typed. */
export function keysPayload(provider, mode, typed) {
  const values = {};
  for (const [k, v] of Object.entries(typed || {})) {
    const t = String(v || "").trim();
    if (t) values[k] = t;
  }
  return Object.keys(values).length ? { provider, mode, values } : null;
}

/** Whether the Go live press may be sent: the words typed exactly and the tick. */
export function liveReady(state, provider) {
  const g = (state.live || {})[provider] || {};
  return g.confirm === CONFIRM && g.tested === true;
}

function badge(p) {
  if (p.id === "link") return `<span class="svc-badge on">On</span>`;
  return p.mode === "live" ? `<span class="svc-badge live">Live</span>` : `<span class="svc-badge test">Test mode</span>`;
}

function card(p, state, esc) {
  const mode = editMode(p, state);
  const keys = (p.keys || {})[mode] || [];
  const typed = ((state.typed || {})[p.id] || {});
  const busy = state.busy ? "disabled" : "";
  const tabs = p.id === "link" ? "" : `<div class="acts" role="tablist">
      <button type="button" class="btn${mode === "test" ? " primary" : ""}" data-svc-edit="${esc(p.id)}:test" ${busy}>Test keys</button>
      <button type="button" class="btn${mode === "live" ? " primary" : ""}" data-svc-edit="${esc(p.id)}:live" ${busy}>Live keys</button></div>`;
  const rows = keys.map((k) => `<label class="svc-key"><code>${esc(k.name)}</code>
      <input type="${/FROM|NUMBER|PHONE_NUMBER_ID/.test(k.name) ? "text" : "password"}" autocomplete="off" spellcheck="false"
        data-svc-key="${esc(p.id)}:${esc(k.name)}" value="${esc(typed[k.name] || "")}"
        placeholder="${esc(k.set ? k.shown + " (saved; type to replace)" : HINTS[k.name] || "")}" ${busy}></label>`).join("");
  const hook = p.webhook ? `<p class="svc-note">Webhook address: <code>${esc(p.webhook)}</code>${p.webhook.startsWith("https://") ? " · paste it in the service's dashboard" : " · shows in full once the app is online"}</p>` : "";
  const blockers = (p.live_blockers || []).filter((b) => !/no live mode/.test(b));
  let live = "";
  if (p.id !== "link") {
    if (p.mode === "live") {
      live = `<button type="button" class="btn" data-svc-test="${esc(p.id)}" ${busy}>Back to test mode</button>`;
    } else if ((state.open || {})[p.id]) {
      const g = (state.live || {})[p.id] || {};
      const says = (LIVE_SAYS[p.part] || []).map((x) => `<li>${esc(x)}</li>`).join("");
      live = `<div class="svc-live" role="group" aria-label="Go live"><b>${p.part === "payments" ? "Real payments will be taken" : "Real messages will be sent"}</b>
        <ul>${says}<li>Live keys go to the hosted app at the next Publish.</li></ul>
        <label class="tq-switch"><input type="checkbox" data-svc-tested="${esc(p.id)}" ${g.tested ? "checked" : ""} ${busy}> I tried it in test mode on the public address, and it worked</label>
        <label class="svc-key"><span>Type <b>${CONFIRM}</b></span><input type="text" data-svc-confirm="${esc(p.id)}" value="${esc(g.confirm || "")}" autocomplete="off" ${busy}></label>
        <div class="acts"><button type="button" class="btn" data-svc-close="${esc(p.id)}" ${busy}>Stay in test mode</button>
        <button type="button" class="btn primary" data-svc-golive="${esc(p.id)}" ${liveReady(state, p.id) && !state.busy ? "" : "disabled"}>Go live</button></div></div>`;
    } else {
      live = `<button type="button" class="btn primary" data-svc-open="${esc(p.id)}" ${blockers.length || state.busy ? "disabled" : ""}>Go live…</button>`
        + (blockers.length ? `<p class="svc-note">Not yet: ${esc(blockers.join("; "))}.</p>` : "");
    }
  }
  const save = keys.length ? `<button type="button" class="btn" data-svc-save="${esc(p.id)}" ${busy}>Save ${mode === "live" ? "live" : p.id === "link" ? "" : "test"} keys</button>` : "";
  const note = p.id === "link" ? `<p class="svc-note">Free. A button opens the customer's WhatsApp with a ready message; nothing is sent by the app.</p>`
    : (p.missing_test || []).length ? `<p class="svc-note">Builds and tests use Bubs' local stand-ins, so they work without keys. Add test keys to try the real service in test mode.</p>` : "";
  return `<section class="svc-card" data-svc-card="${esc(p.id)}"><div class="svc-head"><b>${esc(LABELS[p.id] || p.id)}</b>${badge(p)}</div>
    ${tabs}${rows}${hook}${note}<div class="acts">${save}${p.mode === "live" || !(state.open || {})[p.id] ? live : ""}</div>${p.mode !== "live" && (state.open || {})[p.id] ? live : ""}</section>`;
}

/** The whole panel, as HTML. view: the app's answer (services_view); state: {typed, edit, open, live, busy, error}. */
export function servicesPanel(view, state, esc) {
  if (!view) return `<p class="svc-note">Loading…</p>`;
  const provs = shownProviders(view, state.added);
  const where = view.where ? `Keys are kept in ${esc(view.where)}, outside the project folder. Bubs' AI helpers can't read them, and they are never shown again.` : "";
  const addr = `<label class="field"><span>Public address</span><input type="text" id="svc-address" placeholder="https://your-app.fly.dev (Put it online fills this in)" value="${esc(state.address ?? view.public_url ?? "")}" ${state.busy ? "disabled" : ""}></label>
    <div class="acts"><button type="button" class="btn" data-svc-address="1" ${state.busy ? "disabled" : ""}>Save address</button></div>`;
  const body = provs.length ? provs.map((p) => card(p, state, esc)).join("")
    : `<p class="svc-note">This project's builds use no payments, email or WhatsApp yet. A build's technology question picks them, or add one here to save its keys now.</p>`;
  const more = addable(view, state.added);
  const add = more.length ? `<div class="svc-add" role="group" aria-label="Add a service"><b>Add a service</b><div class="acts">${more.map((id) =>
    `<button type="button" class="btn" data-svc-add="${esc(id)}" ${state.busy ? "disabled" : ""}>${esc(LABELS[id] || id)}</button>`).join("")}</div></div>` : "";
  const err = state.error ? `<p class="error" role="alert">${esc(state.error)}</p>` : "";
  return `<p class="svc-note">Everything starts in test mode: Bubs never charges a card or messages a real customer while it builds or tests. ${where}</p>
    ${err}${body}${add}${provs.length ? addr : ""}`;
}
