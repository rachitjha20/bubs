"""Order engine: parse WhatsApp orders and run the confirmation state machine.

pending_confirmation -> confirmed | cancelled            (WhatsApp button)
pending_confirmation -> calling                          (sweep: timeout + risk rule)
calling -> confirmed | cancelled | unreachable           (IVR keypress / no answer)
confirmed -> preparing -> out_for_delivery -> delivered  (owner)
"""
import re
from datetime import datetime, timedelta, timezone

ITEM_RE = re.compile(r"^\s*([A-Za-z]\d{1,2})\s*(?:[xX*]\s*)?(\d{1,2})?\s*$")
# Typed replies some customers send instead of tapping the button.
YES_WORDS = {w: "confirm" for w in ("yes", "y", "confirm", "ok", "1", "haan", "ha")}
YES_WORDS.update({w: "cancel" for w in ("no", "cancel", "2", "nahi")})
OWNER_FLOW = {"confirmed": "preparing", "preparing": "out_for_delivery",
              "out_for_delivery": "delivered"}


def now_iso(now=None):
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%S")


def rupees(paise):
    return f"Rs {paise // 100}" + (f".{paise % 100:02d}" if paise % 100 else "")


IST = timezone(timedelta(hours=5, minutes=30))


def ist_day_bounds_utc(date):
    """'2026-11-29' (an IST calendar day) -> (start, end) as UTC ISO strings."""
    start = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=IST)
    return now_iso(start.astimezone(timezone.utc)), now_iso((start + timedelta(days=1)).astimezone(timezone.utc))


class OrderError(ValueError):
    pass


def parse_order(text, menu):
    """menu: {CODE: row}. Format, one item per line: 'T1 x2' or 'P1' (qty 1).
    Optional lines: 'COD' / 'UPI', 'Address: ...'. Returns dict or raises OrderError."""
    items, payment, address, unknown = {}, "cod", None, []
    for raw in text.strip().splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low in ("cod", "cash", "cash on delivery"):
            payment = "cod"
            continue
        if low == "upi":
            payment = "upi"
            continue
        if low.startswith(("address:", "addr:")):
            address = line.split(":", 1)[1].strip() or None
            continue
        m = ITEM_RE.match(line)
        if not m:
            unknown.append(line)
            continue
        code, qty = m.group(1).upper(), int(m.group(2) or 1)
        item = menu.get(code)
        if item is None or not item["available"]:
            unknown.append(line)
            continue
        if qty < 1:
            raise OrderError(f"Quantity must be at least 1: {line}")
        items[code] = items.get(code, 0) + qty
    if unknown:
        raise OrderError("Could not read: " + ", ".join(unknown))
    if not items:
        raise OrderError("No items found")
    if not address:
        raise OrderError("Please add a line 'Address: ...'")
    return {"items": items, "payment_mode": payment, "address": address}


