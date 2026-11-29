# Idea verdict: WhatsApp ordering + auto confirmation calls for small Indian restaurants

**VERDICT: GO (conditional)   score: 18/25**
**AUDIENCE:** sector: small independent restaurants and cloud kitchens in India (buyer = owner/manager)

## Scores

| # | Dimension | Score | Evidence |
|---|---|---|---|
| 1 | Market trend | 4 | NRAI's India Food Services Report 2024 puts the sector at about ₹5.69 lakh crore (FY24), growing ~8.1% CAGR to ~₹7.76 lakh crore by FY28; the organised share is rising, which pulls small outlets toward software. https://mediabrief.com/nrai-releases-india-food-services-report-2024/ · https://www.indiaretailing.com/2024/07/10/food-services-sector-set-to-reach-rs-7-76-lakh-crore. Direct ordering is a live fight: even Swiggy piloted a low-commission "Swiggy Direct" product, drawing NRAI pushback. https://inc42.com/buzz/swiggy-pilots-direct-ordering-for-restaurants-amidst-backlash-from-industry |
| 2 | Problem pain | 4 | Aggregator commissions are widely reported (by vendors, not audited) at roughly 18-30% per order, on thin margins. Restaurants already take WhatsApp orders by hand, which means typos, missed messages and unconfirmed cash-on-delivery (COD) orders. The confirm step targets fake or no-show COD orders, which waste food and rider trips. Pain is real but felt mostly by outlets that already run their own delivery. |
| 3 | Usability | 4 | Owners and customers already live in WhatsApp, so customers need nothing new. The owner needs a WhatsApp Business Platform number, Meta business verification and a basic order screen on a phone. That setup is the main friction, and it is why we onboard them ourselves (done-for-you setup). |
| 4 | Competition | 2 | Crowded. Thrive (by DotPe) offers zero-commission ordering with WhatsApp https://reelo.io/blog/best-restaurant-tech-tools-your-complete-guide ; WAAYU (backed by a restaurant association) launched AI WhatsApp ordering https://www.restaurantindia.in/news/restaurant-india-news-waayu-launches-ai-powered-whatsapp-food-ordering-in-india.n14718 ; uEngage, chotu, RezoTap, Detawo (₹1,200/month per Capterra https://www.capterra.com/p/10043982/Detawo/) and Petpooja add-ons sell the same thing. **The gap left** is automated COD confirmation that escalates from a WhatsApp button to a voice call. Ordering alone is a commodity. |
| 5 | Feasibility | 4 | A first version takes weeks: the WhatsApp Cloud API plus an Indian voice/IVR provider (Exotel, Plivo and others) plus a small database. Costs are low. Meta moved to per-message pricing on 1 Jul 2025, and replies inside the 24-hour customer-service window are free. https://developers.facebook.com/docs/whatsapp/pricing · Calls are the regulated part. TRAI/DoT keep the 160-series numbers for service and transactional calls (2024), and an Aug 2026 TRAI direction is reported to extend a 1601 series to non-BFSI sectors. https://trai.gov.in/sites/default/files/Direction_04052024.pdf · https://www.trai.gov.in/sites/default/files/2026-08/Direction_10082026.pdf (whether a restaurant's confirmation call must use 1601 is **unverified**: check with the telephony provider). |

**Total 18/25 with no score below 2 → GO.** It sits on the threshold, so the condition matters.

## Condition for GO (product shape)
Calling **every** customer is the weak part of the idea as stated. It costs money per call, it annoys repeat customers, and it is the regulated part. Ship it as an **escalation**:
1. The order is confirmed in WhatsApp with a "Confirm / Cancel" button, which is free or cheap.
2. Only if there is no reply in N minutes **and** (the order is COD **or** the customer is new **or** the order is above ₹X) does the system place an automated IVR call ("press 1 to confirm, 2 to cancel").
3. A cancelled or unreachable order is flagged before the kitchen starts cooking.

This is the differentiator against the crowded "zero-commission WhatsApp ordering" field.

## Trend
Growing. Food services grow at ~8% CAGR, and restaurants keep pushing for direct, commission-free ordering (see sources above).

## Top risk
Commodity competition: Thrive, WAAYU, Petpooja and others already offer WhatsApp ordering. If the call-confirmation wedge does not measurably cut fake or no-show COD orders, there is no reason to switch. Second risk: telephony compliance (DLT registration, the correct number series, DND/NCPR rules) and the cost per call.

## First users
10-20 single-outlet restaurants and cloud kitchens in one city that already (a) take orders on WhatsApp by hand, (b) deliver with their own riders, and (c) accept COD. Ask them how many fake or no-show COD orders they get per week. That number is the metric this product must move.

## What I could not verify
- No independent, audited figures for aggregator commission or the share of direct ordering; the numbers above come from vendor or older press sources.
- Whether TRAI's 1601 series is mandatory for a restaurant's order-confirmation call, and from when.
- Current DotPe/Thrive and Petpooja prices (not published).
