-- seed.sql: one demo restaurant with a small menu. The phone numbers are fictional.
INSERT INTO restaurants (id, name, city, wa_phone_number_id, confirm_timeout_min, call_threshold_paise)
VALUES (1, 'Annapurna Tiffin Centre', 'Pune', 'DEMO_PHONE_ID_1', 5, 50000);

INSERT INTO menu_items (restaurant_id, code, name, price_paise) VALUES
 (1, 'T1', 'Veg Thali',         15000),
 (1, 'T2', 'Paneer Thali',      22000),
 (1, 'P1', 'Poha',               4000),
 (1, 'M1', 'Misal Pav',          7000),
 (1, 'C1', 'Masala Chai',        2000);

INSERT INTO customers (restaurant_id, phone, name, confirmed_orders) VALUES
 (1, '+919000000001', 'Regular Customer', 12);
