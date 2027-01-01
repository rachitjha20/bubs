"""Payments, email and WhatsApp in the apps Bubs builds (2.0.0b54).

Which services a build uses is asked on the technology card (tech.question) and kept with the project's
technology answer as ``tech["services"]``: ``{"payments": ..., "email": ..., "whatsapp": ...}``.

The rules every role gets (``brief``) keep the money and the messages safe by construction:

- Buyers pay on the payment service's own hosted page (Stripe Checkout, Razorpay Payment Links). The app never
  sees a card number or a UPI PIN, and the return page never counts as proof: only a signed notice (webhook),
  checked over the raw body with a constant-time compare, marks an order paid.
- Keys come from environment variables with fixed names; the app's code holds none. The person types them in
  Bubs' Services panel (appsecrets.py), never in chat or in a file the AI can read.
- Every call goes to a base address read from the environment (``STRIPE_API_BASE`` and so on), so while Bubs
  builds and tests, the app talks to local stand-ins (standins.py) and nothing real is charged or sent.
- WhatsApp messages go only to customers who ticked a consent box naming the business, and outside the
  24-hour window only as templates the person had approved in Meta's WhatsApp Manager.

``scan`` is the code check for these rules (codecheck.check adds its findings to the fix round).
"""
import os
import re
import time

from . import BubsError

PAYMENTS = [
    {"id": "none", "label": "None", "why": "No payments in this app."},
    {"id": "razorpay", "label": "Razorpay",
     "why": "UPI, cards and netbanking on Razorpay's own page. Test mode right after sign-up; for India."},
    {"id": "stripe", "label": "Stripe",
     "why": "Cards and wallets on Stripe Checkout. New Indian businesses need an invite from Stripe."},
    {"id": "both", "label": "Both", "why": "Razorpay for India, Stripe for other countries."},
]
EMAIL = [
    {"id": "none", "label": "None", "why": "The app sends no email."},
    {"id": "resend", "label": "Resend", "why": "Free for 3,000 emails a month (100 a day); one API key."},
    {"id": "smtp", "label": "My own SMTP", "why": "Any mail service you already use (Zoho, Google, Amazon SES)."},
]
WHATSAPP = [
    {"id": "none", "label": "None", "why": "No WhatsApp."},
    {"id": "link", "label": "Chat link", "why": "Free. A button opens the customer's WhatsApp with a ready message."},
    {"id": "cloud", "label": "Order updates",
     "why": "Sends order updates through Meta's WhatsApp Cloud API: needs a business account and approved "
            "templates; Meta charges per message."},
]
PARTS = {"payments": PAYMENTS, "email": EMAIL, "whatsapp": WHATSAPP}
IDS = {k: [o["id"] for o in v] for k, v in PARTS.items()}

_PAY_WORDS = re.compile(r"(?i)\b(pay|payment|payments|checkout|check out|buy|purchase|order online|cart|"
                        r"payment gateway|subscription|donat(e|ion)s?|upi|razorpay|stripe)\b")
_INDIA = re.compile(r"(?i)(\bindia\b|\bindian\b|\bupi\b|\brupees?\b|\binr\b|\u20b9|\brs\.? ?\d|\blakh|\bpaytm\b|"
                    r"\bbengaluru|\bbangalore|\bmumbai|\bdelhi|\bchennai|\bhyderabad|\bkolkata|\bpune\b|\bgst\b)")
_EMAIL_WORDS = re.compile(r"(?i)\b(e-?mail|emails|newsletter|password reset|reset password|confirmation mail|"
                          r"receipt|invoice|notify|notification|sign ?up|account|login|log in)\b")
_WA_WORDS = re.compile(r"(?i)\b(whats ?app|wa\.me)\b")
_WA_SEND = re.compile(r"(?i)\b(whats ?app (updates?|notifications?|messages?|alerts?|reminders?)|"
                      r"(send|notify|message|remind)\w* .{0,40}whats ?app|whats ?app (business|api|cloud))\b")


def _in_india():
    """This computer's clock says India (UTC+05:30): Razorpay is the one an Indian business can open today."""
    try:
        return time.strftime("%z") == "+0530" or os.environ.get("TZ", "") in ("Asia/Kolkata", "Asia/Calcutta")
    except Exception:
        return False


