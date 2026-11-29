# Calls: ThaliConfirm

This file prepares the calls. Nobody gets dialled until a telephony tool is connected **and** the contact has agreed to be called.

## A. Sales call to a restaurant owner (consented lead)

**Opening (<15 s):** "Namaste {{owner_name}}, this is {{rep_name}} from ThaliConfirm. We met at {{where_met}} and you said I could call. It's about the WhatsApp order-confirmation pilot. Is now OK for two minutes, or should I call after the lunch rush?"

**Discovery (ask, then listen):**
1. "Roughly how many delivery orders a day, and how many come on WhatsApp?"
2. "Do you take cash on delivery? Who delivers: your own boys or the apps?"
3. "Last week, how many orders were refused at the door or never picked up? What did that cost you in food and rider time?"
4. "Who reads the WhatsApp orders now, and how do they confirm them?"

**Short pitch (from sales.md):** "Each WhatsApp order gets a bill with Confirm and Cancel buttons. If a COD or first-time customer doesn't confirm in 5 minutes, we call them automatically: press 1 to confirm, 2 to cancel. You only cook confirmed orders. Flat monthly fee, no commission, and the first 30 days are free."

**Objection branches:**
- *"I already use WhatsApp for free."* → "Keep it. We add the confirm step. The pilot is free, so count what it catches."
- *"Customers hate calls."* → "Regulars who tap Confirm are never called. Only unconfirmed risky orders get one call, and anyone can reply STOP CALLS."
- *"I use Thrive/Petpooja/WAAYU."* → "Those take orders. We confirm them before you cook. Let's compare no-shows after two weeks."
- *"Is it legal to call my customers?"* → "It only calls about an order the customer just placed, through a licensed provider's service-call number, with opt-out. No promotion."
- *"Too technical."* → "We set it up in about 30 minutes and connect your business number, or a new one."
- *"No time / call later."* → "Of course. Is {{day}} at 4 pm OK?" Book it, then end the call.

**Close:** "Can I come by on {{proposed_day}} at {{proposed_time}} to set up the free pilot? I'll need your menu and 30 minutes." → On yes: confirm on WhatsApp right away. On no: "Can I check back in two weeks?"

**Voicemail (≤20 s):** "Namaste {{owner_name}}, {{rep_name}} from ThaliConfirm, following up on the free WhatsApp order-confirmation pilot we spoke about at {{where_met}}. I'll send a short WhatsApp message too. Reply there whenever it suits you. Thank you!"

**Call plan:**
- Order: (1) owners met in person who asked for a callback, (2) referrals from pilot owners, (3) association meet-up attendees who gave their number. No cold lists.
- Best times: **3:00-5:30 pm** (between lunch and dinner service) or **10:30-11:30 am** (before lunch prep). Avoid 12-3 pm and 7-11 pm. Tuesday-Thursday works best, since weekends are peak.
- Up to 2 attempts per lead, 2 days apart. Then switch to WhatsApp only.
- Log every call: date, outcome, consent source, next step.

## B. The product's automated confirmation call (to restaurant customers)

Current script (app/thaliconfirm/orders.py, `sweep()`):
> "Namaste, this is an automated call from {restaurant} about your WhatsApp order number {id} of Rs {total}. Press 1 to confirm, press 2 to cancel."

Review:
- ✅ States in the first sentence that it is automated, which restaurant is calling, and why.
- ✅ Placed only for an order the customer just made, at most once per order, with the reason logged in `call_attempts.reason`.
- ✅ Opt-out exists (reply STOP CALLS on WhatsApp).
- ➕ Next step: add a Hindi or regional-language version of the prompt per restaurant (not built in v1, so don't sell it yet), and add "press 9 to stop future calls" once the IVR provider supports it.

## Compliance note (India): read before dialling
- **Consent:** sales calls (Part A) go only to owners who agreed to be contacted. Record when and where they agreed.
- **Promotional vs service calls:** TRAI/DoT separate promotional calls (140-series) from service/transactional calls (160-series, with a 1601 series reported for non-BFSI sectors from Aug 2026). See https://trai.gov.in/sites/default/files/Direction_04052024.pdf and https://www.trai.gov.in/sites/default/files/2026-08/Direction_10082026.pdf. **Sales calls to owners are promotional.** Confirm with counsel or your telephony provider which number and registration (DLT/telemarketer) they need, and check the NCPR/DND list unless you have the owner's explicit consent.
- **Customer confirmation calls (Part B)** are service calls about the customer's own order. Place them through the provider's DLT-registered service-call number. Never add promotion to them.
- **Automated-voice disclosure:** the script says "automated call" in the first sentence. Keep it there.
- **Personal data (DPDP Act 2023):** customer phone numbers and addresses are used only for the order. See the retention rules in app/db/001_init.sql.
- Laws and number-series deadlines change. Verify current rules with the provider before go-live.