class Engine:
    def __init__(self, conn, whatsapp, voice):
        self.db, self.wa, self.voice = conn, whatsapp, voice

    # ---------- helpers ----------
    def _restaurant_by_wa(self, phone_number_id):
        return self.db.execute("SELECT * FROM restaurants WHERE wa_phone_number_id = ?",
                               (phone_number_id,)).fetchone()

    def _menu(self, restaurant_id):
        rows = self.db.execute("SELECT * FROM menu_items WHERE restaurant_id = ?",
                               (restaurant_id,)).fetchall()
        return {r["code"]: r for r in rows}

    def _customer(self, restaurant_id, phone):
        self.db.execute("INSERT OR IGNORE INTO customers (restaurant_id, phone) VALUES (?, ?)",
                        (restaurant_id, phone))
        return self.db.execute("SELECT * FROM customers WHERE restaurant_id = ? AND phone = ?",
                               (restaurant_id, phone)).fetchone()

    def _log(self, restaurant_id, direction, phone, body, now):
        self.db.execute("INSERT INTO messages (restaurant_id, direction, phone, body, created_at) "
                        "VALUES (?, ?, ?, ?, ?)", (restaurant_id, direction, phone, body, now))

    def _send_text(self, rest, to, body, now):
        self.wa.send_text(rest["wa_phone_number_id"], to, body)
        self._log(rest["id"], "out", to, body, now)

    def _menu_text(self, rest):
        lines = [f"{c} - {r['name']} - {rupees(r['price_paise'])}"
                 for c, r in sorted(self._menu(rest["id"]).items()) if r["available"]]
        return (f"Menu of {rest['name']}:\n" + "\n".join(lines) +
                "\n\nTo order, send one item per line, e.g.\nT1 x2\nP1\nCOD\nAddress: <your address>")

    def order(self, order_id):
        return self.db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()

    def _set_status(self, order_id, status, now, via=None):
        if status == "confirmed":
            self.db.execute("UPDATE orders SET status = ?, confirmed_at = ?, confirmed_via = ?, "
                            "updated_at = ? WHERE id = ?", (status, now, via, now, order_id))
            self.db.execute("UPDATE customers SET confirmed_orders = confirmed_orders + 1 "
                            "WHERE id = (SELECT customer_id FROM orders WHERE id = ?)", (order_id,))
        else:
            self.db.execute("UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
                            (status, now, order_id))

    # ---------- inbound WhatsApp ----------
    def handle_text(self, phone_number_id, from_phone, text, now=None):
        now = now_iso(now)
        rest = self._restaurant_by_wa(phone_number_id)
        if rest is None:
            return {"ok": False, "error": "unknown restaurant"}
        self._log(rest["id"], "in", from_phone, text, now)
        cust = self._customer(rest["id"], from_phone)
        cmd = text.strip().lower()
        if cmd in ("menu", "hi", "hello", "hii"):
            self._send_text(rest, from_phone, self._menu_text(rest), now)
            self.db.commit()
            return {"ok": True, "action": "menu"}
        if cmd == "stop calls":
            self.db.execute("UPDATE customers SET opted_out_calls = 1 WHERE id = ?", (cust["id"],))
            self._send_text(rest, from_phone, "Done. We will not call you about orders.", now)
            self.db.commit()
            return {"ok": True, "action": "opted_out_calls"}
        reply = YES_WORDS.get(cmd)
        if reply:
            pending = self.db.execute(
                "SELECT id FROM orders WHERE customer_id = ? AND status IN "
                "('pending_confirmation','calling') ORDER BY id DESC LIMIT 1", (cust["id"],)).fetchone()
            if pending:
                self.db.commit()
                return self.handle_button(phone_number_id, from_phone, f"{reply}:{pending['id']}")
        try:
            parsed = parse_order(text, self._menu(rest["id"]))
        except OrderError as e:
            self._send_text(rest, from_phone, f"Sorry, {e}.\n\n" + self._menu_text(rest), now)
            self.db.commit()
            return {"ok": False, "error": str(e)}
        menu = self._menu(rest["id"])
        total = sum(menu[c]["price_paise"] * q for c, q in parsed["items"].items())
        cur = self.db.execute(
            "INSERT INTO orders (restaurant_id, customer_id, status, payment_mode, total_paise, "
            "address, created_at, updated_at) VALUES (?, ?, 'pending_confirmation', ?, ?, ?, ?, ?)",
            (rest["id"], cust["id"], parsed["payment_mode"], total, parsed["address"], now, now))
        oid = cur.lastrowid
        for code, qty in parsed["items"].items():
            self.db.execute("INSERT INTO order_items (order_id, menu_item_id, qty, unit_price_paise) "
                            "VALUES (?, ?, ?, ?)", (oid, menu[code]["id"], qty, menu[code]["price_paise"]))
        summary = "\n".join(f"{qty} x {menu[c]['name']}" for c, qty in parsed["items"].items())
        body = (f"{rest['name']} - order #{oid}\n{summary}\nTotal: {rupees(total)} "
                f"({parsed['payment_mode'].upper()})\nDeliver to: {parsed['address']}\n\n"
                "Please confirm so we can start cooking. We use your number and address only "
                "for this order. Reply STOP CALLS if you never want a confirmation call.")
        self.wa.send_buttons(rest["wa_phone_number_id"], from_phone, body,
                             [(f"confirm:{oid}", "Confirm"), (f"cancel:{oid}", "Cancel")])
        self._log(rest["id"], "out", from_phone, body, now)
        self.db.commit()
        return {"ok": True, "action": "order_created", "order_id": oid, "total_paise": total}

    def handle_button(self, phone_number_id, from_phone, button_id, now=None):
        now = now_iso(now)
        rest = self._restaurant_by_wa(phone_number_id)
        try:
            action, oid = button_id.split(":", 1)
            oid = int(oid)
        except ValueError:
            return {"ok": False, "error": "bad button id"}
        o = self.order(oid)
        cust = self.db.execute("SELECT phone FROM customers WHERE id = ?",
                               (o["customer_id"],)).fetchone() if o else None
        # Only the customer who placed the order, at the same restaurant, may answer.
        if not o or rest is None or o["restaurant_id"] != rest["id"] or not cust or cust["phone"] != from_phone:
            return {"ok": False, "error": "order not found"}
        if o["status"] not in ("pending_confirmation", "calling"):
            return {"ok": True, "action": "ignored", "status": o["status"]}
        if action == "confirm":
            self._set_status(oid, "confirmed", now, via="whatsapp")
            self._send_text(rest, from_phone, f"Order #{oid} confirmed. Cooking now!", now)
        elif action == "cancel":
            self._set_status(oid, "cancelled", now)
            self._send_text(rest, from_phone, f"Order #{oid} cancelled.", now)
        else:
            return {"ok": False, "error": "bad button id"}
        self.db.commit()
        return {"ok": True, "action": action, "status": self.order(oid)["status"]}

    # ---------- escalation ----------
    def is_risky(self, order, customer, restaurant):
        return (order["payment_mode"] == "cod" or customer["confirmed_orders"] == 0
                or order["total_paise"] >= restaurant["call_threshold_paise"])

    def sweep(self, now=None):
        """Call risky orders whose WhatsApp confirmation timed out. One call per order, max."""
        now_dt = now or datetime.now(timezone.utc)
        now = now_iso(now_dt)
        called, needs_owner = [], []
        rows = self.db.execute(
            "SELECT o.*, r.confirm_timeout_min, r.call_threshold_paise, r.calls_enabled, r.name AS rname, "
            "c.phone, c.confirmed_orders, c.opted_out_calls FROM orders o "
            "JOIN restaurants r ON r.id = o.restaurant_id JOIN customers c ON c.id = o.customer_id "
            "WHERE o.status = 'pending_confirmation'").fetchall()
        for o in rows:
            cutoff = now_iso(now_dt - timedelta(minutes=o["confirm_timeout_min"]))
            if o["created_at"] > cutoff:
                continue
            already = self.db.execute("SELECT 1 FROM call_attempts WHERE order_id = ?",
                                      (o["id"],)).fetchone()
            if (already or not o["calls_enabled"] or o["opted_out_calls"]
                    or not self.is_risky(o, o, o)):
                needs_owner.append(o["id"])
                continue
            reason = ("unconfirmed after %d min; %s" %
                      (o["confirm_timeout_min"],
                       ", ".join(x for x, ok in (("cod", o["payment_mode"] == "cod"),
                                                ("new customer", o["confirmed_orders"] == 0),
                                                ("high value", o["total_paise"] >= o["call_threshold_paise"]))
                                 if ok)))
            script = (f"Namaste, this is an automated call from {o['rname']} about your WhatsApp order "
                      f"number {o['id']} of {rupees(o['total_paise'])}. Press 1 to confirm, "
                      f"press 2 to cancel.")
            call_id = self.voice.place_confirmation_call(o["phone"], o["id"], script)
            self.db.execute("INSERT INTO call_attempts (order_id, provider_call_id, reason, status, "
                            "started_at) VALUES (?, ?, ?, 'placed', ?)", (o["id"], call_id, reason, now))
            self._set_status(o["id"], "calling", now)
            called.append(o["id"])
        self.db.commit()
        return {"called": called, "needs_owner": needs_owner}

    def handle_ivr(self, order_id, digit=None, no_answer=False, now=None):
        now = now_iso(now)
        o = self.order(order_id)
        if not o or o["status"] != "calling":
            return {"ok": False, "error": "no call in progress for this order"}
        attempt = self.db.execute("SELECT id FROM call_attempts WHERE order_id = ? ORDER BY id DESC",
                                  (order_id,)).fetchone()
        rest = self.db.execute("SELECT * FROM restaurants WHERE id = ?", (o["restaurant_id"],)).fetchone()
        phone = self.db.execute("SELECT phone FROM customers WHERE id = ?", (o["customer_id"],)).fetchone()["phone"]
        if no_answer or digit not in ("1", "2"):
            self.db.execute("UPDATE call_attempts SET status = 'no_answer', digit = ? WHERE id = ?",
                            (digit, attempt["id"]))
            self._set_status(order_id, "unreachable", now)
            self._send_text(rest, phone, f"We could not confirm order #{order_id}. Reply here if you "
                                         "still want it.", now)
        else:
            self.db.execute("UPDATE call_attempts SET status = 'answered', digit = ? WHERE id = ?",
                            (digit, attempt["id"]))
            if digit == "1":
                self._set_status(order_id, "confirmed", now, via="call")
                self._send_text(rest, phone, f"Order #{order_id} confirmed on call. Cooking now!", now)
            else:
                self._set_status(order_id, "cancelled", now)
                self._send_text(rest, phone, f"Order #{order_id} cancelled.", now)
        self.db.commit()
        return {"ok": True, "status": self.order(order_id)["status"]}

    # ---------- owner ----------
    def advance(self, order_id, new_status, now=None):
        now = now_iso(now)
        o = self.order(order_id)
        if not o:
            return {"ok": False, "error": "order not found"}
        allowed = OWNER_FLOW.get(o["status"])
        # Owner may also confirm an order by hand (e.g. customer phoned the shop).
        if o["status"] in ("pending_confirmation", "unreachable") and new_status == "confirmed":
            self._set_status(order_id, "confirmed", now, via="owner")
        elif o["status"] in ("pending_confirmation", "unreachable", "calling") and new_status == "cancelled":
            self._set_status(order_id, "cancelled", now)
        elif new_status == allowed:
            self._set_status(order_id, new_status, now)
        else:
            return {"ok": False, "error": f"cannot go from {o['status']} to {new_status}"}
        self.db.commit()
        return {"ok": True, "status": new_status}

    def orders_for(self, restaurant_id, date):
        rows = self.db.execute(
            "SELECT o.id, o.status, o.payment_mode, o.total_paise, o.address, o.created_at, "
            "o.confirmed_via, c.phone FROM orders o LEFT JOIN customers c ON c.id = o.customer_id "
            "WHERE o.restaurant_id = ? AND o.created_at >= ? AND o.created_at < ? ORDER BY o.id",
            (restaurant_id, *ist_day_bounds_utc(date))).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["items"] = [dict(i) for i in self.db.execute(
                "SELECT m.name, oi.qty FROM order_items oi JOIN menu_items m ON m.id = oi.menu_item_id "
                "WHERE oi.order_id = ?", (r["id"],))]
            d["needs_attention"] = r["status"] in ("pending_confirmation", "unreachable")
            out.append(d)
        return out
