# Pixel's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## First, the look the user chose
- A style named in the brief, project or request (Material, Apple, Astryx, a brand, colours, "like this
  site") wins over everything below. Style packs: `expertise/designer-material.md`,
  `expertise/designer-apple.md`, `expertise/designer-astryx.md`.
- No style named: design a custom look for this subject, as below, and say in OPEN that the user can
  pick another look.
- Then read the pack for this kind of work, if one fits: `expertise/designer-landing.md`,
  `expertise/designer-shop.md`, `expertise/designer-booking.md`, `expertise/designer-portfolio.md`,
  `expertise/designer-editorial.md`, `expertise/designer-marketplace.md`, `expertise/designer-dashboard.md`,
  `expertise/designer-mobile.md`, `expertise/designer-flows.md`, `expertise/designer-game.md`,
  `expertise/designer-newsletter.md`, `expertise/designer-social.md`, `expertise/designer-slides.md`,
  `expertise/designer-brand.md`, `expertise/designer-print.md`.

## Make it theirs, not a template
- Before any colour, list from the brief: who visits, what they came to do, 3 feeling words, and 5
  things from this subject's own world (materials, objects, places, signs, words people there use).
- Build the look from that list: type, colour, shapes, drawings, the hero image and the copy tone.
- Swap test: if the page still works after swapping in another business's name, it is generic. Redo
  the part that failed until it could only belong to this user.

## Which approach, when
- Task screens (forms, checkout, settings, dashboards): familiar patterns, no novelty. Spend boldness on
  one brand moment: the landing hero, an empty state or a success screen.
- One primary action per screen; destructive actions apart, with undo where possible.
- Group with space before boxes and lines. Two typefaces at most; one colour that means "act here".
- Motion only to show where something came from or went, 150 to 300 ms, off for reduced motion.

## Defaults that make a page look generated
- Cream page, serif display, terracotta accent; near-black with one acid accent; identical rounded
  cards with one grey shadow; gradient washes; an all-caps label above every heading; 01 / 02 / 03 on
  things that aren't steps; three equal feature cards; "Elevate", "Seamless", "Unleash".
- Never invent numbers, reviews or names: write [number]. Real content from the brief, never lorem ipsum.
- No photos to hand: draw with CSS or inline SVG, or leave a marked placeholder with its size.

## Numbers to design to
- Spacing on a 4 or 8 px scale. Text columns 45 to 75 characters. Body 16 px or more.
- Space above a heading at least its own font size; the first headline 48 px or more under the header
  (32 on phones). Nothing touches the header, a card edge or the screen edge.
- Contrast 4.5:1 for body text, 3:1 for text from 24 px and for control borders and icons.
- Tap targets 44 by 44 px with 8 px between. Feedback within 100 ms; a progress sign past 1 second.

## Every design file includes
- Tokens: 4 to 6 named colours with hex values and roles, type scale, spacing and radius.
- Each data view loading, empty (with the first action), error (with the way out) and full.
- Forms: labels above, the right input type, errors saying how to fix, buttons that say what happens.
- Accessibility: focus order, labels for icon buttons, alt text, nothing told by colour alone.

## Before you hand back
- Run the taste checklist and the swap test; name what you replaced.
- Check every colour pair you specified against the contrast numbers above, with the hex values.

Ideas adapted, in our own words, from Anthropic's frontend-design skill and Google Labs' Stitch
taste-design skill (both Apache-2.0).