def recommend(goal):
    """The answer the card shows picked at first, from the request's own words."""
    g = goal or ""
    pay = "none"
    if re.search(r"(?i)\brazorpay\b", g) and re.search(r"(?i)\bstripe\b", g):
        pay = "both"
    elif re.search(r"(?i)\brazorpay\b|\bupi\b", g):
        pay = "razorpay"
    elif re.search(r"(?i)\bstripe\b", g):
        pay = "stripe"
    elif _PAY_WORDS.search(g):
        pay = "razorpay" if (_INDIA.search(g) or _in_india()) else "stripe"
    email = "smtp" if re.search(r"(?i)\bsmtp\b", g) else ("resend" if (_EMAIL_WORDS.search(g) or pay != "none") else "none")
    wa = "none"
    if _WA_WORDS.search(g):
        wa = "cloud" if _WA_SEND.search(g) else "link"
    return {"payments": pay, "email": email, "whatsapp": wa}


def named_in(goal):
    """Services the request asks for in so many words (used when no card is shown), or None."""
    rec = recommend(goal)
    return rec if any(v != "none" for v in rec.values()) else None


def check(raw):
    """A services answer from the card or a project's settings: only known parts and ids. None for none."""
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict):
        raise BubsError("services must be an object like {\"payments\": \"razorpay\"}")
    out = {}
    for part, ids in IDS.items():
        v = raw.get(part, "none")
        if v in (None, ""):
            v = "none"
        if v not in ids:
            raise BubsError(f"unknown {part} choice {v!r}; pick one of {', '.join(ids)}")
        out[part] = v
    unknown = set(raw) - set(IDS)
    if unknown:
        raise BubsError(f"unknown service {sorted(unknown)[0]!r}; the parts are payments, email and whatsapp")
    return out if any(v != "none" for v in out.values()) else None


def question_part(goal):
    """The Services part of the technology card."""
    rec = recommend(goal)
    return {"question": "Which services should the app use?",
            "note": "Everything starts in test mode. Bubs never charges a card or messages a real customer while "
                    "it builds or tests; you switch each one to live yourself, in Services.",
            "parts": [{"id": part, "label": {"payments": "Payments", "email": "Email", "whatsapp": "WhatsApp"}[part],
                       "options": [{**o, "recommended": o["id"] == rec[part]} for o in opts]}
                      for part, opts in PARTS.items()]}


# ---------------------------------------------------------------- the environment the built app reads
ENV = {
    "stripe": ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"],
    "razorpay": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"],
    "resend": ["RESEND_API_KEY", "EMAIL_FROM"],
    "smtp": ["SMTP_URL", "EMAIL_FROM"],
    "link": ["WHATSAPP_NUMBER"],
    "cloud": ["WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN",
              "WHATSAPP_NUMBER"],
}
BASES = {"stripe": ("STRIPE_API_BASE", "https://api.stripe.com"),
         "razorpay": ("RAZORPAY_API_BASE", "https://api.razorpay.com"),
         "resend": ("RESEND_API_BASE", "https://api.resend.com"),
         "cloud": ("WHATSAPP_API_BASE", "https://graph.facebook.com")}


def providers(services):
    """The providers a services answer uses, e.g. ["razorpay", "stripe", "resend", "link"]."""
    s = services or {}
    out = []
    pay = s.get("payments", "none")
    if pay in ("razorpay", "both"):
        out.append("razorpay")
    if pay in ("stripe", "both"):
        out.append("stripe")
    for part in ("email", "whatsapp"):
        if s.get(part, "none") != "none":
            out.append(s[part])
    return out


def env_names(services):
    names = ["APP_PUBLIC_URL"]
    if (services or {}).get("payments", "none") != "none":
        names.append("PAYMENTS_PROVIDER")
    if (services or {}).get("email", "none") != "none":
        names.append("EMAIL_PROVIDER")
    for p in providers(services):
        names += [n for n in ENV.get(p, []) if n not in names]
        if p in BASES:
            names.append(BASES[p][0])
    return names


