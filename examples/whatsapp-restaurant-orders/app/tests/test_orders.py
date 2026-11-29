import unittest
from datetime import datetime, timedelta, timezone

from thaliconfirm.db import connect
from thaliconfirm.orders import Engine, OrderError, parse_order
from thaliconfirm.providers import FakeVoice, FakeWhatsApp

PNID = "DEMO_PHONE_ID_1"
NEW = "+919000000002"      # never ordered
REGULAR = "+919000000001"  # seeded with 12 confirmed orders
T0 = datetime(2026, 11, 29, 7, 0, tzinfo=timezone.utc)  # 12:30 IST


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:", seed=True)
        self.wa, self.voice = FakeWhatsApp(), FakeVoice()
        self.e = Engine(self.db, self.wa, self.voice)
        self.addCleanup(self.db.close)

    def place(self, phone=NEW, text="T1 x2\nC1\nCOD\nAddress: 12 MG Road, Pune", at=T0):
        return self.e.handle_text(PNID, phone, text, now=at)


class ParseTests(Base):
    def test_parses_items_payment_address(self):
        menu = self.e._menu(1)
        p = parse_order("t1 x2\nP1\nP1 3\nUPI\nAddress: Flat 4, Kothrud", menu)
        self.assertEqual(p["items"], {"T1": 2, "P1": 4})
        self.assertEqual(p["payment_mode"], "upi")
        self.assertEqual(p["address"], "Flat 4, Kothrud")

    def test_rejects_unknown_item_and_missing_address(self):
        menu = self.e._menu(1)
        with self.assertRaises(OrderError):
            parse_order("Z9 x1\nAddress: x", menu)
        with self.assertRaises(OrderError):
            parse_order("T1 x1", menu)
        with self.assertRaises(OrderError):
            parse_order("T1 x0\nAddress: x", menu)

    def test_unavailable_item_rejected(self):
        self.db.execute("UPDATE menu_items SET available = 0 WHERE code = 'P1'")
        with self.assertRaises(OrderError):
            parse_order("P1\nAddress: x", self.e._menu(1))


