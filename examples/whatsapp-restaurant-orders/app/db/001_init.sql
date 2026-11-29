-- 001_init.sql: v1 schema for ThaliConfirm. SQLite now; this SQL also works on Postgres
-- (swap INTEGER PRIMARY KEY for BIGSERIAL/IDENTITY there).
-- Money is stored as integer paise. Phones are E.164 strings (+91XXXXXXXXXX).
-- Privacy (DPDP Act 2023): customers.phone/name and orders.address are personal data.
--   Retention: messages rows are deleted after 30 days (see purge query at bottom);
--   orders.address is nulled 90 days after delivery; deletion requests remove the customer row,
--   and orders keep only totals (customer_id set NULL).

CREATE TABLE IF NOT EXISTS restaurants (
  id                    INTEGER PRIMARY KEY,
  name                  TEXT NOT NULL,
  city                  TEXT NOT NULL,
  wa_phone_number_id    TEXT NOT NULL UNIQUE,      -- Meta Cloud API phone_number_id
  confirm_timeout_min   INTEGER NOT NULL DEFAULT 5,  -- wait this long for the WhatsApp button
  call_threshold_paise  INTEGER NOT NULL DEFAULT 50000, -- orders >= this are "risky" (Rs 500)
  calls_enabled         INTEGER NOT NULL DEFAULT 1,
  created_at            TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS menu_items (
  id            INTEGER PRIMARY KEY,
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
  code          TEXT NOT NULL,                 -- short code customers type, e.g. "P1"
  name          TEXT NOT NULL,
  price_paise   INTEGER NOT NULL CHECK (price_paise >= 0),
  available     INTEGER NOT NULL DEFAULT 1,
  UNIQUE (restaurant_id, code)
);

CREATE TABLE IF NOT EXISTS customers (
  id               INTEGER PRIMARY KEY,
  restaurant_id    INTEGER NOT NULL REFERENCES restaurants(id),
  phone            TEXT NOT NULL,
  name             TEXT,
  confirmed_orders INTEGER NOT NULL DEFAULT 0,  -- 0 means "new customer" for the risk rule
  opted_out_calls  INTEGER NOT NULL DEFAULT 0,
  created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (restaurant_id, phone)                -- also serves the phone lookup
);

CREATE TABLE IF NOT EXISTS orders (
  id            INTEGER PRIMARY KEY,
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
  customer_id   INTEGER REFERENCES customers(id) ON DELETE SET NULL,
  status        TEXT NOT NULL CHECK (status IN (
                  'pending_confirmation','confirmed','cancelled','calling','unreachable',
                  'preparing','out_for_delivery','delivered')),
  payment_mode  TEXT NOT NULL CHECK (payment_mode IN ('cod','upi')),
  total_paise   INTEGER NOT NULL CHECK (total_paise >= 0),
  address       TEXT,
  created_at    TEXT NOT NULL,                 -- ISO-8601 UTC, set by the app
  confirmed_at  TEXT,
  confirmed_via TEXT CHECK (confirmed_via IN ('whatsapp','call','owner')),
  updated_at    TEXT NOT NULL
);
-- dashboard: GET /restaurants/{id}/orders?date=
CREATE INDEX IF NOT EXISTS idx_orders_restaurant_created ON orders(restaurant_id, created_at);
-- escalation sweep: status = 'pending_confirmation' AND created_at <= cutoff
CREATE INDEX IF NOT EXISTS idx_orders_status_created ON orders(status, created_at);

CREATE TABLE IF NOT EXISTS order_items (
  id               INTEGER PRIMARY KEY,
  order_id         INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  menu_item_id     INTEGER NOT NULL REFERENCES menu_items(id),
  qty              INTEGER NOT NULL CHECK (qty > 0),
  unit_price_paise INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);

CREATE TABLE IF NOT EXISTS call_attempts (
  id               INTEGER PRIMARY KEY,
  order_id         INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  provider_call_id TEXT,
  reason           TEXT NOT NULL,              -- why we called (audit for TRAI service-call use)
  status           TEXT NOT NULL CHECK (status IN ('placed','answered','no_answer','failed')),
  digit            TEXT,
  started_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_call_attempts_order ON call_attempts(order_id);

CREATE TABLE IF NOT EXISTS messages (
  id            INTEGER PRIMARY KEY,
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
  direction     TEXT NOT NULL CHECK (direction IN ('in','out')),
  phone         TEXT NOT NULL,
  body          TEXT NOT NULL,
  created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);

-- Retention jobs (run daily):
-- DELETE FROM messages WHERE created_at < datetime('now','-30 days');
-- UPDATE orders SET address = NULL WHERE status = 'delivered' AND updated_at < datetime('now','-90 days');