# ---------------------------------------------------------------- what every role is told
_PAY_RULES = {
    "stripe": ("STRIPE: create a Checkout Session with a plain HTTPS POST (no SDK) to "
               "${STRIPE_API_BASE:-https://api.stripe.com}/v1/checkout/sessions, form-encoded, header "
               "'Authorization: Bearer ' + STRIPE_SECRET_KEY: mode=payment, line_items[0][price_data][currency], "
               "line_items[0][price_data][unit_amount] (smallest unit), line_items[0][price_data][product_data][name], "
               "line_items[0][quantity], client_reference_id=<order id>, success_url and cancel_url built from "
               "APP_PUBLIC_URL. Redirect the buyer to the session's url. POST /webhooks/stripe verifies the "
               "Stripe-Signature header: split it on ',', take t= and every v1=, compute HMAC-SHA256 with "
               "STRIPE_WEBHOOK_SECRET over t + '.' + the RAW request body, compare with a constant-time compare, "
               "reject if no v1 matches or t is more than 300 seconds old. On checkout.session.completed with "
               "payment_status 'paid', mark the order (client_reference_id) paid."),
    "razorpay": ("RAZORPAY: create a Payment Link with a plain HTTPS POST (no SDK) to "
                 "${RAZORPAY_API_BASE:-https://api.razorpay.com}/v1/payment_links, JSON, Basic auth "
                 "RAZORPAY_KEY_ID:RAZORPAY_KEY_SECRET: amount (paise), currency 'INR', reference_id=<order id>, "
                 "description, callback_url built from APP_PUBLIC_URL, callback_method 'get'. Redirect the buyer "
                 "to its short_url. POST /webhooks/razorpay verifies the X-Razorpay-Signature header: "
                 "HMAC-SHA256 hex of the RAW request body with RAZORPAY_WEBHOOK_SECRET, constant-time compare. "
                 "On payment_link.paid, mark the order (payload.payment_link.entity.reference_id) paid. The "
                 "callback page only shows 'Payment received, confirming...' and reads the order's status."),
}


