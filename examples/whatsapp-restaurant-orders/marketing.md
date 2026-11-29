# Marketing: ThaliConfirm (working name)

**Positioning:** *Take orders on WhatsApp and only cook the ones that are confirmed. Unconfirmed cash-on-delivery (COD) orders get an automatic confirmation call before your kitchen starts.*

Audience: **sector, small independent restaurants and cloud kitchens in India** (from idea-verdict.md). Launch city: one city only (Pune assumed; see response.md).

## 3 message pillars
1. **Stop cooking for fake or no-show orders.** Every WhatsApp order gets a Confirm/Cancel button. If a risky order (COD, a first-time customer, or a big bill) isn't confirmed in 5 minutes, the customer gets one automatic call: "press 1 to confirm, 2 to cancel". *(Confirmation logic is built and tested in app/ with fake providers. The real Meta Cloud API and IVR adapters must be wired in before the first pilot goes live.)*
2. **Your customers, your WhatsApp, no per-order commission.** Orders come straight to your own WhatsApp number. We charge a flat monthly fee, not a cut of each order. *(True of our pricing. Do not quote aggregator commission rates as fact; say "commissions you pay elsewhere".)*
3. **Nothing new to learn.** Customers already use WhatsApp. You see today's orders and their status on one simple order page on your phone, with unconfirmed orders highlighted, and we do the setup for you. *(v1 is a basic auto-refreshing page: say "simple order page", not "app".)* Customers can tap Confirm or just type "yes"/"haan".

Do NOT claim in v1: online/UPI payment collection, AI that understands free-text orders, POS or Zomato/Swiggy sync, Hindi or Marathi voice calls (v1 call script is English; regional voice is roadmap), or analytics.

## Ideal customer profile (ICP)
- Single-outlet restaurant, tiffin centre or cloud kitchen with roughly 20 or more delivery orders a day.
- Already takes orders on WhatsApp, typed out by hand or from a menu photo.
- Delivers with its own riders and accepts COD.
- Has had orders that were refused at the door or that nobody picked up. Ask "how many last week?"
- The owner or manager decides alone and pays for tools by UPI.
- Not a fit: chains with a POS-led tech team, or dine-in-only outlets.

## 3 best channels (sector playbook)
1. **Trade bodies and local restaurant groups.** Approach the city chapter of NRAI, local hotel and restaurant associations, and owners' WhatsApp groups. Offer a 10-minute demo slot at their meet-up and a pilot for members.
2. **Field visits plus local events.** Walk into outlets in 2-3 dense delivery neighbourhoods during the 3-5 pm lull. Show the confirmation flow on your phone in 60 seconds, and pitch at food-business meetups and FSSAI or GST workshops.
3. **Targeted, consented outreach plus case studies.** After each pilot, collect one short case study ("X no-show COD orders avoided in 2 weeks", using the pilot's real numbers only). Share it with referrals from pilot owners and in the groups above. Use only contacts who agreed to be contacted (see calls.md).

## 2-week launch plan
| Day | Action | Owner |
|---|---|---|
| 1-2 | Pick 2-3 neighbourhoods; list 60 outlets from walk-bys and owner referrals; prepare a 1-page leaflet and a demo phone running the fake-provider build | Founder |
| 3-5 | Field visits (15/day). Goal: 10 owners agree to a free 30-day pilot, with written consent to be contacted | Founder + sales |
| 4-6 | Contact the association secretary; ask for a demo slot at the next meet-up | Founder |
| 6-9 | Onboard pilots: WhatsApp Business Platform number, menu codes, call threshold. Record the baseline: refused or no-show COD orders in the past 2 weeks (owner's estimate) | Engineering |
| 10-14 | Daily check-in on WhatsApp: orders, confirmations, calls placed, outcomes. Fix friction the same day | Founder |
| 14 | Pilot review: compare no-show COD orders against the baseline; ask for a testimonial and two referrals; convert to paid | Sales |

**Launch metric:** unconfirmed or no-show COD orders caught before cooking, per outlet per week. Secondary: % of orders confirmed by button alone, which tracks call cost.
