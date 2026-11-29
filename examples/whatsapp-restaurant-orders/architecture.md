# Architecture: v1 (MVP) for "ThaliConfirm" (working name)

## What v1 does
A customer messages the restaurant's WhatsApp number and orders from the menu. The restaurant sees the order on a phone dashboard. The system asks the customer to confirm with a WhatsApp button. If the customer doesn't reply and the order is risky (cash on delivery (COD), new customer, or value above a threshold), the system places **one** automated IVR call ("press 1 to confirm, 2 to cancel"). The kitchen starts cooking only after the order is confirmed.

## Components
1. **Webhook API** (one Python service): receives WhatsApp Cloud API webhooks (`/webhooks/whatsapp`) and IVR keypress callbacks (`/webhooks/ivr`).
2. **Order engine**: parses an order message, creates the order, and runs the confirmation state machine:
   `pending_confirmation → confirmed | cancelled | calling → confirmed | cancelled | unreachable` (the sweep moves an order straight to `calling`; owner then moves confirmed → preparing → out_for_delivery → delivered).
3. **Escalation worker**: runs every minute. It finds orders that have waited N minutes without a reply and meet the risk rule, then calls through the voice provider.
4. **Providers behind interfaces**: `WhatsAppClient` (Meta Cloud API) and `VoiceClient` (Exotel, Plivo or similar). v1 ships **fake/console implementations** for development and tests. The real adapters are thin HTTP calls added once the accounts exist.
5. **Restaurant dashboard**: a single read-only HTML page (`/restaurants/{id}/orders/view?key=…`, refreshes every 30 s, unconfirmed orders highlighted) listing today's orders and their status. Done-for-you onboarding means the owner never configures the API.

## Data flow
WhatsApp msg → webhook → parse items against the menu → `orders` row + `order_items` → send "Confirm/Cancel" buttons → (button reply → confirmed/cancelled) **or** (timeout + risk rule → `call_attempts` row → IVR → keypress webhook → confirmed/cancelled/unreachable) → dashboard.

## Stack (with reasons)
- **Python 3.13 standard library** (`http.server`, `sqlite3`, `unittest`): no installs, which suits a team that runs anywhere in weeks. Move to FastAPI + Postgres when there are more than ~50 restaurants.
- **SQLite** for v1: a single file that is easy to back up. The schema is Postgres-compatible SQL.
- **WhatsApp Cloud API** (Meta-hosted, no BSP markup) and **one Indian voice/IVR provider** with DLT registration.
- Hosting: one small VM or container. The worker is a loop in the same process.

## Entities (for DB engineer)
`restaurants` (name, wa_phone_number_id, city, call_threshold_paise, confirm_timeout_min), `menu_items` (restaurant, code, name, price_paise, available), `customers` (restaurant, phone E.164, name, first_order_at, opted_out_calls), `orders` (restaurant, customer, status, payment_mode cod|upi, total_paise, address, timestamps), `order_items` (order, menu_item, qty, unit_price_paise), `call_attempts` (order, provider_call_id, status, digit, started_at), `messages` (inbound/outbound WhatsApp log, for audit, with short retention).

## API list (for developer)
- `POST /webhooks/whatsapp`: inbound text order or button reply.
- `POST /webhooks/ivr`: `{order_id, digit|no_answer}`.
- `GET /restaurants/{id}/orders?date=`: dashboard data (JSON, Bearer owner token).
- `GET /restaurants/{id}/orders/view?key=`: the same data as a phone-friendly HTML page.
- `POST /orders/{id}/status`: owner marks preparing / out_for_delivery / delivered.
- `POST /tasks/escalate`: runs one escalation sweep (also called by the worker loop).

## Security defaults
The Meta webhook signature (`WA_APP_SECRET`), the IVR callback token and the owner token are required: the server refuses to start without them unless `DEV=1`.

## Rules this sector brings
- **DPDP Act 2023 (India)**: customer phone numbers and addresses are personal data. Collect only what the order needs, say why in the first WhatsApp reply, delete message logs after 30 days, and honour deletion requests.
- **TRAI/DoT**: the confirmation call is a *transactional/service* call. Place it only for an order the customer just placed, never for promotion. Use the provider's DLT-registered 160/1601-series number as TRAI requires, store the reason for every call, and play the restaurant name in the first sentence. Customers can opt out of calls (`opted_out_calls`).
- **Meta**: use utility templates only for order updates. Marketing broadcasts are out of scope.

## Deliberately left out of v1
Online payments (UPI link), rider tracking, an AI/natural-language order parser (v1 uses a `code x qty` menu format plus the WhatsApp list message), a POS integration, multiple outlets, marketing broadcasts, a mobile app, and analytics beyond "fake/no-show COD orders avoided".

## MVP slice to build now
The order-confirmation state machine with escalation: parse order → WhatsApp confirm → timeout → risk rule → IVR call → final status, plus the webhooks and fake providers, with tests.