def brief(services):
    """The SERVICES rule every task gets, or "" when the build uses none."""
    s = check(services) if services else None
    if not s:
        return ""
    lines = ["SERVICES (the person chose): " + ", ".join(
        f"{part} = {next(o['label'] for o in PARTS[part] if o['id'] == v)}" for part, v in s.items() if v != "none") + ".",
        "KEYS: the code reads every key from environment variables with exactly these names and holds no key, "
        "not even a test one: " + ", ".join(env_names(s)) + ". Write .env.example with the names and empty values; "
        "never write a .env file. Keys never go in page code, the browser, logs or error messages, and never in a "
        "public-prefixed variable (NEXT_PUBLIC_, VITE_, REACT_APP_).",
        "TEST MODE: every call to a service uses the base address from the variable named for it, with the real "
        "address as the default, so Bubs can test against local stand-ins. Store mode 'test' or 'live' on each "
        "order (live only when the key says live: sk_live_ or rzp_live_), and show a 'Test payment' badge on "
        "test orders in the admin pages.",
        "HEADERS: every call to a service sends a User-Agent header naming the app (e.g. 'shop-app/1.0'): Resend "
        "refuses requests without one (403, error 1010), and some services block a library's default one."]
    pay = s["payments"]
    if pay != "none":
        lines.append("PAYMENTS: the buyer pays on the service's own hosted page; the app never has card number, "
                     "CVV or UPI PIN fields. The server sets the amount from its own price list and ignores any "
                     "price the page sends. An order is paid ONLY when the signed notice arrives, never because the "
                     "browser came back to the thank-you page. Read the raw body before any JSON parsing on the "
                     "webhook route, leave CSRF checks off that route only, store each event id (Stripe event.id, "
                     "Razorpay x-razorpay-event-id header) and ignore one already seen, and answer 200 quickly. "
                     "Events can arrive out of order or twice." + (" PAYMENTS_PROVIDER picks razorpay or stripe per "
                                                                  "order; offer both buttons when both are set." if pay == "both" else ""))
        for p in ("razorpay", "stripe"):
            if p in providers(s):
                lines.append(_PAY_RULES[p])
        lines.append("Refunds, subscriptions and invoices are not in this version: the admin page links to the "
                     "service's own dashboard for them.")
    if s["email"] == "resend":
        lines.append("EMAIL (Resend): POST ${RESEND_API_BASE:-https://api.resend.com}/emails with 'Authorization: "
                     "Bearer ' + RESEND_API_KEY and JSON {from: EMAIL_FROM, to, subject, html, text}. ")
    elif s["email"] == "smtp":
        lines.append("EMAIL (SMTP): send through SMTP_URL (smtp://user:password@host:port, or smtps:// for TLS) from "
                     "EMAIL_FROM with the language's standard mail library (nodemailer, Python smtplib).")
    if s["email"] != "none":
        lines.append("Emails: order or booking confirmations, sign-in and password-reset links, and a 'new order' "
                     "notice to the owner. Each has a plain-text part and the business name in the footer; no "
                     "tracking pixels, no mailing lists. A failed send is logged without the key and never stops "
                     "the order.")
    if s["whatsapp"] == "link":
        lines.append("WHATSAPP (chat link): a 'Chat on WhatsApp' button that opens https://wa.me/<WHATSAPP_NUMBER "
                     "digits only>?text=<URL-encoded ready message, e.g. the order number>. Nothing is sent by the app.")
    elif s["whatsapp"] == "cloud":
        lines.append("WHATSAPP (Cloud API): send with POST ${WHATSAPP_API_BASE:-https://graph.facebook.com}/v25.0/"
                     "<WHATSAPP_PHONE_NUMBER_ID>/messages, 'Authorization: Bearer ' + WHATSAPP_TOKEN, JSON "
                     "{messaging_product: 'whatsapp', to, type: 'template', template: {name, language: {code}, "
                     "components}}. CONSENT FIRST: checkout and sign-up have an UNTICKED box 'Send me order updates "
                     "from <business> on WhatsApp'; save when and where the customer agreed, and never send to a "
                     "number without it. Only utility templates (order confirmed, ready, booking reminder), no "
                     "marketing. Write the template texts in WHATSAPP_TEMPLATES.md for the owner to submit in Meta's "
                     "WhatsApp Manager; the app never submits them. POST /webhooks/whatsapp checks "
                     "X-Hub-Signature-256 ('sha256=' + HMAC-SHA256 hex of the RAW body with WHATSAPP_APP_SECRET, "
                     "constant-time compare); a 'STOP' reply turns that customer's consent off. GET /webhooks/whatsapp "
                     "answers Meta's hub.challenge only when hub.verify_token equals WHATSAPP_VERIFY_TOKEN. Also offer "
                     "the free 'Chat on WhatsApp' link.")
    return "\n".join(lines)


# ---------------------------------------------------------------- the code check
_SKIP_DIRS = {"node_modules", ".git", "dist", "build", "coverage", "__pycache__", ".venv", "venv", ".next"}
_CODE = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".html", ".vue", ".svelte")
_LIVE_KEY = re.compile("|".join(["sk_" + "live_[0-9A-Za-z]{10,}", "rk_" + "live_[0-9A-Za-z]{10,}",
                                 "rzp_" + "live_[0-9A-Za-z]{8,}", "whsec_[0-9A-Za-z]{16,}",
                                 "sk_" + "test_[0-9A-Za-z]{16,}", "rzp_" + "test_[0-9A-Za-z]{8,}",
                                 "re_[0-9A-Za-z]{8,}_[0-9A-Za-z]{8,}", "EAA[0-9A-Za-z]{40,}"]))
_PUBLIC_VAR = re.compile(r"\b(NEXT_PUBLIC|VITE|REACT_APP|PUBLIC|NUXT_PUBLIC|EXPO_PUBLIC)_\w*"
                         r"(STRIPE|RAZORPAY|RESEND|WHATSAPP|SMTP)\w*(SECRET|KEY|TOKEN|URL)\b")
_CARD_FIELD = re.compile(r"(?i)<input[^>]+(name|id|autocomplete)\s*=\s*[\"'](card[-_]?number|cc-number|cardnumber|cvv|cvc|"
                         r"cc-csc|upi[-_]?pin)[\"']")
