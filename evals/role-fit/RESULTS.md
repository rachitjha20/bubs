# Role packs: old vs new, judged blind (31 Dec 2026)

Question: do the new role packs (every role writes the user's own brief first and checks its work
against it, plus topic packs for launches, outreach, cash flow and contracts) make ordinary work feel
made for this user, without inventing facts?

Setup
- 6 ordinary jobs, one per role: a tiffin launch plan (marketer), a coffee roaster's cold emails
  (sales), a refund reply for a yoga studio (support), a design studio's 90-day cash picture (finance),
  a freelance contract review (legal), a bakery order site spec (product manager). Jobs: `j1.txt` to
  `j6.txt`.
- Each job written twice with the old packs (main at 0e81e09) and twice with the new ones, by Claude
  Sonnet 5.6 test agents, one agent per draft, same prompt (`gen_prompt.txt`) except the pack files.
- One Claude Opus 5.5 judge per job saw both pairs in random order with no labels (`judge.txt`), scored
  fit to this user, professional quality and invented facts (1-10, count), and picked one per pair.
- No paid runs: nothing used the owner's provider keys.

Results (12 pairs)
| | picked | fit (sum) | quality (sum) | invented facts |
|---|---|---|---|---|
| old packs | 4 | 95 | 92 | 9 |
| new packs | 8 | 102 | 95 | 9 |

- Clear gains: marketer 2 of 2, support 2 of 2, finance 2 of 2 (same correct numbers, better
  answer to "can I hire", runway shown).
- Split: sales 1 of 2, product manager 1 of 2 (the judge called the losing drafts close).
- Lost: legal 0 of 2. The new contract pack rated by clause type and played down an open-ended
  "payment after final approval". The pack was changed (rate by cost to this user, payment tied to
  approval is critical for a freelancer, answer sign/do not sign first with a walk-away point). A rerun
  of the legal job then won 2 of 2, but that job was used to fix the pack, so it is no longer held out.
- Invented facts did not go down (9 and 9).
- Quality moved little (+3 over 12 pairs); most of the gain is fit, which is what the change targets.

Limits: n=2 per job and version, one writer model and one judge model, a judge from the same model
family, and one role at a time (no full team run). Treat the result as "better fit on most ordinary
jobs, not proven on harder ones".

## Round 2: invented facts, and new jobs nobody tuned on (31 Dec 2026)

What the first round's drafts invented (an audit of all 24 drafts, 55 unlabelled items): mostly
customer terms and promises the user never set (a referral reward, a "skip by 9 pm" rule, "I'll email
you by 8 January"), reworded business facts ("ships in 48 hours" became "arrives in 48 hours", an
invented phone line) and legal or tax rules stated with no "check with a lawyer". Fix in all 29 packs:
anything the user didn't give goes in [brackets] and in a "For you to confirm" list at the end; the
user's facts stay word for word; legal, finance, people and security packs mark laws and tax dates
"confirm with a ..." unless a source is named.

Then 8 new jobs, none used to write or tune the packs (`round2/k1.txt` to `k8.txt`): a dental
clinic's software contract (legal), a coworking price objection (sales), a gym class booking spec
(product manager), laundry pricing code with tests (developer), a school fee system (architect), a
salon's revenue drop (data analyst), a first barista hire (people lead), a cloud kitchen's routines
(operations). Same method: 2 drafts per version by Claude Sonnet 5.6, one blind Claude Opus 5.5 judge
per job, which also listed every invented item.

| | picked | fit (sum) | quality (sum) | invented items |
|---|---|---|---|---|
| old packs | 6 | 134 | 129 | 34 |
| new packs | 10 | 134 | 131 | 9 |

- Invented items fell from 34 to 9. This is the clearest change, and the main reason the judge picked
  the new drafts for the gym spec, barista hire and kitchen routines (2 of 2 each).
- Fit did not move on these jobs (134 and 134): the old packs already used the user's details well.
- The fresh contract: new 1 of 2, the other judged equal in quality (old picked for a ready-to-send
  message to the vendor). Not a loss in substance, not a clear win either.
- Code: both versions got every pricing rule right in both drafts (checked by running each draft's own
  tests and four hand-worked orders). New picked 2 of 2 for smaller things (exact paise, itemised bill).
  Correctness is at ceiling here.
- Lost: sales 0 of 2 (the new draft offered a discount wider than the seller allowed, and answered
  "a cafe is basically free" less directly) and data analyst 0 of 2 (the old drafts ended with a dated
  action plan). Architect split 1 and 1.
- After these results the sales pack now says to answer the exact objection in the buyer's numbers and
  offer only the concessions allowed, word for word, and the data analyst pack says to end with dated
  actions. Those two fixes were written after seeing these jobs and are not yet tested on fresh ones.

## Round 3: sales and data analyst retested, and do user limits hold? (31 Dec 2026)

Rule added to all 29 packs first: limits the user set (discount, budget, price, dates, hours, headcount,
capacity) are hard; never exceeded, widened or applied beyond their condition; if more is needed, say
so to the user, never to the customer.

Limit audit of all 56 earlier drafts (rounds 1 and 2, written before this rule): 1 break in old drafts,
2 in new (a coworking discount applied to plans the owner hadn't named, and "ships in 48 hours" turned
into "reaches you in 48 hours"). Every other limit held in every draft.

4 fresh jobs (`round3/`), 2 drafts per version, blind Opus judge that also counted limit breaks:
a payroll software price objection with an 8% annual-only cap and a catering proposal inside a fixed
budget (sales); a bicycle rental shop's price rise question and an Instagram ads review with a budget
cap (data analyst).

| | picked | fit | quality | invented | limit breaks |
|---|---|---|---|---|---|
| old packs | 2 | 69 | 65 | 4 | 0 |
| new packs | 6 | 71 | 67 | 1 | 0 |

- Data analyst: new 4 of 4 (after 0 of 2 in round 2). Kept.
- Sales: new 2 of 4 (lost both payroll replies, the old one gave a clearer path to close). Across all
  fresh sales jobs the new sales pack won 2 of 6, so the sales pack and its outreach pack were taken
  out and sales stays on the old pack.
- No limit was broken in any of the 16 drafts, old or new.
