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
