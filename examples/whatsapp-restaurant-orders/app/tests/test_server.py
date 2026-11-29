import hashlib
import hmac
import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from thaliconfirm.db import connect
from thaliconfirm.orders import Engine
from thaliconfirm.providers import FakeVoice, FakeWhatsApp
from thaliconfirm.server import make_handler


def wa_payload(frm, text=None, button=None):
    msg = {"from": frm.lstrip("+")}
    if text is not None:
        msg.update(type="text", text={"body": text})
    else:
        msg.update(type="interactive", interactive={"type": "button_reply", "button_reply": {"id": button}})
    return {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "DEMO_PHONE_ID_1"},
                                              "messages": [msg]}}]}]}


class ServerTests(unittest.TestCase):
    def setUp(self):
        os.environ["WA_APP_SECRET"] = "s3cret"
        os.environ["OWNER_TOKEN"] = "owner-tok"
        os.environ["IVR_WEBHOOK_TOKEN"] = "ivr-tok"
        self.wa, self.voice = FakeWhatsApp(), FakeVoice()
        self.engine = Engine(connect(":memory:", seed=True), self.wa, self.voice)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.engine))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.engine.db.close()
        for k in ("WA_APP_SECRET", "OWNER_TOKEN", "IVR_WEBHOOK_TOKEN"):
            os.environ.pop(k, None)

    def req(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        r = Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except HTTPError as e:
            return e.code, json.loads(e.read())

    def signed(self, payload):
        raw = json.dumps(payload).encode()
        sig = "sha256=" + hmac.new(b"s3cret", raw, hashlib.sha256).hexdigest()
        return raw, sig

    def post_wa(self, payload, good_sig=True):
        raw, sig = self.signed(payload)
        r = Request(self.base + "/webhooks/whatsapp", data=raw, method="POST",
                    headers={"X-Hub-Signature-256": sig if good_sig else "sha256=bad"})
        try:
            with urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except HTTPError as e:
            return e.code, json.loads(e.read())

    def test_end_to_end_call_escalation(self):
        code, body = self.post_wa(wa_payload("+919000000002", "T1 x2\nCOD\nAddress: 12 MG Road"))
        self.assertEqual(code, 200)
        oid = body["results"][0]["order_id"]
        # force the timeout by back-dating the order
        self.engine.db.execute("UPDATE orders SET created_at = '2000-01-01T00:00:00' WHERE id = ?", (oid,))
        owner = {"Authorization": "Bearer owner-tok"}
        code, body = self.req("POST", "/tasks/escalate", {}, owner)
        self.assertEqual(body["called"], [oid])
        code, body = self.req("POST", "/webhooks/ivr", {"order_id": oid, "digit": "1"}, {"X-Ivr-Token": "ivr-tok"})
        self.assertEqual((code, body["status"]), (200, "confirmed"))
        code, body = self.req("POST", f"/orders/{oid}/status", {"status": "preparing"}, owner)
        self.assertEqual(body["status"], "preparing")

    def test_button_reply_via_webhook(self):
        _, body = self.post_wa(wa_payload("+919000000002", "P1\nAddress: x"))
        oid = body["results"][0]["order_id"]
        _, body = self.post_wa(wa_payload("+919000000002", button=f"confirm:{oid}"))
        self.assertEqual(body["results"][0]["status"], "confirmed")

    def test_auth_rejections(self):
        self.assertEqual(self.post_wa(wa_payload("+91900", "hi"), good_sig=False)[0], 401)
        self.assertEqual(self.req("GET", "/restaurants/1/orders?date=2026-11-29")[0], 401)
        self.assertEqual(self.req("POST", "/tasks/escalate", {})[0], 401)
        self.assertEqual(self.req("POST", "/webhooks/ivr", {"order_id": 1, "digit": "1"})[0], 401)
        code, body = self.req("GET", "/restaurants/1/orders?date=2026-11-29",
                              headers={"Authorization": "Bearer owner-tok"})
        self.assertEqual((code, body), (200, {"orders": []}))

    def test_html_view_needs_key_and_escapes(self):
        self.post_wa(wa_payload("+919000000002", "P1\nAddress: <script>x</script>"))
        self.assertEqual(self.req("GET", "/restaurants/1/orders/view")[0], 401)
        with urlopen(self.base + "/restaurants/1/orders/view?key=owner-tok") as resp:
            page = resp.read().decode()
        self.assertIn("Poha", page)
        self.assertNotIn("<script>x", page)
        self.assertIn("&lt;script&gt;", page)

    def test_main_refuses_without_secrets(self):
        from thaliconfirm import server
        os.environ.pop("OWNER_TOKEN")
        os.environ.pop("DEV", None)
        with self.assertRaises(SystemExit):
            server.main()


if __name__ == "__main__":
    unittest.main()
