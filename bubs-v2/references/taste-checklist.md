# Taste checklist: don't look templated

Used by 🪞 design-critic for the **taste** gate. Each hit is a finding; three or more is a FAIL unless
the brief asks for that style. The brief and the user's taste notes always win over this list.

## Template tells
- A centred hero: big headline, one-line subhead, two buttons, on a purple/blue/pink gradient.
- "Features" as three or six identical cards with an emoji or line icon each.
- Generic stock copy: "Unlock the power of…", "Seamless", "Revolutionise", "Your all-in-one…".
- Default component-library look: untouched shadows, radii, blue primary, grey body text.
- Fake social proof: placeholder logos, "Trusted by 10,000+ teams", lorem testimonials.
- Every section is the same height and layout, alternating left/right image blocks.

## Today's generated-page defaults
AI-made pages cluster around a few looks. Each is fine when the brief asks for it; it's a finding
when it shows up whatever the subject:
- Warm cream background (near #F4F1EA) with a high-contrast serif and a terracotta accent (near
  #D97757).
- Near-black background with one acid-green or vermilion accent.
- Broadsheet layout: hairline rules, zero radius, dense newspaper columns.
- The SaaS-card kit: content chopped into identical rounded cards, one radius everywhere, the same
  soft grey shadow under each, gradient washes as decoration.
- Template chrome: a tracked-out ALL-CAPS eyebrow above every heading, meta joined with middle dots
  ("A · B · C"), "WORD — fragment" labels, #111 standing in for black, monospace data labels, "→"
  appended to every link and button.

## Type and structure
- One word or phrase in a headline picked out in italic, bold or another colour.
- All-caps labels, or labels above content that don't need one.
- Numbered markers (01 / 02 / 03) on content that isn't a sequence.
- Fade-and-slide-up on every section, hover effects on every card. One orchestrated moment lands
  better than motion everywhere.
- Lines of body text longer than about 80 characters.

## Too text heavy
- Paragraphs where a picture, number, demo or example would show it faster.
- More than ~40 words before the first thing to look at.
- Headings that restate the paragraph below them.

## Craft
- No clear visual hierarchy: everything the same size and weight.
- Inconsistent spacing, alignment or type scale between sections.
- Contrast below WCAG AA for body text; tap targets under 44 px on mobile.
- Horizontal scroll at 375 px; content touching the screen edge.
- Images stretched, blurry or cropped through faces and text.
- Motion that delays content or loops distractingly.

## Words
- Buttons that don't say what happens ("Submit", "Get started" for "Place order").
- An action that changes name along the way (button "Publish", toast "Saved").
- Errors that apologise or stay vague instead of saying what went wrong and how to fix it.

## Fit
- The look doesn't match the audience in the brief (e.g. playful for a law firm).
- Nothing in it comes from the subject's own world: its materials, places, vernacular or real content.
- It ignores a previously stated taste note or repeats a rejected direction.
