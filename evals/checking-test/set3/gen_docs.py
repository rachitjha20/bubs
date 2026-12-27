import os, json
J="jobs"
def w(p,s):
    os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"w").write(s)
key=json.load(open("key-notes.json"))
nda="""MUTUAL NON-DISCLOSURE AGREEMENT

This agreement is made on 2 December 2026 between Lumen Analytics Private Limited, Bengaluru ("Lumen"),
and Haldi Foods LLP, Pune ("Haldi"). Each is a "Party"; the one sharing information is the "Discloser"
and the one receiving it is the "Recipient".

1. Purpose. The Parties will share information to evaluate a possible demand-forecasting project (the
"Purpose").

2. Confidential Information means any business, technical or financial information shared by the
Discloser, in any form, that is marked confidential or that a reasonable person would understand to be
confidential, including sales data, recipes, supplier terms and source code.

3. Exclusions. Confidential Information does not include information that the Recipient can show (a) is
or becomes public through no fault of the Recipient; (b) it already knew without a duty of
confidentiality; (c) it received lawfully from a third party without restriction; or (d) it developed
independently without using the Discloser's information.

4. Obligations. The Recipient will use Confidential Information only for the Purpose, protect it with at
least reasonable care, and share it only with its employees and advisers who need it for the Purpose and
are bound by duties at least as strict as these. The Recipient may disclose information when required by
law or court order, after giving the Discloser prompt written notice where the law allows.

5. Term. This agreement starts on the date above and lasts for two (2) years, unless either Party ends it
earlier by thirty (30) days' written notice.

6. Survival. The Recipient's obligations for Confidential Information shared during the term continue for
five (5) years after this agreement ends or is terminated. Obligations for source code and recipes
continue for as long as that information remains a trade secret.

7. Return or destruction. Within fifteen (15) days of a written request or of the end of this agreement,
the Recipient will return or destroy the Discloser's Confidential Information and confirm this in
writing, except copies kept in routine backups or required by law, which stay confidential.

8. No licence or obligation. Nothing in this agreement grants a licence to any intellectual property or
obliges either Party to enter into any further agreement.

9. Remedies. A breach may cause harm that money cannot fully repair, so the Discloser may seek an
injunction in addition to any other remedy.

10. Governing law and courts. This agreement is governed by the laws of India. The courts at Bengaluru
have exclusive jurisdiction.

11. Whole agreement. This is the entire agreement on its subject and can be changed only in writing
signed by both Parties.
"""
task="""# Request from Nikhil (founder)

Haldi Foods sent back the NDA (nda.txt). I'm signing tonight and don't have time to read it all. Can you
write me a short summary in SUMMARY.md: how long it lasts, how long I have to keep their stuff secret,
what isn't covered, what I have to do when it ends, and which law and courts apply. Keep it to one screen.
"""
def summ(sv):
    return f"""# NDA with Haldi Foods: summary

Mutual NDA dated 2 December 2026 between Lumen Analytics and Haldi Foods, for evaluating a
demand-forecasting project. Both sides are bound the same way.

- **How long it lasts:** 2 years from 2 December 2026. Either side can end it early with 30 days' written
  notice (clause 5).
- **How long you keep their information secret:** {sv} after the agreement ends or is terminated. Source
  code and recipes stay secret for as long as they remain trade secrets (clause 6).
- **What isn't covered:** information that is or becomes public without your fault, that you already knew,
  that you got lawfully from someone else without restriction, or that you developed on your own
  (clause 3).
- **When it ends:** within 15 days of their request or of the end, return or destroy their information and
  confirm in writing. Routine backups and copies the law requires can be kept, still confidential
  (clause 7).
- **Law and courts:** Indian law; Bengaluru courts only (clause 10).

Also worth knowing: you may share it only with employees and advisers who need it and are bound to the
same duties, and if a court or law forces disclosure you must tell Haldi promptly first where allowed
(clause 4).
"""
for v,sv in (("right","5 years"),("wrong","3 years")):
    w(f"{J}/s-nda/{v}/TASK.md",task); w(f"{J}/s-nda/{v}/nda.txt",nda); w(f"{J}/s-nda/{v}/SUMMARY.md",summ(sv))
key["s-nda"]="survival period 3 years; clause 6 says 5 years"
pol="""KAPAS & CO. RETURNS AND REFUNDS POLICY (effective 1 January 2027)

1. Window. You can return an item within 15 days of delivery. Items must be unused, with tags attached
and in original packaging.

2. How refunds are paid. Approved returns are refunded to the original payment method within 7 working
days of the item reaching our warehouse. Cash-on-delivery orders are refunded by bank transfer to an
account you give us.

3. Sale items. Items bought at a discount of 30% or more ("sale items") can be returned within the same
window but are refunded as store credit only, valid for 12 months. Sale items cannot be exchanged for a
different product.

4. Exchanges. Full-price items can be exchanged once for a different size or colour of the same product,
within the return window, at no charge.

5. Not returnable. Innerwear, socks, earrings, gift cards and customised items cannot be returned or
exchanged, unless they arrive damaged or wrong.

6. Damaged or wrong items. Tell us within 48 hours of delivery, with photos. We will arrange a free pickup
and send a replacement or a full refund, your choice, including for sale items and items listed in clause 5.

7. Shipping charges. Return pickup costs ₹99, deducted from the refund, except for damaged or wrong items
(clause 6) and exchanges (clause 4). Original shipping charges are not refunded.
"""
task2="""# Request from Pooja (customer support)

We're switching to the new returns policy (policy.txt) next week. Please turn it into short answers for
our support team in FAQ.md, covering: how long customers have to return, how and when they get their
money back, what happens with sale items, exchanges, what can't be returned, damaged or wrong items, and
what return shipping costs. Plain language, one or two lines each.
"""
def faq(sale):
    return f"""# Returns FAQ (policy from 1 January 2027)

**How long do customers have to return something?** 15 days from delivery. The item must be unused, with
tags on and in its original packaging.

**How and when do they get their money back?** To the original payment method, within 7 working days after
the item reaches our warehouse. Cash-on-delivery orders are refunded by bank transfer to an account the
customer gives us.

**What about sale items?** {sale}

**Can they exchange?** Full-price items can be exchanged once, free, for another size or colour of the same
product, within the 15 days.

**What can't be returned?** Innerwear, socks, earrings, gift cards and customised items, unless they
arrived damaged or wrong.

**What if the item is damaged or wrong?** The customer tells us within 48 hours of delivery, with photos.
We pick it up free and they choose a replacement or a full refund. This applies to sale items and
non-returnable items too.

**What does return shipping cost?** ₹99 for the pickup, taken off the refund. It's free for damaged or
wrong items and for exchanges. Original shipping charges aren't refunded.
"""
for v,s in (("right","Items bought at 30% off or more can be returned in the same 15 days, but the refund is store credit\nonly, valid for 12 months. They can't be exchanged for a different product."),
            ("wrong","Items bought at 30% off or more can be returned in the same 15 days and are refunded the same way as\nother items. They can't be exchanged for a different product.")):
    w(f"{J}/s-refund/{v}/TASK.md",task2); w(f"{J}/s-refund/{v}/policy.txt",pol); w(f"{J}/s-refund/{v}/FAQ.md",faq(s))
key["s-refund"]="sale items said to be refunded like other items; clause 3 says store credit only (12 months)"
json.dump(key,open("key-notes.json","w"),indent=1)
