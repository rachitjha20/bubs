"""Local stand-ins for payment and message services (2.0.0b54).

While Bubs builds and tests an app that takes payments or sends messages, the app talks to these instead of
Stripe, Razorpay, Resend, an SMTP server or WhatsApp's Cloud API. They run on 127.0.0.1, answer in the shape
the real services do, check that the app sends its (throwaway) keys, and send correctly signed notices
(webhooks) back to the app, so the whole flow can be tested and nothing real is ever charged or sent:

    checkout -> the stand-in's own "hosted page" -> Pay (test) -> signed notice to /webhooks/<service>
             -> the browser goes back to the app's success or callback address

Everything the app sent is kept in ``outbox`` (payments created, emails, WhatsApp messages, notices and the
app's answers), which the checks and the final report read. ``probe_unsigned`` sends a notice with a wrong
signature to each webhook route: a route that answers 2xx to it is a hole.

The app finds the stand-ins through the environment (``env``): base addresses like STRIPE_API_BASE and test
keys made up for this run. runcheck adds them for the workspace a run registered (``register``).
"""
import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import socketserver
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import appservices

_ACTIVE = {}            # realpath(workspace) -> StandIns
_ACTIVE_LOCK = threading.Lock()


def stripe_signature(secret, body, t=None):
    t = int(t if t is not None else time.time())
    sig = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={t},v1={sig}"


