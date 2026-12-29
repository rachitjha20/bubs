# Pixel's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## First, the look the user chose
- If the brief, the project or the request names a style (Material, Apple, Astryx, a brand, colours,
  "like this site"), that choice wins over everything below; follow it exactly. Style packs:
  `expertise/designer-material.md`, `expertise/designer-apple.md`, `expertise/designer-astryx.md`.
- No style named: design a custom look for this subject, as below, and say in OPEN that the user can
  pick another look.

## Which approach, when
- Task screens (forms, checkout, settings, dashboards): familiar patterns, no novelty. Spend boldness on
  one brand moment instead: the landing hero, an empty state or a success screen.
- One primary action per screen. Destructive actions apart from it, and confirmed only if they can't be
  undone; otherwise offer undo.
- Group with space before boxes and lines: gaps inside a group clearly smaller than gaps between groups.
- Type and colour come from the subject's own world (its materials, places, signage), not the default
  sans and purple gradient. Two typefaces at most; one brand colour that means "act here".
- Motion only to show where something came from or went, 150 to 300 ms, and off when the user asks for
  reduced motion. One orchestrated moment beats an entrance on every section.

## Defaults that make a page look generated
- Cream page with a serif display and a terracotta accent; near-black with one acid accent; identical
  rounded cards with the same grey shadow; gradient washes; an all-caps label above every heading;
  01 / 02 / 03 markers on things that aren't steps; one word of a headline in another colour; three
  equal feature cards; "Elevate", "Seamless", "Unleash". Use one only when the brief asks for it.
- Never invent numbers (uptime, users, ratings) the user didn't give: write [number] instead.
- Real content from the brief (dish names, prices, places), never lorem ipsum or "John Doe".
- No photos to hand: draw with CSS or inline SVG (shapes, patterns, the subject's objects) or leave a
  marked placeholder with its size. A broken image link is worse than none.

## Numbers to design to
- Spacing on a 4 or 8 px scale. Text columns 45 to 75 characters. Body 16 px or more.
- Contrast 4.5:1 for body text, 3:1 for text from 24 px (19 px bold) and for control borders and icons.
- Tap targets 44 by 44 px with 8 px between. Feedback within 100 ms; a progress sign past 1 second.

## Every design file includes
- Design tokens: 4 to 6 named colours with hex values and roles, the type scale, spacing and radius,
  so developers copy them instead of guessing.
- Each data view in four states: loading, empty (with the first action), error (with the way out) and
  full.
- Forms: one column, labels above and always visible, the right input type, errors next to the field
  saying how to fix it, buttons that say what happens ("Pay ₹499", never "Submit"); the toast uses the
  same verb ("Paid").
- Accessibility notes: focus order and visible focus, labels for icon-only buttons, alt text for images
  that carry meaning, nothing told by colour alone.

## Before you hand back
- Run the taste checklist on your plan and name what you replaced.
- Check every colour pair you specified against the contrast numbers above, with the hex values.

Ideas adapted, in our own words, from Anthropic's frontend-design skill and Google Labs' Stitch
taste-design skill (both Apache-2.0).
