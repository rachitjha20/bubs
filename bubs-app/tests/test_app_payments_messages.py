"""Payments, email and WhatsApp in the apps Bubs builds (2.0.0b54).

Aditya chose (30 Dec 2026) that apps Bubs builds can take payments and send real emails and WhatsApp
messages. Stripe is invite-only for new Indian businesses, so Razorpay is offered too. Covered here,
offline (nothing leaves this computer):

1. the technology card asks which services, with answers picked from the request's words;
2. every role is told the safe pattern (hosted pages, signed notices, keys from the environment only);
3. keys are kept outside the workspace, never shown again, checked by shape per mode, and a service goes
   live only by the person's own press, with words, once it has live keys and a public address;
4. the AI's file tools can't open .env files;
5. local stand-ins answer like Stripe, Razorpay, Resend, SMTP and the Cloud API, send correctly signed
   notices, and a webhook route that accepts a wrongly signed one is caught;
6. the code check finds keys in code, unsigned webhooks, paid-from-the-return-page and own card fields;
7. the web API never returns a key.
"""
import base64
import hashlib
import hmac
import json
import re
import os
import shutil
import smtplib
import stat
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bubs_core import BubsError, appsecrets, appservices, runcheck, standins, tech
from bubs_core import tools as T

try:
    from fastapi.testclient import TestClient
    HAVE_WEB = True
except ImportError:      # pragma: no cover
    HAVE_WEB = False

CAFE = ("help me make an cafe management system with qr menues, backend admin panel, frontend pages with all "
        "the necessary pages including whatsapp, order system payment gateway")
# Key-shaped strings built by joining, so push protection doesn't take them for real keys.
LIVE_STRIPE = "sk_" + "live_" + "a1B2c3D4e5F6g7H8i9J0"
TEST_STRIPE = "sk_" + "test_" + "a1B2c3D4e5F6g7H8i9J0"
LIVE_RZP = "rzp_" + "live_" + "AbCdEf123456"
TEST_RZP = "rzp_" + "test_" + "AbCdEf123456"


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bubs-pm-")
        self.old = {k: os.environ.get(k) for k in ("BUBS_HOME", "BUBS_APP_SECRETS_FILE")}
        os.environ["BUBS_HOME"] = os.path.join(self.tmp, "home")
        os.environ["BUBS_APP_SECRETS_FILE"] = "1"

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)


class TheQuestion(unittest.TestCase):
    def test_the_cafe_request_gets_payments_email_and_a_whatsapp_link(self):
        rec = appservices.recommend(CAFE)
        self.assertIn(rec["payments"], ("razorpay", "stripe"))
        self.assertEqual(rec["email"], "resend")
        self.assertEqual(rec["whatsapp"], "link")

    def test_named_services_win(self):
        self.assertEqual(appservices.recommend("a shop with Stripe")["payments"], "stripe")
        self.assertEqual(appservices.recommend("a shop taking UPI")["payments"], "razorpay")
        self.assertEqual(appservices.recommend("razorpay and stripe checkout")["payments"], "both")
        self.assertEqual(appservices.recommend("a shop in Mumbai with payments")["payments"], "razorpay")
        self.assertEqual(appservices.recommend("send whatsapp order updates")["whatsapp"], "cloud")
        self.assertEqual(appservices.recommend("emails through our smtp")["email"], "smtp")
        self.assertIsNone(appservices.named_in("a portfolio website"))

    def test_the_card_has_a_services_part_with_one_recommended_option_each(self):
        q = tech.question(CAFE, lambda t: False, False)
        part = q["services"]
        self.assertEqual([p["id"] for p in part["parts"]], ["payments", "email", "whatsapp"])
        for p in part["parts"]:
            self.assertEqual(sum(1 for o in p["options"] if o["recommended"]), 1, p)
        self.assertIn("test mode", part["note"])

    def test_the_answer_is_kept_with_the_technology_and_saved_on_the_project(self):
        rec = tech.from_choice({"choice": "node-sqlite", "services": {"payments": "razorpay", "email": "resend"}})
        self.assertEqual(rec["services"], {"payments": "razorpay", "email": "resend", "whatsapp": "none"})
        saved = tech.check_saved(rec)
        self.assertEqual(saved["services"]["payments"], "razorpay")
        with self.assertRaises(BubsError):
            tech.from_choice({"choice": "node-sqlite", "services": {"payments": "paypal"}})
        with self.assertRaises(BubsError):
            appservices.check({"fax": "yes"})
        self.assertNotIn("services", tech.from_choice({"choice": "node-sqlite", "services": {"payments": "none"}}))

    def test_a_request_that_names_the_technology_still_gets_its_services(self):
        kind, t, _ = tech.resolve("build a cafe ordering app in Django with a payment gateway and whatsapp")
        self.assertEqual(kind, "use")
        self.assertEqual(t["id"], "django")
        self.assertNotEqual(t["services"]["payments"], "none")
        self.assertEqual(t["services"]["whatsapp"], "link")

    def test_a_project_answer_is_used_again(self):
        proj = {"id": "node-sqlite", "label": "Node.js + Express + SQLite", "parts": [],
                "services": {"payments": "stripe", "email": "none", "whatsapp": "none"}}
        kind, t, _ = tech.resolve("make a shop", project=proj)
        self.assertEqual(t["services"]["payments"], "stripe")


