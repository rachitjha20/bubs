# ThaliConfirm (working name): company report

**VERDICT: GO (18/25, conditional) · AUDIENCE: sector, small independent restaurants and cloud kitchens in India**

The idea works, with one change. Commission-free WhatsApp ordering is already crowded (Thrive by DotPe, WAAYU, Petpooja add-ons, uEngage, Detawo at about ₹1,200/month), so ordering alone won't win. Your edge is the **confirmation step**. Calling *every* customer, though, costs money, annoys regulars and is the regulated part. So v1 is built as an **escalation**: each order first gets a free WhatsApp Confirm/Cancel button. Only a risky order gets one automated call ("press 1 to confirm, 2 to cancel"): one that is unconfirmed after 5 minutes **and** is cash on delivery, from a new customer, or above ₹500. Scores: trend 4, pain 4, usability 4, competition 2, feasibility 4. Details and sources: `idea-verdict.md`.

**Engineering:** `architecture.md` · `app/db/001_init.sql` + `seed.sql` · **order confirmation with call escalation working (23 tests pass)**
- The service reads a WhatsApp order (`T1 x2 / COD / Address: …`), sends the bill with buttons, and also accepts a typed "yes" or "haan". If nobody confirms in time, a sweep places one IVR call for risky orders. The keypress sets the final status, and a phone-friendly order page highlights unconfirmed orders.
- Security: Meta webhook signatures are verified and the IVR and owner endpoints need tokens. The server refuses to start without these secrets. Customers can opt out with STOP CALLS, the reason for each call is logged, and the data-retention rules follow India's data protection law (DPDP Act).
- It runs on plain Python 3.13 with nothing to install: `cd app && python3 -m unittest discover -s tests -t .`, or `DEV=1 python3 -m thaliconfirm.server`.
- **Not done yet:** WhatsApp and voice currently use fake providers. The real Meta Cloud API and IVR adapters (two thin HTTP clients) are needed before a pilot goes live.

**Growth:** positioning *"Take orders on WhatsApp and only cook the ones that are confirmed"* · channels: restaurant associations, field visits plus local meetups, consented referrals and case studies (`marketing.md`) · pricing: free 30-day pilot → Basic ₹999 / Plus ₹1,799 per month, with a cap on included calls (`sales.md`; the call costs still need provider quotes) · call script ready, with consent, do-not-disturb (DND) and automated-voice notes (`calls.md`).

The critic's first review found 5 problems. Sales was promising an unbuilt weekly report and "keep your number", the code had no human-readable order page and ignored a typed "yes", and the server let requests through when its secrets were missing. All five are fixed, and the second review passed.

**Top risks**
1. Commodity competition. If the confirmation step doesn't measurably cut no-show COD orders in the pilot, there is no reason for restaurants to switch.
2. Telephony rules. TRAI keeps separate number series for service calls (160, plus a 1601 series reported for non-banking sectors from Aug 2026). Before going live, confirm with the IVR provider the exact number and registration a restaurant's confirmation call needs. I could not verify that part.

**Next 3 actions**
1. Engineering: wire in the real WhatsApp Cloud API and one Indian IVR provider, using the provider's registered service-call number, and get quotes for the cost per call.
2. Founder: visit about 60 outlets in 2-3 delivery-heavy neighbourhoods and sign 10 free pilots, recording each one's current weekly no-show COD count as the baseline.
3. Sales: after 2 weeks, compare against the baseline, turn one pilot into a real case study, and set the number of included calls per tier from actual call volume.

squad: 🔮T1 ✅ 📐T2 ✅ 💰T3 ✅ 🗄️T4 ✅ 💻T5 ✅ 📣T6 ✅ 💼T7 ✅ 📞T8 ✅ ⚖️T9 ✅  |  tasks 9/9

---
**One question for you:** which city should we launch in, and which languages do your customers speak? I assumed **Pune** and an **English** call script. A Hindi/Marathi voice prompt is the next build if that's where you start.
