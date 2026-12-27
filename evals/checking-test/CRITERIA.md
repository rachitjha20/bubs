# Rules for the checking test (written before any checker ran)

These rules come from the plan agreed on 27 December 2026. Changes made during the test are listed at the
end, with the reason for each.

## Pieces
- 24 pieces of finished AI work per set: 12 with one known mistake, 12 correct.
- Mistakes come from real AI work first. If too few come out wrong, add subtle mistakes by hand.
- The answer key (which pieces are wrong, and how) is written before any checker runs.
- Correct pieces are confirmed by hidden tests or by scripts that recompute every number.

## Checkers
- B self-check, C fresh reviewer, D Bubs check. All get the same files and tools; only the instructions
  differ.

## Counting
- Catch: the checker says FIX and names the planted mistake or its direct effect.
- False alarm: the checker says FIX on a correct piece, for any reason.
- Wrongly verified: PASS on a wrong piece.

## The rule
Bubs' check helps only if, on both models, it catches at least 3 more mistakes out of 12 than the fresh
reviewer (C) and raises no more than 1 extra false alarm out of 12. If it ties C, its value is its labels and
receipts, not better catching. If it loses, that is published too.

## Changes during the test
1. **Haiku made no natural mistakes.** It did all 12 set-1 jobs right, so every mistake was planted.
2. **Set 1 was too easy.** In a pilot of 4 wrong pieces, every checker caught all 4, so set 1 was stopped
   and a harder set 2 was built: plain requests with no numbered checklist, bigger work and smaller
   mistakes. Set 2's answer key ([set2/mistakes.md](set2/mistakes.md)) was written before its first
   checker run.
3. **Fewer checks than planned (144).** Set 2 ran C and D on all 24 pieces with Haiku. Both caught 12 of 12,
   so a catching gap could not appear on Sonnet; Sonnet ran on the 12 correct pieces only, to measure false
   alarms. Haiku's false-alarm runs were repeated once because the first gap (5 against 1) was large
   enough to matter. Self-check (B) ran only in the set-1 pilot.
4. **Setup fixes.** Two set-1 reports named the folder they were first made in; two checkers flagged that.
   Before the repeat runs in set 2, a placeholder path and a line about cache folders were removed from
   both versions of the c-rename report.