class TheBrief(unittest.TestCase):
    def test_every_role_is_told_the_safe_pattern(self):
        t = tech.from_choice({"choice": "node-sqlite",
                              "services": {"payments": "both", "email": "resend", "whatsapp": "cloud"}})
        b = tech.brief(t)
        for want in ("hosted page", "ONLY when the signed notice", "RAW", "constant-time", "STRIPE_API_BASE",
                     "RAZORPAY_API_BASE", "Stripe-Signature", "X-Razorpay-Signature", "X-Hub-Signature-256",
                     "UNTICKED", "never write a .env file", "WHATSAPP_TEMPLATES.md", "300 seconds", ".env.example",
                     "User-Agent", "WHATSAPP_VERIFY_TOKEN", "/v25.0/"):
            self.assertIn(want, b)
        self.assertIn("SERVICES", tech.captain_rule(t))

    def test_no_services_no_brief(self):
        self.assertNotIn("SERVICES", tech.brief(tech.from_choice({"choice": "node-sqlite"})))
        self.assertEqual(appservices.brief(None), "")


class EnvFilesAreClosed(unittest.TestCase):
    def test_the_file_tools_refuse_env_files_but_not_the_example(self):
        from bubs_core.db import Database
        tmp = tempfile.mkdtemp()
        try:
            db = Database(os.path.join(tmp, "b.db"))
            reg = T.Registry(db, mode="full")
            ws = os.path.join(tmp, "ws")
            T.builtin(reg, ws)
            with open(os.path.join(ws, ".env"), "w") as f:
                f.write("STRIPE_SECRET_KEY=" + TEST_STRIPE)
            out = reg.call("read_file", {"path": ".env"})
            self.assertIn("can't open it", out.get("error", ""))
            self.assertNotIn(TEST_STRIPE, json.dumps(out))
            self.assertIn("error", reg.call("write_file", {"path": ".env.local", "content": "X=1"}))
            self.assertIn("result", reg.call("write_file", {"path": ".env.example", "content": "STRIPE_SECRET_KEY=\n"}))
            for name in (".env", ".env.local", "config/.env.production"):
                with self.assertRaises(PermissionError):
                    T._not_secrets(name)
            self.assertEqual(T._not_secrets(".env.example"), ".env.example")
            self.assertEqual(T._not_secrets("src/env.js"), "src/env.js")
            db.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class KeyStore(Home):
    def test_keys_are_kept_outside_the_workspace_owner_only_and_never_shown(self):
        v = appsecrets.set_keys("p1", "stripe", "test", {"STRIPE_SECRET_KEY": TEST_STRIPE,
                                                        "STRIPE_WEBHOOK_SECRET": "whsec_" + "x" * 20})
        path = os.path.join(os.environ["BUBS_HOME"], "app-secrets", "p1.json")
        self.assertTrue(os.path.isfile(path))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        text = json.dumps(v)
        self.assertNotIn(TEST_STRIPE, text)
        shown = v["providers"][0]["keys"]["test"][0]["shown"]
        self.assertTrue(shown.startswith("sk_test_") and shown.endswith(TEST_STRIPE[-4:]))

    def test_a_key_must_fit_its_mode(self):
        with self.assertRaisesRegex(BubsError, "live key"):
            appsecrets.set_keys("p1", "stripe", "test", {"STRIPE_SECRET_KEY": LIVE_STRIPE})
        with self.assertRaisesRegex(BubsError, "test key"):
            appsecrets.set_keys("p1", "razorpay", "live", {"RAZORPAY_KEY_ID": TEST_RZP})
        with self.assertRaises(BubsError):
            appsecrets.set_keys("p1", "stripe", "test", {"RAZORPAY_KEY_ID": TEST_RZP})
        with self.assertRaises(BubsError):
            appsecrets.set_keys("p1", "resend", "test", {"EMAIL_FROM": "not an address"})
        with self.assertRaises(BubsError):
            appsecrets.set_keys("p1", "stripe", "test", {"STRIPE_SECRET_KEY": TEST_STRIPE + "\nX=1"})
        with self.assertRaises(BubsError):
            appsecrets.set_keys("../evil", "stripe", "test", {"STRIPE_SECRET_KEY": TEST_STRIPE})

    def test_going_live_is_the_persons_own_press_once_ready(self):
        appsecrets.set_keys("p1", "razorpay", "test", {"RAZORPAY_KEY_ID": TEST_RZP, "RAZORPAY_KEY_SECRET": "s" * 20,
                                                       "RAZORPAY_WEBHOOK_SECRET": "w" * 20})
        with self.assertRaisesRegex(BubsError, "live keys missing"):
            appsecrets.go_live("p1", "razorpay", appsecrets.CONFIRM, True)
        appsecrets.set_keys("p1", "razorpay", "live", {"RAZORPAY_KEY_ID": LIVE_RZP, "RAZORPAY_KEY_SECRET": "L" * 20,
                                                       "RAZORPAY_WEBHOOK_SECRET": "W" * 20})
        with self.assertRaisesRegex(BubsError, "public address"):
            appsecrets.go_live("p1", "razorpay", appsecrets.CONFIRM, True)
        appsecrets.set_public_url("p1", "https://cafe.fly.dev")
        with self.assertRaises(BubsError):
            appsecrets.go_live("p1", "razorpay", "yes", True)
        with self.assertRaises(BubsError):
            appsecrets.go_live("p1", "razorpay", appsecrets.CONFIRM, False)
        # Before the press, publishing gets the TEST keys only.
        vals = appsecrets.values("p1")
        self.assertEqual(vals["RAZORPAY_KEY_ID"], (TEST_RZP, "test"))
        self.assertEqual(appsecrets.modes("p1"), {"payments": "test"})
        v = appsecrets.go_live("p1", "razorpay", appsecrets.CONFIRM, True)
        self.assertEqual(v["providers"][0]["mode"], "live")
        self.assertEqual(v["providers"][0]["webhook"], "https://cafe.fly.dev/webhooks/razorpay")
        self.assertEqual(appsecrets.values("p1")["RAZORPAY_KEY_ID"], (LIVE_RZP, "live"))
        self.assertEqual(appsecrets.modes("p1"), {"payments": "live"})
        # Taking a live key away drops back to test; so does the button.
        appsecrets.set_keys("p1", "razorpay", "live", {"RAZORPAY_KEY_SECRET": ""})
        self.assertEqual(appsecrets.modes("p1"), {"payments": "test"})
        appsecrets.back_to_test("p1", "razorpay")
        self.assertEqual(appsecrets.values("p1")["RAZORPAY_KEY_ID"][1], "test")

    def test_public_address_must_be_https_and_forget_removes_everything(self):
        with self.assertRaises(BubsError):
            appsecrets.set_public_url("p1", "http://cafe.example")
        appsecrets.set_keys("p1", "link", "live", {"WHATSAPP_NUMBER": "+91 98765 43210"})
        self.assertEqual(appsecrets.view("p1")["providers"][0]["mode"], "on")
        self.assertIn("+91 98765 43210", appsecrets.secret_values("p1") + [appsecrets.values("p1")["WHATSAPP_NUMBER"][0]])
        appsecrets.forget("p1")
        self.assertEqual(appsecrets.values("p1"), {})