def razorpay_signature(secret, body):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def meta_signature(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _post(url, body, headers, timeout=10):
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return None


def _origin(url):
    p = urllib.parse.urlsplit(url or "")
    if p.scheme not in ("http", "https") or not p.netloc:
        return None
    return f"{p.scheme}://{p.netloc}"


class _SMTP(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class _SMTPHandler(socketserver.StreamRequestHandler):
    """Just enough SMTP to accept a message: EHLO, AUTH PLAIN/LOGIN, MAIL, RCPT, DATA, QUIT."""

    def handle(self):
        box = self.server.box
        w = lambda line: self.wfile.write((line + "\r\n").encode())
        w("220 bubs-standin ESMTP")
        mail_from, rcpt, authed = None, [], False
        while True:
            raw = self.rfile.readline(4096)
            if not raw:
                return
            line = raw.decode(errors="replace").rstrip("\r\n")
            cmd = line.split(" ", 1)[0].upper()
            if cmd in ("EHLO", "HELO"):
                w("250-bubs-standin")
                w("250 AUTH PLAIN LOGIN")
            elif cmd == "AUTH":
                parts = line.split()
                if len(parts) >= 3 and parts[1].upper() == "PLAIN":
                    creds = base64.b64decode(parts[2] + "==").split(b"\0")
                    authed = creds[-1].decode(errors="replace") == box.smtp_password
                elif len(parts) >= 2 and parts[1].upper() == "LOGIN":
                    w("334 VXNlcm5hbWU6")
                    self.rfile.readline(4096)
                    w("334 UGFzc3dvcmQ6")
                    pw = base64.b64decode(self.rfile.readline(4096).strip() + b"==").decode(errors="replace")
                    authed = pw == box.smtp_password
                w("235 ok" if authed else "535 wrong password")
            elif cmd == "MAIL":
                if not authed:
                    w("530 sign in first")
                    continue
                mail_from, rcpt = line.split(":", 1)[-1].strip(" <>"), []
                w("250 ok")
            elif cmd == "RCPT":
                rcpt.append(line.split(":", 1)[-1].strip(" <>"))
                w("250 ok")
            elif cmd == "DATA":
                w("354 go on")
                data = []
                while True:
                    l2 = self.rfile.readline(65536)
                    if not l2 or l2.rstrip(b"\r\n") == b".":
                        break
                    data.append(l2.decode(errors="replace"))
                box.add("emails", {"via": "smtp", "from": mail_from, "to": rcpt, "raw": "".join(data)[:20000]})
                w("250 queued")
            elif cmd == "QUIT":
                w("221 bye")
                return
            elif cmd in ("RSET", "NOOP"):
                w("250 ok")
            else:
                w("502 not here")


class StandIns:
    """All the stand-ins for one run. Use as a context manager, or start() and stop()."""

    def __init__(self, services):
        self.services = appservices.check(services) or {}
        self.providers = appservices.providers(self.services)
        tok = lambda n=24: secrets.token_hex(n // 2)
        self.keys = {
            "STRIPE_SECRET_KEY": "sk_" + "test_bubsstandin" + tok(),
            "STRIPE_WEBHOOK_SECRET": "whsec_" + tok(32),
            "RAZORPAY_KEY_ID": "rzp_" + "test_" + tok(14),
            "RAZORPAY_KEY_SECRET": tok(24),
            "RAZORPAY_WEBHOOK_SECRET": tok(24),
            "RESEND_API_KEY": "re_" + tok(8) + "_" + tok(16),
            "WHATSAPP_TOKEN": "standin" + tok(32),
            "WHATSAPP_PHONE_NUMBER_ID": "1" + str(secrets.randbelow(10 ** 14)).zfill(14),
            "WHATSAPP_APP_SECRET": tok(32),
            "WHATSAPP_VERIFY_TOKEN": tok(16),
        }
        self.smtp_password = tok(16)
        self.outbox = {"payments": [], "notices": [], "emails": [], "whatsapp": [], "refused": []}
        self._lock = threading.Lock()
        self.http = self.smtp = None
        self.port = self.smtp_port = None

    # ------------------------------------------------------------ the outbox
    def add(self, kind, item):
        with self._lock:
            item = {**item, "at": time.time()}
            self.outbox[kind].append(item)
            del self.outbox[kind][:-200]
            return item

    def report(self):
        """What the app did with the services, for the run's report. Never holds a key."""
        with self._lock:
            pays = list(self.outbox["payments"])
            return {"providers": self.providers,
                    "payments_created": len(pays),
                    "payments_paid": sum(1 for p in pays if p.get("paid")),
                    "notices": [{k: n.get(k) for k in ("service", "event", "answer", "signed")}
                                for n in self.outbox["notices"][-20:]],
                    "emails": len(self.outbox["emails"]),
                    "whatsapp": len(self.outbox["whatsapp"]),
                    "refused": [r.get("why") for r in self.outbox["refused"][-20:]]}

    # ------------------------------------------------------------ the environment for the app
    def env(self):
        base = f"http://127.0.0.1:{self.port}"
        out = {"SERVICES_STANDIN": "1"}
        names = set(appservices.env_names(self.services))
        for n in names:
            if n in self.keys:
                out[n] = self.keys[n]
        if "stripe" in self.providers:
            out["STRIPE_API_BASE"] = base + "/stripe"
        if "razorpay" in self.providers:
            out["RAZORPAY_API_BASE"] = base + "/razorpay"
        if "resend" in self.providers:
            out["RESEND_API_BASE"] = base + "/resend"
        if "cloud" in self.providers:
            out["WHATSAPP_API_BASE"] = base + "/whatsapp"
            out["WHATSAPP_VERIFY_TOKEN"] = self.keys["WHATSAPP_VERIFY_TOKEN"]
        if "smtp" in self.providers:
            out["SMTP_URL"] = f"smtp://standin:{self.smtp_password}@127.0.0.1:{self.smtp_port}"
        if self.services.get("email", "none") != "none":
            out["EMAIL_FROM"] = "Test Shop <orders@shop.example>"
            out["EMAIL_PROVIDER"] = self.services["email"]
        if self.services.get("whatsapp", "none") != "none":
            out["WHATSAPP_NUMBER"] = "+910000000000"
        pay = [p for p in ("razorpay", "stripe") if p in self.providers]
        if pay:
            out["PAYMENTS_PROVIDER"] = ",".join(pay)
        return out

    # ------------------------------------------------------------ starting and stopping
    def start(self):
        box = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json", extra=None):
                data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json"
                                                              else body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(min(n, 1_000_000)) if n else b""

            def do_GET(self):
                box._get(self)

            def do_POST(self):
                box._post(self)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        if "smtp" in self.providers:
            self.smtp = _SMTP(("127.0.0.1", 0), _SMTPHandler)
            self.smtp.box = self
            self.smtp_port = self.smtp.server_address[1]
            threading.Thread(target=self.smtp.serve_forever, daemon=True).start()
        return self

    def stop(self):
        for s in (self.http, self.smtp):
            if s is not None:
                try:
                    s.shutdown()
                    s.server_close()
                except Exception:
                    pass
        self.http = self.smtp = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *a):
        self.stop()

    # ------------------------------------------------------------ requests
    def _refuse(self, h, code, why):
        self.add("refused", {"why": why, "path": h.path.split("?")[0]})
        h._send(code, {"error": {"message": why}})

    def _get(self, h):
        path = urllib.parse.urlsplit(h.path).path
        if path.startswith("/pay/"):
            pid = path.rsplit("/", 1)[-1]
            p = self._payment(pid)
            if not p:
                return h._send(404, "no such test payment", "text/plain")
            amount = p.get("amount") or 0
            page = (f"<!doctype html><title>Test payment</title><main style='font:16px system-ui;max-width:420px;"
                    f"margin:40px auto'><p><b>Test payment</b> &middot; {html.escape(p['service'].title())} "
                    f"stand-in. No real money moves.</p><p>{html.escape(str(p.get('description') or 'Order'))}</p>"
                    f"<p>Amount: {amount / 100:.2f} {html.escape(str(p.get('currency') or '').upper())}</p>"
                    f"<form method='post' action='/pay/{html.escape(pid)}'><button name='do' value='pay'>Pay (test)"
                    f"</button> <button name='do' value='cancel'>Cancel</button></form></main>")
            return h._send(200, page, "text/html; charset=utf-8")
        if path.startswith("/stripe/v1/checkout/sessions/"):
            if not self._stripe_auth(h):
                return self._refuse(h, 401, "Stripe call without the secret key")
            p = self._payment(path.rsplit("/", 1)[-1])
            return h._send(200, self._stripe_session(p)) if p else h._send(404, {"error": {"message": "no such session"}})
        if path.startswith("/razorpay/v1/payment_links/"):
            if not self._razorpay_auth(h):
                return self._refuse(h, 401, "Razorpay call without the key id and secret")
            p = self._payment(path.rsplit("/", 1)[-1])
            return h._send(200, self._razorpay_link(p)) if p else h._send(404, {"error": {"description": "no such link"}})
        if path == "/_bubs/outbox":
            return h._send(200, self.report())
        return h._send(404, {"error": {"message": "the stand-in doesn't know " + path}})

    def _post(self, h):
        path = urllib.parse.urlsplit(h.path).path
        body = h._body()
        if path == "/stripe/v1/checkout/sessions":
            return self._stripe_create(h, body)
        if path == "/razorpay/v1/payment_links":
            return self._razorpay_create(h, body)
        if path == "/resend/emails":
            if h.headers.get("Authorization", "") != "Bearer " + self.keys["RESEND_API_KEY"]:
                return self._refuse(h, 401, "Resend call without the API key")
            if not h.headers.get("User-Agent"):
                return self._refuse(h, 403, "Resend call without a User-Agent header (the real Resend answers 403, error 1010)")
            try:
                msg = json.loads(body or b"{}")
            except ValueError:
                return self._refuse(h, 422, "Resend email that is not JSON")
            if not msg.get("from") or not msg.get("to") or not msg.get("subject"):
                return self._refuse(h, 422, "Resend email without from, to or subject")
            item = self.add("emails", {"via": "resend", "from": msg.get("from"), "to": msg.get("to"),
                                       "subject": str(msg.get("subject"))[:200], "has_text": bool(msg.get("text"))})
            return h._send(200, {"id": "standin-" + str(int(item["at"] * 1000))})
        if path.startswith("/whatsapp/") and path.endswith("/messages"):
            if h.headers.get("Authorization", "") != "Bearer " + self.keys["WHATSAPP_TOKEN"]:
                return self._refuse(h, 401, "WhatsApp call without the access token")
            if f"/{self.keys['WHATSAPP_PHONE_NUMBER_ID']}/" not in path:
                return self._refuse(h, 400, "WhatsApp call to the wrong phone number id")
            try:
                msg = json.loads(body or b"{}")
            except ValueError:
                return self._refuse(h, 400, "WhatsApp message that is not JSON")
            if msg.get("messaging_product") != "whatsapp" or not msg.get("to"):
                return self._refuse(h, 400, "WhatsApp message without messaging_product or to")
            item = self.add("whatsapp", {"to": msg.get("to"), "type": msg.get("type"),
                                         "template": (msg.get("template") or {}).get("name")})
            return h._send(200, {"messaging_product": "whatsapp", "contacts": [{"wa_id": msg.get("to")}],
                                 "messages": [{"id": "wamid.standin" + str(int(item["at"] * 1000))}]})
        if path.startswith("/pay/"):
            return self._pay(h, path.rsplit("/", 1)[-1], body)
        return h._send(404, {"error": {"message": "the stand-in doesn't know " + path}})

    # ------------------------------------------------------------ Stripe
    def _stripe_auth(self, h):
        auth = h.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                auth = "Bearer " + base64.b64decode(auth[6:]).decode().split(":")[0]
            except Exception:
                return False
        return auth == "Bearer " + self.keys["STRIPE_SECRET_KEY"]

    def _stripe_create(self, h, body):
        if "stripe" not in self.providers:
            return self._refuse(h, 404, "Stripe was not chosen for this app")
        if not self._stripe_auth(h):
            return self._refuse(h, 401, "Stripe call without the secret key")
        form = urllib.parse.parse_qs(body.decode(errors="replace"))
        f = lambda k: (form.get(k) or [None])[0]
        if not f("success_url"):
            return self._refuse(h, 400, "Stripe Checkout Session without success_url")
        amount, i = 0, 0
        while f(f"line_items[{i}][quantity]") or f(f"line_items[{i}][price_data][unit_amount]"):
            try:
                amount += int(f(f"line_items[{i}][price_data][unit_amount]") or 0) * int(f(f"line_items[{i}][quantity]") or 1)
            except ValueError:
                return self._refuse(h, 400, "Stripe line item with an amount that is not a whole number")
            i += 1
        if amount <= 0:
            return self._refuse(h, 400, "Stripe Checkout Session with no amount")
        p = self.add("payments", {"service": "stripe", "id": "cs_test_" + secrets.token_hex(12), "amount": amount,
                                  "currency": f("line_items[0][price_data][currency]") or "usd",
                                  "description": f("line_items[0][price_data][product_data][name]"),
                                  "reference": f("client_reference_id"), "metadata": {k[9:-1]: v[0] for k, v in form.items()
                                                                                        if k.startswith("metadata[")},
                                  "success_url": f("success_url"), "cancel_url": f("cancel_url"), "paid": False})
        return h._send(200, self._stripe_session(p))

    def _stripe_session(self, p):
        return {"id": p["id"], "object": "checkout.session", "url": f"http://127.0.0.1:{self.port}/pay/{p['id']}",
                "amount_total": p["amount"], "currency": p["currency"], "client_reference_id": p["reference"],
                "metadata": p.get("metadata") or {}, "mode": "payment", "livemode": False,
                "payment_status": "paid" if p["paid"] else "unpaid", "status": "complete" if p["paid"] else "open"}

    # ------------------------------------------------------------ Razorpay
    def _razorpay_auth(self, h):
        want = "Basic " + base64.b64encode(f"{self.keys['RAZORPAY_KEY_ID']}:{self.keys['RAZORPAY_KEY_SECRET']}".encode()).decode()
        return h.headers.get("Authorization", "") == want

    def _razorpay_create(self, h, body):
        if "razorpay" not in self.providers:
            return self._refuse(h, 404, "Razorpay was not chosen for this app")
        if not self._razorpay_auth(h):
            return self._refuse(h, 401, "Razorpay call without the key id and secret")
        try:
            req = json.loads(body or b"{}")
        except ValueError:
            return self._refuse(h, 400, "Razorpay payment link that is not JSON")
        if not isinstance(req.get("amount"), int) or req["amount"] <= 0:
            return self._refuse(h, 400, "Razorpay payment link without a whole-number amount in paise")
        if not req.get("callback_url"):
            return self._refuse(h, 400, "Razorpay payment link without callback_url")
        p = self.add("payments", {"service": "razorpay", "id": "plink_" + secrets.token_hex(7), "amount": req["amount"],
                                  "currency": req.get("currency") or "INR", "description": req.get("description"),
                                  "reference": req.get("reference_id"), "success_url": req["callback_url"],
                                  "cancel_url": req["callback_url"], "paid": False})
        return h._send(200, self._razorpay_link(p))

    def _razorpay_link(self, p):
        return {"id": p["id"], "entity": "payment_link", "amount": p["amount"], "currency": p["currency"],
                "reference_id": p["reference"], "status": "paid" if p["paid"] else "created",
                "short_url": f"http://127.0.0.1:{self.port}/pay/{p['id']}", "description": p.get("description")}

    # ------------------------------------------------------------ the hosted page and the notice
    def _payment(self, pid):
        with self._lock:
            return next((p for p in self.outbox["payments"] if p["id"] == pid), None)

    def _pay(self, h, pid, body):
        p = self._payment(pid)
        if not p:
            return h._send(404, "no such test payment", "text/plain")
        do = (urllib.parse.parse_qs(body.decode(errors="replace")).get("do") or ["pay"])[0]
        if do != "pay":
            return h._send(303, b"", "text/plain", {"Location": p.get("cancel_url") or p["success_url"]})
        with self._lock:
            p["paid"] = True
        self.notify(p)
        target = p["success_url"]
        if p["service"] == "stripe":
            target = target.replace("{CHECKOUT_SESSION_ID}", p["id"])
        else:
            pay_id = "pay_" + secrets.token_hex(7)
            q = {"razorpay_payment_id": pay_id, "razorpay_payment_link_id": p["id"],
                 "razorpay_payment_link_reference_id": p.get("reference") or "",
                 "razorpay_payment_link_status": "paid"}
            q["razorpay_signature"] = hmac.new(self.keys["RAZORPAY_KEY_SECRET"].encode(),
                                               "|".join(q[k] for k in ("razorpay_payment_link_id",
                                                                       "razorpay_payment_link_reference_id",
                                                                       "razorpay_payment_link_status",
                                                                       "razorpay_payment_id")).encode(),
                                               hashlib.sha256).hexdigest()
            target += ("&" if "?" in target else "?") + urllib.parse.urlencode(q)
        return h._send(303, b"", "text/plain", {"Location": target})

    def event_for(self, p):
        if p["service"] == "stripe":
            return {"id": "evt_" + secrets.token_hex(12), "object": "event", "type": "checkout.session.completed",
                    "livemode": False, "created": int(time.time()),
                    "data": {"object": self._stripe_session(p)}}
        return {"entity": "event", "event": "payment_link.paid", "contains": ["payment_link", "payment"],
                "created_at": int(time.time()),
                "payload": {"payment_link": {"entity": self._razorpay_link(p)},
                            "payment": {"entity": {"id": "pay_" + secrets.token_hex(7), "amount": p["amount"],
                                                   "currency": p["currency"], "status": "captured"}}}}

    def notify(self, p, signed=True, event=None):
        """Send the payment's notice to the app's webhook route, signed (or deliberately not). Returns the
        app's HTTP status, or None if the app couldn't be reached."""
        origin = _origin(p.get("success_url"))
        if not origin:
            return None
        ev = event or self.event_for(p)
        body = json.dumps(ev, separators=(",", ":")).encode()
        if p["service"] == "stripe":
            url, sig = origin + "/webhooks/stripe", stripe_signature(self.keys["STRIPE_WEBHOOK_SECRET"], body)
            headers = {"Stripe-Signature": sig if signed else stripe_signature("whsec_wrong" + secrets.token_hex(8), body)}
            name = ev.get("type")
        else:
            url = origin + "/webhooks/razorpay"
            sig = razorpay_signature(self.keys["RAZORPAY_WEBHOOK_SECRET"], body)
            headers = {"X-Razorpay-Signature": sig if signed else razorpay_signature("wrong" + secrets.token_hex(8), body),
                       "X-Razorpay-Event-Id": "evt_" + secrets.token_hex(8)}
            name = ev.get("event")
        code = _post(url, body, headers)
        self.add("notices", {"service": p["service"], "event": name, "answer": code, "signed": signed})
        return code

    def whatsapp_reply(self, app_origin, from_number, text):
        """A customer's WhatsApp reply (e.g. STOP), sent to the app's /webhooks/whatsapp, signed."""
        ev = {"object": "whatsapp_business_account", "entry": [{"id": "0", "changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp", "metadata": {"phone_number_id": self.keys["WHATSAPP_PHONE_NUMBER_ID"]},
            "messages": [{"from": from_number, "id": "wamid.in" + secrets.token_hex(6), "timestamp": str(int(time.time())),
                          "type": "text", "text": {"body": text}}]}}]}]}
        body = json.dumps(ev, separators=(",", ":")).encode()
        code = _post(app_origin.rstrip("/") + "/webhooks/whatsapp", body,
                     {"X-Hub-Signature-256": meta_signature(self.keys["WHATSAPP_APP_SECRET"], body)})
        self.add("notices", {"service": "whatsapp", "event": "message", "answer": code, "signed": True})
        return code


