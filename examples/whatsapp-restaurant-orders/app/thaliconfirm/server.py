"""HTTP layer (stdlib). Run: python3 -m thaliconfirm.server  (from the app/ folder).

Env: DB_PATH (default thaliconfirm.db), PORT (8080), WA_VERIFY_TOKEN, WA_APP_SECRET,
IVR_WEBHOOK_TOKEN, OWNER_TOKEN, DEV=1 (allow missing secrets locally) (Bearer token for dashboard/owner/task endpoints;
required in production because those return customer phones and addresses), SWEEP_SECONDS (60). Uses fake providers until real adapters are added."""
import hashlib
import html
import hmac
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .db import connect
from datetime import datetime

from .orders import IST, Engine
from .providers import FakeVoice, FakeWhatsApp

LOCK = threading.Lock()  # one sqlite connection; serialise engine calls


def valid_meta_signature(secret, body, header):
    if not secret:
        return True  # dev mode; set WA_APP_SECRET in production
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")


def handle_whatsapp_payload(engine, payload):
    """Walk Meta's webhook shape: entry[].changes[].value.{metadata,messages[]}."""
    results = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            pnid = value.get("metadata", {}).get("phone_number_id")
            for msg in value.get("messages", []):
                frm = "+" + msg.get("from", "").lstrip("+")
                if msg.get("type") == "text":
                    results.append(engine.handle_text(pnid, frm, msg["text"]["body"]))
                elif msg.get("type") == "interactive":
                    reply = msg["interactive"].get("button_reply", {})
                    results.append(engine.handle_button(pnid, frm, reply.get("id", "")))
    return results


def render_orders_html(orders, date):
    rows = []
    for o in orders:
        items = ", ".join(f"{i['qty']} x {html.escape(i['name'])}" for i in o["items"])
        flag = " style='background:#fff3cd'" if o["needs_attention"] else ""
        rows.append(f"<tr{flag}><td>#{o['id']}</td><td>{html.escape(o['status'])}</td><td>{items}</td>"
                    f"<td>Rs {o['total_paise'] // 100} {o['payment_mode'].upper()}</td>"
                    f"<td>{html.escape(o['phone'] or '')}<br>{html.escape(o['address'] or '')}</td></tr>")
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<meta http-equiv=refresh content=30><title>Orders</title>"
            "<style>body{font-family:sans-serif;margin:12px}table{border-collapse:collapse;width:100%}"
            "td,th{border-bottom:1px solid #ddd;padding:6px;font-size:14px;text-align:left}</style>"
            f"<h3>Orders {date} (IST)</h3><p>Yellow = not confirmed yet. Refreshes every 30 s.</p>"
            "<table><tr><th>#</th><th>Status</th><th>Items</th><th>Total</th><th>Customer</th></tr>"
            + "".join(rows) + "</table>")


def make_handler(engine):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(n) if n else b""

        def log_message(self, *args):
            pass

        def _owner_ok(self):
            token = os.environ.get("OWNER_TOKEN")
            if not token:
                return True  # dev mode
            return hmac.compare_digest("Bearer " + token, self.headers.get("Authorization", ""))

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/webhooks/whatsapp":  # Meta verification handshake
                token = os.environ.get("WA_VERIFY_TOKEN")
                if token and q.get("hub.verify_token", [""])[0] == token:
                    data = q.get("hub.challenge", [""])[0].encode()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(data)
                    return
                return self._json(403, {"error": "verify token mismatch"})
            m = re.fullmatch(r"/restaurants/(\d+)/orders/view", u.path)
            if m:  # owner's phone browser: token in ?key= because a link can't send headers
                token = os.environ.get("OWNER_TOKEN")
                if token and not hmac.compare_digest(token, q.get("key", [""])[0]):
                    return self._json(401, {"error": "key required"})
                date = datetime.now(IST).strftime("%Y-%m-%d")
                with LOCK:
                    page = render_orders_html(engine.orders_for(int(m.group(1)), date), date).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
                return
            m = re.fullmatch(r"/restaurants/(\d+)/orders", u.path)
            if m:
                if not self._owner_ok():
                    return self._json(401, {"error": "owner token required"})
                date = q.get("date", [datetime.now(IST).strftime("%Y-%m-%d")])[0]
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
                    return self._json(400, {"error": "date must be YYYY-MM-DD"})
                with LOCK:
                    return self._json(200, {"orders": engine.orders_for(int(m.group(1)), date)})
            self._json(404, {"error": "not found"})

        def do_POST(self):
            u = urlparse(self.path)
            raw = self._body()
            try:
                payload = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "invalid json"})
            if u.path == "/webhooks/whatsapp":
                if not valid_meta_signature(os.environ.get("WA_APP_SECRET"), raw,
                                            self.headers.get("X-Hub-Signature-256")):
                    return self._json(401, {"error": "bad signature"})
                with LOCK:
                    return self._json(200, {"results": handle_whatsapp_payload(engine, payload)})
            if u.path == "/webhooks/ivr":
                token = os.environ.get("IVR_WEBHOOK_TOKEN")
                if token and not hmac.compare_digest(token, self.headers.get("X-Ivr-Token", "")):
                    return self._json(401, {"error": "bad token"})
                try:
                    oid = int(payload["order_id"])
                except (KeyError, TypeError, ValueError):
                    return self._json(400, {"error": "order_id required"})
                with LOCK:
                    res = engine.handle_ivr(oid, digit=payload.get("digit"),
                                            no_answer=bool(payload.get("no_answer")))
                return self._json(200 if res["ok"] else 409, res)
            if (u.path == "/tasks/escalate" or u.path.startswith("/orders/")) and not self._owner_ok():
                return self._json(401, {"error": "owner token required"})
            if u.path == "/tasks/escalate":
                with LOCK:
                    return self._json(200, engine.sweep())
            m = re.fullmatch(r"/orders/(\d+)/status", u.path)
            if m:
                with LOCK:
                    res = engine.advance(int(m.group(1)), payload.get("status", ""))
                return self._json(200 if res["ok"] else 409, res)
            self._json(404, {"error": "not found"})

    return Handler


def sweep_loop(engine, seconds):
    while True:
        time.sleep(seconds)
        with LOCK:
            engine.sweep()


REQUIRED_SECRETS = ("WA_APP_SECRET", "OWNER_TOKEN", "IVR_WEBHOOK_TOKEN")


def main():
    missing = [k for k in REQUIRED_SECRETS if not os.environ.get(k)]
    if missing and os.environ.get("DEV") != "1":
        raise SystemExit(f"Refusing to start: set {', '.join(missing)} (or DEV=1 for local testing).")
    conn = connect(os.environ.get("DB_PATH", "thaliconfirm.db"), seed=True)
    engine = Engine(conn, FakeWhatsApp(), FakeVoice())
    threading.Thread(target=sweep_loop, args=(engine, int(os.environ.get("SWEEP_SECONDS", 60))),
                     daemon=True).start()
    port = int(os.environ.get("PORT", 8080))
    print(f"ThaliConfirm listening on :{port} (fake WhatsApp/voice providers)")
    ThreadingHTTPServer(("0.0.0.0", port), make_handler(engine)).serve_forever()


if __name__ == "__main__":
    main()