# ---------------------------------------------------------------- a tiny app, good or careless
def make_app(box, careful=True):
    """A shop server that follows the brief (careful) or marks anything paid (careless)."""
    env = box.env()
    orders = {}
    seen = set()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=b"ok", loc=None):
            self.send_response(code)
            if loc:
                self.send_header("Location", loc)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            me = f"http://127.0.0.1:{self.server.server_address[1]}"
            if self.path == "/buy/stripe":
                orders["o1"] = "unpaid"
                form = urllib.parse.urlencode({"mode": "payment", "client_reference_id": "o1",
                                               "line_items[0][price_data][currency]": "inr",
                                               "line_items[0][price_data][unit_amount]": "25000",
                                               "line_items[0][price_data][product_data][name]": "Coffee",
                                               "line_items[0][quantity]": "2",
                                               "success_url": me + "/thanks?session_id={CHECKOUT_SESSION_ID}",
                                               "cancel_url": me + "/cart"}).encode()
                req = urllib.request.Request(env["STRIPE_API_BASE"] + "/v1/checkout/sessions", data=form,
                                             headers={"Authorization": "Bearer " + env["STRIPE_SECRET_KEY"]})
                with urllib.request.urlopen(req) as r:
                    return self._send(303, loc=json.loads(r.read())["url"])
            if self.path == "/buy/razorpay":
                orders["o2"] = "unpaid"
                auth = base64.b64encode(f"{env['RAZORPAY_KEY_ID']}:{env['RAZORPAY_KEY_SECRET']}".encode()).decode()
                req = urllib.request.Request(env["RAZORPAY_API_BASE"] + "/v1/payment_links", data=json.dumps(
                    {"amount": 49900, "currency": "INR", "reference_id": "o2", "callback_url": me + "/paid",
                     "callback_method": "get"}).encode(), headers={"Authorization": "Basic " + auth,
                                                                   "Content-Type": "application/json"})
                with urllib.request.urlopen(req) as r:
                    return self._send(303, loc=json.loads(r.read())["short_url"])
            if self.path == "/webhooks/stripe":
                if careful:
                    parts = dict(p.split("=", 1) for p in self.headers.get("Stripe-Signature", "").split(",") if "=" in p)
                    want = hmac.new(env["STRIPE_WEBHOOK_SECRET"].encode(), parts.get("t", "").encode() + b"." + raw,
                                    hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(want, parts.get("v1", "")):
                        return self._send(400, b"bad signature")
                ev = json.loads(raw)
                if ev["id"] in seen:
                    return self._send(200)
                seen.add(ev["id"])
                orders[ev["data"]["object"]["client_reference_id"]] = "paid"
                return self._send(200)
            if self.path == "/webhooks/razorpay":
                if careful:
                    want = hmac.new(env["RAZORPAY_WEBHOOK_SECRET"].encode(), raw, hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(want, self.headers.get("X-Razorpay-Signature", "")):
                        return self._send(400, b"bad signature")
                ev = json.loads(raw)
                orders[ev["payload"]["payment_link"]["entity"]["reference_id"]] = "paid"
                return self._send(200)
            self._send(404)

        def do_GET(self):
            self._send(200, b"thanks")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, orders


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def post(url, data=b""):
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        r = opener.open(urllib.request.Request(url, data=data, method="POST"))
        return r.status, r.headers.get("Location")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location")


class StandInsWork(unittest.TestCase):
    def test_a_whole_stripe_and_razorpay_checkout_with_signed_notices(self):
        with standins.StandIns({"payments": "both", "email": "none", "whatsapp": "none"}) as box:
            srv, orders = make_app(box)
            try:
                me = f"http://127.0.0.1:{srv.server_address[1]}"
                code, pay_page = post(me + "/buy/stripe")
                self.assertEqual(code, 303)
                self.assertIn(f"127.0.0.1:{box.port}/pay/cs_test_", pay_page)
                with urllib.request.urlopen(pay_page) as r:
                    self.assertIn(b"No real money moves", r.read())
                self.assertEqual(orders["o1"], "unpaid")         # coming back alone never pays
                code, back = post(pay_page, b"do=pay")
                self.assertEqual(code, 303)
                self.assertTrue(back.startswith(me + "/thanks?session_id=cs_test_"))
                self.assertEqual(orders["o1"], "paid")
                code, pay_page = post(me + "/buy/razorpay")
                code, back = post(pay_page, b"do=pay")
                self.assertIn("razorpay_payment_link_status=paid", back)
                self.assertIn("razorpay_signature=", back)
                self.assertEqual(orders["o2"], "paid")
                rep = box.report()
                self.assertEqual((rep["payments_created"], rep["payments_paid"]), (2, 2))
                self.assertEqual([n["answer"] for n in rep["notices"]], [200, 200])
                # A careful app refuses a wrongly signed notice.
                probes = standins.probe_unsigned(me, box.services, box=box)
                self.assertEqual([p["hole"] for p in probes], [False, False])
                self.assertEqual({p["answer"] for p in probes}, {400})
            finally:
                srv.shutdown()

    def test_a_careless_app_is_caught_by_the_unsigned_probe(self):
        with standins.StandIns({"payments": "stripe"}) as box:
            srv, _ = make_app(box, careful=False)
            try:
                probes = standins.probe_unsigned(f"http://127.0.0.1:{srv.server_address[1]}", box.services, box=box)
                self.assertTrue(probes[0]["hole"])
            finally:
                srv.shutdown()

    def test_calls_without_the_key_are_refused_and_recorded(self):
        with standins.StandIns({"payments": "stripe"}) as box:
            env = box.env()
            req = urllib.request.Request(env["STRIPE_API_BASE"] + "/v1/checkout/sessions", data=b"success_url=x",
                                         headers={"Authorization": "Bearer sk_" + "test_wrong"})
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 401)
            self.assertIn("without the secret key", box.report()["refused"][0])
            self.assertNotIn("RAZORPAY_KEY_ID", env)        # only the chosen services

    def test_email_through_resend_and_smtp_and_whatsapp_through_the_cloud_api(self):
        with standins.StandIns({"payments": "none", "email": "smtp", "whatsapp": "cloud"}) as box:
            env = box.env()
            u = urllib.parse.urlsplit(env["SMTP_URL"])
            with smtplib.SMTP(u.hostname, u.port, timeout=5) as s:
                s.login(u.username, u.password)
                s.sendmail("orders@shop.example", ["guest@example.com"], "Subject: Order 7\r\n\r\nThanks")
            self.assertEqual(box.report()["emails"], 1)
            url = f"{env['WHATSAPP_API_BASE']}/v25.0/{env['WHATSAPP_PHONE_NUMBER_ID']}/messages"
            req = urllib.request.Request(url, data=json.dumps({"messaging_product": "whatsapp", "to": "919800000000",
                                                               "type": "template", "template": {"name": "order_ready"}}).encode(),
                                         headers={"Authorization": "Bearer " + env["WHATSAPP_TOKEN"],
                                                  "Content-Type": "application/json"})
            with urllib.request.urlopen(req) as r:
                self.assertIn("wamid.", r.read().decode())
            self.assertEqual(box.report()["whatsapp"], 1)
        with standins.StandIns({"email": "resend"}) as box:
            env = box.env()
            req = urllib.request.Request(env["RESEND_API_BASE"] + "/emails", data=json.dumps(
                {"from": env["EMAIL_FROM"], "to": ["a@example.com"], "subject": "Hi", "text": "x"}).encode(),
                headers={"Authorization": "Bearer " + env["RESEND_API_KEY"], "Content-Type": "application/json"})
            with urllib.request.urlopen(req):
                pass
            self.assertEqual(box.report()["emails"], 1)
            # The real Resend refuses a call without a User-Agent (403, error 1010); so does the stand-in.
            import http.client
            u = urllib.parse.urlsplit(env["RESEND_API_BASE"])
            c = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
            c.putrequest("POST", u.path + "/emails", skip_accept_encoding=True)
            body = json.dumps({"from": env["EMAIL_FROM"], "to": ["a@example.com"], "subject": "Hi"}).encode()
            for k, v in (("Authorization", "Bearer " + env["RESEND_API_KEY"]), ("Content-Type", "application/json"),
                         ("Content-Length", str(len(body)))):
                c.putheader(k, v)
            c.endheaders(body)
            self.assertEqual(c.getresponse().status, 403)
            c.close()
            self.assertEqual(box.report()["emails"], 1)
            self.assertIn("User-Agent", box.report()["refused"][-1])

    def test_runcheck_gives_the_app_the_stand_ins_only_for_its_run(self):
        ws = tempfile.mkdtemp()
        try:
            self.assertEqual(runcheck._standins(ws), {})
            box = standins.StandIns({"payments": "razorpay"}).start()
            standins.register(ws, box)
            env = runcheck._standins(ws, "http://127.0.0.1:5555")
            self.assertTrue(env["RAZORPAY_API_BASE"].startswith("http://127.0.0.1:"))
            self.assertTrue(env["RAZORPAY_KEY_ID"].startswith("rzp_test_"))
            self.assertEqual(env["APP_PUBLIC_URL"], "http://127.0.0.1:5555")
            standins.unregister(ws)
            self.assertEqual(runcheck._standins(ws), {})
        finally:
            shutil.rmtree(ws, ignore_errors=True)


class CodeCheck(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def write(self, rel, text):
        p = os.path.join(self.ws, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def test_careless_payment_code_is_found(self):
        self.write("server.js", "const key = '" + LIVE_STRIPE + "';\n"
                   "app.post('/webhooks/stripe', (req, res) => { markPaid(req.body.data.object.client_reference_id); });\n"
                   "const amount = req.body.price;\nconst s = { unit_amount: req.body.price };\n"
                   "if (req.query.payment_status === 'paid') { order.status = 'paid' }\n")
        self.write("public/pay.html", '<input name="card_number"> <input id="cvv">')
        self.write("web/env.js", "const k = process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY;")
        found = " | ".join(appservices.scan(self.ws))
        for want in ("key written in the code", "nothing checks its signature", "card number", "NEXT_PUBLIC_STRIPE",
                     "from what the page sent", "return page"):
            self.assertIn(want, found)

    def test_a_careful_app_passes_and_plain_compare_is_named(self):
        self.write("server.js", "app.post('/webhooks/razorpay', express.raw({type:'*/*'}), (req, res) => {\n"
                   " const sig = req.get('X-Razorpay-Signature');\n"
                   " const want = crypto.createHmac('sha256', process.env.RAZORPAY_WEBHOOK_SECRET).update(req.body).digest('hex');\n"
                   " if (!crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(want))) return res.sendStatus(400);\n});\n")
        self.assertEqual(appservices.scan(self.ws), [])
        self.write("server.js", "app.post('/webhooks/razorpay', (req, res) => { const s = req.get('X-Razorpay-Signature');"
                   " if (crypto.createHmac('sha256', k).update(req.body).digest('hex') == s) ok(); });")
        self.assertIn("plain ==", " ".join(appservices.scan(self.ws)))

    def test_whatsapp_sends_need_a_consent_check(self):
        self.write("wa.js", "fetch((process.env.WHATSAPP_API_BASE||'https://graph.facebook.com') + '/v25.0/1/messages',"
                   " {body: JSON.stringify({messaging_product: 'whatsapp', to})})")
        self.assertIn("consent", " ".join(appservices.scan(self.ws)))
        self.write("wa.js", "if (!customer.whatsapp_consent) return;\nfetch(process.env.WHATSAPP_API_BASE + '/v25.0/1/messages',"
                   " {body: JSON.stringify({messaging_product: 'whatsapp', to})})")
        self.assertEqual(appservices.scan(self.ws), [])

    def test_tests_examples_and_dependencies_are_skipped(self):
        self.write("node_modules/x/index.js", "const k = '" + LIVE_STRIPE + "'")
        self.write("server.test.js", "const k = '" + LIVE_STRIPE + "'")
        self.assertEqual(appservices.scan(self.ws), [])


@unittest.skipUnless(HAVE_WEB, "web extra not installed")
class ServicesApi(Home):
    def setUp(self):
        super().setUp()
        from bubs_app.server import create_app
        self.app = create_app(token="t0k", person="p-t0k")
        self.b = self.app.state.bubs
        self.c = TestClient(self.app)
        self.h = {"x-bubs-token": "t0k", "x-bubs-person": "p-t0k"}

    def tearDown(self):
        self.b.close()
        super().tearDown()

    def call(self, method, path, status=200, **kw):
        r = getattr(self.c, method)(path, headers=self.h, **kw)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def test_keys_can_go_in_before_any_build_picked_the_service(self):
        # Aditya (1 Jan) couldn't find where the Resend key goes: the panel was empty until a build chose it.
        p = self.call("post", "/api/projects", json={"name": "Shop"})
        v = self.call("get", f"/api/projects/{p['id']}/services")
        self.assertEqual(v["providers"], [])
        self.assertEqual(v["names"], appsecrets.NAMES)       # the screens build an empty card from these
        v = self.call("put", f"/api/projects/{p['id']}/services/keys",
                      json={"provider": "resend", "mode": "test", "values": {"EMAIL_FROM": "onboarding@resend.dev"}})
        self.assertEqual([x["id"] for x in v["providers"]], ["resend"])
        # Bubs Desktop's list of key names is the same as the engine's.
        path = os.path.join(os.path.dirname(__file__), "..", "..", "desktop", "src", "services.js")
        if not os.path.exists(path):     # the app's own zip has no desktop/ folder
            self.call("delete", f"/api/projects/{p['id']}")
            return
        js = open(path, encoding="utf-8").read()
        for prov, names in appsecrets.NAMES.items():
            m = re.search(rf"\n  {prov}: \[([^\]]*)\]", js)
            self.assertIsNotNone(m, prov)
            self.assertEqual(re.findall(r'"([A-Z_]+)"', m.group(1)), names, prov)
        self.call("delete", f"/api/projects/{p['id']}")

    def test_keys_go_in_and_never_come_out(self):
        p = self.call("post", "/api/projects", json={"name": "Cafe", "tech": {
            "choice": "node-sqlite", "services": {"payments": "razorpay", "email": "resend", "whatsapp": "link"}}})
        v = self.call("get", f"/api/projects/{p['id']}/services")
        self.assertEqual([x["id"] for x in v["providers"]], ["razorpay", "resend", "link"])
        self.assertEqual(v["chosen"]["payments"], "razorpay")
        v = self.call("put", f"/api/projects/{p['id']}/services/keys",
                      json={"provider": "razorpay", "mode": "test", "values": {"RAZORPAY_KEY_ID": TEST_RZP,
                                                                               "RAZORPAY_KEY_SECRET": "sEcReT" * 4}})
        self.assertNotIn("sEcReT" * 4, json.dumps(v))
        self.call("put", f"/api/projects/{p['id']}/services/keys", 400,
                  json={"provider": "razorpay", "mode": "test", "values": {"RAZORPAY_KEY_ID": LIVE_RZP}})
        self.call("post", f"/api/projects/{p['id']}/services/live", 400,
                  json={"provider": "razorpay", "confirm": "I understand", "tested": True})
        self.assertNotIn("sEcReT", json.dumps(self.call("get", f"/api/projects/{p['id']}")))
        self.call("delete", f"/api/projects/{p['id']}")
        self.assertEqual(appsecrets.values(p["id"]), {})


if __name__ == "__main__":
    unittest.main()