def probe_unsigned(app_origin, services, box=None):
    """Send a payment notice with a WRONG signature to each webhook route the app's services have. Returns
    a list of {"service", "answer", "hole"}; hole is True when the app said 2xx to it."""
    out = []
    provs = appservices.providers(services)
    fake = box or StandIns(services)
    for svc in ("stripe", "razorpay", "cloud"):
        if svc not in provs:
            continue
        if svc == "cloud":
            body = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode()
            code = _post(app_origin.rstrip("/") + "/webhooks/whatsapp", body,
                         {"X-Hub-Signature-256": meta_signature("wrong" + secrets.token_hex(8), body)})
            name = "whatsapp"
        else:
            p = {"service": svc, "id": ("cs_test_" if svc == "stripe" else "plink_") + secrets.token_hex(8),
                 "amount": 100, "currency": "inr", "reference": "probe-" + secrets.token_hex(4), "paid": True,
                 "success_url": app_origin.rstrip("/") + "/"}
            if fake.port is None:
                fake.port = 9
            code = fake.notify(p, signed=False)
            name = svc
        out.append({"service": name, "answer": code, "hole": bool(code and 200 <= code < 300)})
    return out


# ---------------------------------------------------------------- per-run registry, read by runcheck
def register(workspace, box):
    with _ACTIVE_LOCK:
        _ACTIVE[os.path.realpath(workspace)] = box


def unregister(workspace):
    with _ACTIVE_LOCK:
        box = _ACTIVE.pop(os.path.realpath(workspace), None)
    if box:
        box.stop()
    return box


def active(workspace):
    if not workspace:
        return None
    with _ACTIVE_LOCK:
        return _ACTIVE.get(os.path.realpath(workspace))


def env_for(workspace):
    """The stand-ins' environment for code run in this workspace, or {} when none are running for it."""
    box = active(workspace)
    return box.env() if box else {}

