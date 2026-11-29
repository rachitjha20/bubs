[role card: roles/critic.md body, verbatim]
ROLE: critic  TASK: T9
GOAL: Growth claims match what engineering built; the call script has consent + disclosure; code has no unsafe defaults.
INPUT: marketing.md, sales.md, calls.md, architecture.md, app/thaliconfirm/*.py, app/tests/ (19 tests pass).
DO: grep claims ("order list", "keep your number", tiers, timeouts) against the code; check auth/signature defaults; check the call script and compliance note.
DON'T: restyle prose; re-research markets.
RETURN: VERDICT + <=6 FIX items.

--- ROUND 1 RETURN ---
VERDICT: FIX
FIX:
1. architecture.md:12 + marketing.md:10 + sales.md:19: "HTML page / one screen / order list link" are promised, but the code only has a JSON endpoint that an owner can't read → add a minimal read-only HTML order list.
2. sales.md:20: Plus tier sells "a weekly WhatsApp report of orders caught", which isn't built → mark it "(coming soon)" or remove it.
3. sales.md:12,31 + calls.md:22: "You keep your WhatsApp number" is unverified (the number must be registered on the WhatsApp Business Platform; using it alongside the Business app depends on Meta's coexistence support) → say "we connect your business number to WhatsApp ordering (or set up a new one)".
4. orders.py handle_text: a customer who types "yes"/"confirm"/"1" instead of tapping the button gets a parse error and the menu. That is a common behaviour, and it would trigger needless calls → treat yes/confirm/1 and no/cancel/2 as replies to the customer's latest pending order.
5. server.py: signature, IVR-token and owner-token checks are skipped when the env vars are unset, so production fails open → refuse to start unless they're set, or DEV=1 is set explicitly.
6. (minor) calls.md Part B ✅ states "automated call", the restaurant and the reason; consent + DND + number-series note present → no change.

--- ROUND 2 (send-back of FIX list only) RETURN ---
Checked: architecture.md lines 12/29 + Security section; marketing.md pillar 3; sales.md lines 12/19/20/31; calls.md line 22; orders.py YES_WORDS path; server.py /orders/view (escapes HTML, key required, no-referrer) and REQUIRED_SECRETS. 23 tests pass.
One wording issue found and fixed in-round: marketing.md pillar 1 said "(Built …)", but the WhatsApp/IVR adapters are fakes → it now says "logic built and tested with fake providers; real adapters needed before the first pilot".
VERDICT: PASS