class FlowTests(Base):
    def test_order_created_with_total_and_buttons(self):
        r = self.place()
        self.assertTrue(r["ok"])
        self.assertEqual(r["total_paise"], 2 * 15000 + 2000)
        last = self.wa.sent[-1]
        self.assertEqual([b[0] for b in last["buttons"]], [f"confirm:{r['order_id']}", f"cancel:{r['order_id']}"])
        self.assertIn("Rs 320", last["body"])

    def test_bad_order_gets_menu_back(self):
        r = self.place(text="biryani please")
        self.assertFalse(r["ok"])
        self.assertIn("Menu of", self.wa.sent[-1]["body"])

    def test_whatsapp_confirm(self):
        oid = self.place()["order_id"]
        r = self.e.handle_button(PNID, NEW, f"confirm:{oid}", now=T0)
        self.assertEqual(r["status"], "confirmed")
        self.assertEqual(self.e.order(oid)["confirmed_via"], "whatsapp")
        # nothing to call afterwards
        self.assertEqual(self.e.sweep(now=T0 + timedelta(minutes=30))["called"], [])

    def test_other_phone_cannot_confirm(self):
        oid = self.place()["order_id"]
        r = self.e.handle_button(PNID, "+919999999999", f"confirm:{oid}", now=T0)
        self.assertFalse(r["ok"])
        self.assertEqual(self.e.order(oid)["status"], "pending_confirmation")

    def test_no_call_before_timeout(self):
        self.place()
        self.assertEqual(self.e.sweep(now=T0 + timedelta(minutes=4))["called"], [])
        self.assertEqual(self.voice.calls, [])

    def test_risky_unconfirmed_order_gets_one_call_then_confirm_by_keypress(self):
        oid = self.place()["order_id"]
        s = self.e.sweep(now=T0 + timedelta(minutes=5))
        self.assertEqual(s["called"], [oid])
        self.assertIn("Press 1 to confirm", self.voice.calls[0]["script"])
        self.assertIn("Annapurna Tiffin Centre", self.voice.calls[0]["script"])
        self.assertEqual(self.e.order(oid)["status"], "calling")
        # second sweep must not call again
        self.assertEqual(self.e.sweep(now=T0 + timedelta(minutes=10))["called"], [])
        self.assertEqual(len(self.voice.calls), 1)
        r = self.e.handle_ivr(oid, digit="1", now=T0 + timedelta(minutes=6))
        self.assertEqual(r["status"], "confirmed")
        self.assertEqual(self.e.order(oid)["confirmed_via"], "call")
        reason = self.db.execute("SELECT reason FROM call_attempts").fetchone()[0]
        self.assertIn("cod", reason)

    def test_keypress_2_cancels_and_no_answer_marks_unreachable(self):
        a = self.place()["order_id"]
        b = self.place(text="P1\nCOD\nAddress: 1 FC Road")["order_id"]
        self.e.sweep(now=T0 + timedelta(minutes=5))
        self.assertEqual(self.e.handle_ivr(a, digit="2")["status"], "cancelled")
        self.assertEqual(self.e.handle_ivr(b, no_answer=True)["status"], "unreachable")
        self.assertTrue(any("could not confirm" in m["body"] for m in self.wa.sent))

    def test_low_risk_order_not_called_but_flagged(self):
        # regular customer, UPI, Rs 40 -> not risky
        oid = self.place(phone=REGULAR, text="P1\nUPI\nAddress: 5 JM Road")["order_id"]
        s = self.e.sweep(now=T0 + timedelta(minutes=5))
        self.assertEqual(s["called"], [])
        self.assertEqual(s["needs_owner"], [oid])

    def test_regular_customer_high_value_is_called(self):
        oid = self.place(phone=REGULAR, text="T2 x3\nUPI\nAddress: 5 JM Road")["order_id"]  # Rs 660
        self.assertEqual(self.e.sweep(now=T0 + timedelta(minutes=5))["called"], [oid])

    def test_opt_out_is_respected(self):
        self.e.handle_text(PNID, NEW, "STOP CALLS", now=T0)
        oid = self.place()["order_id"]
        s = self.e.sweep(now=T0 + timedelta(minutes=5))
        self.assertEqual(s["called"], [])
        self.assertEqual(s["needs_owner"], [oid])

    def test_new_customer_becomes_regular_after_confirm(self):
        oid = self.place()["order_id"]
        self.e.handle_button(PNID, NEW, f"confirm:{oid}")
        n = self.db.execute("SELECT confirmed_orders FROM customers WHERE phone = ?", (NEW,)).fetchone()[0]
        self.assertEqual(n, 1)

    def test_owner_flow_and_invalid_transition(self):
        oid = self.place()["order_id"]
        self.assertFalse(self.e.advance(oid, "delivered")["ok"])
        self.assertTrue(self.e.advance(oid, "confirmed")["ok"])
        for st in ("preparing", "out_for_delivery", "delivered"):
            self.assertTrue(self.e.advance(oid, st)["ok"], st)

    def test_typed_yes_confirms_latest_pending_order(self):
        oid = self.place()["order_id"]
        r = self.e.handle_text(PNID, NEW, "Yes", now=T0)
        self.assertEqual(r["status"], "confirmed")
        self.assertEqual(self.e.order(oid)["status"], "confirmed")
        # with nothing pending, "yes" just gets the menu back
        self.assertFalse(self.e.handle_text(PNID, NEW, "yes", now=T0)["ok"])

    def test_typed_nahi_cancels(self):
        oid = self.place()["order_id"]
        self.e.handle_text(PNID, NEW, "nahi", now=T0)
        self.assertEqual(self.e.order(oid)["status"], "cancelled")

    def test_dashboard_uses_ist_day(self):
        late = datetime(2026, 11, 29, 19, 0, tzinfo=timezone.utc)  # 00:30 IST on 30 Nov
        self.place(at=T0)
        self.place(at=late)
        self.assertEqual(len(self.e.orders_for(1, "2026-11-29")), 1)
        day30 = self.e.orders_for(1, "2026-11-30")
        self.assertEqual(len(day30), 1)
        self.assertTrue(day30[0]["needs_attention"])
        self.assertEqual(day30[0]["items"][0]["qty"], 2)


if __name__ == "__main__":
    unittest.main()