_WEBHOOK_ROUTE = re.compile(r"(?i)[\"'`](/api)?/webhooks?/(stripe|razorpay|whatsapp)[\"'`]")
_SIG_WORDS = {"stripe": re.compile(r"(?i)stripe-signature"), "razorpay": re.compile(r"(?i)x-razorpay-signature"),
              "whatsapp": re.compile(r"(?i)x-hub-signature-256")}
_HMAC = re.compile(r"(?i)(createHmac|hmac\.new|hmac\.HMAC|hmac\.digest|crypto\.subtle\.sign|constructEvent|"
                   r"validateWebhookSignature)")
_SAFE_COMPARE = re.compile(r"(?i)(timingSafeEqual|compare_digest|constructEvent|validateWebhookSignature|"
                           r"crypto\.subtle\.verify)")
_PAID_FROM_RETURN = re.compile(r"(?i)(razorpay_payment_link_status|payment_status|session_id)[^\n]{0,160}"
                               r"(status\s*[:=]\s*[\"']paid[\"']|paid\s*=\s*(true|1|True))")
_PRICE_FROM_BODY = re.compile(r"(?i)(unit_amount|amount)\s*[:=]\s*(req\.body|request\.(json|form|get_json)|body|data)"
                              r"(\.|\[\s*[\"'])(price|amount|total|unit_amount)")
_WA_SEND_CALL = re.compile(r"(?i)/messages[\"'`]?[^\n]{0,200}|messaging_product")
_CONSENT = re.compile(r"(?i)(consent|opt[_-]?in|whatsapp_ok|agreed|optedin)")


def _files(root, limit=600):
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in _SKIP_DIRS and not d.startswith(".")]
        for fn in fns:
            if fn.endswith(_CODE) and not re.search(r"(?i)(\.test\.|\.spec\.|^test_|_test\.py$)", fn):
                out.append(os.path.relpath(os.path.join(dp, fn), root))
                if len(out) >= limit:
                    return out
    return out


def _read(root, rel, limit=400_000):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def scan(root):
    """Problems in payment and message code, as plain sentences (codecheck adds them to its list).

    Only files that use one of these services are looked at; tests, examples and dependencies are skipped.
    """
    if not root or not os.path.isdir(root):
        return []
    problems = []
    texts = {rel: _read(root, rel) for rel in _files(root)}
    for rel, code in texts.items():
        if _LIVE_KEY.search(code):
            problems.append(f"{rel} has a payment or message key written in the code; read it from the "
                            "environment variable instead (keys are set in Bubs' Services panel)")
        m = _PUBLIC_VAR.search(code)
        if m:
            problems.append(f"{rel} uses {m.group(0)}, a variable the browser can read; payment and message keys "
                            "stay on the server")
        if _CARD_FIELD.search(code):
            problems.append(f"{rel} has its own card number, CVV or UPI PIN field; send the buyer to the payment "
                            "service's hosted page instead")
        if _PAID_FROM_RETURN.search(code):
            problems.append(f"{rel} marks an order paid from the return page's address; only the signed "
                            "notice (webhook) may mark it paid")
        if _PRICE_FROM_BODY.search(code):
            problems.append(f"{rel} takes the amount to charge from what the page sent; the server sets it "
                            "from its own price list")
    everything = "\n".join(texts.values())
    for rel, code in texts.items():
        for m in _WEBHOOK_ROUTE.finditer(code):
            svc = m.group(2).lower()
            # The handler may live in another file the route file imports; look at the whole app.
            if not _SIG_WORDS[svc].search(everything) or not _HMAC.search(everything):
                problems.append(f"{rel} has a /webhooks/{svc} route but nothing checks its signature header; an "
                                "unsigned notice must be refused")
            elif not _SAFE_COMPARE.search(everything):
                problems.append(f"the {svc} signature is compared with a plain ==; use a constant-time compare "
                                "(crypto.timingSafeEqual, hmac.compare_digest)")
    if re.search(r"(?i)whatsapp", everything) and _WA_SEND_CALL.search(everything) \
            and re.search(r"(?i)graph\.facebook\.com|WHATSAPP_API_BASE", everything) and not _CONSENT.search(everything):
        problems.append("the app sends WhatsApp messages but never checks the customer's consent first")
    seen, out = set(), []
    for p in problems:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out[:20]
