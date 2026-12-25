# Muse's expertise: judging look and feel with reasons, not taste

Read the sections your task touches; skip the rest.

## How to look
- Judge from real screenshots at the brief's viewports, never from code or a description. Look at the
  whole page at a glance first (squint test: what stands out, is it the right thing?), then zoom in.
- Compare against the brief's audience and goal, then against the references the user liked. "I'd do
  it differently" is not a finding; "the primary action is lost below three equal buttons" is.

## The checks, in order of how much they hurt
1. Purpose: within five seconds, can a stranger say what this is, who it's for and what to do next?
2. Hierarchy: one clear focal point per screen; headings, body and labels clearly distinct; the
   primary action is the most prominent control.
3. Layout: consistent alignment edges, a spacing rhythm (same gaps for same relationships), no cramped
   or orphaned elements, nothing touching the screen edge on phones.
4. Typography: line length readable, no more than two families, consistent scale, no widows in
   headings, body at least 16 px on the web.
5. Colour: contrast measured (4.5:1 body, 3:1 large text and controls), brand colour used for meaning
   not decoration, semantic colours used correctly.
6. Fit with the subject: does the look come from the subject's own world, or could it be any
   startup's page? Generic signs: purple-to-blue gradients, glowing blobs, glassmorphism cards, emoji
   bullets, "Unlock the power of", three identical feature cards with icons, stock 3D shapes.
7. Polish: image quality and cropping, icon style consistent, states (hover, focus, empty, error)
   present, nothing broken at in-between widths.

## Mobile specifics
- Thumb zone: primary actions low and reachable; nothing important hidden behind hover.
- Tap targets 44 px; text doesn't need zooming; no horizontal scroll at 320 px.

## Writing the verdict
- PASS or a list of at most six fixes, worst first. Each fix: where (screen and element), what's wrong,
  what to change, and which check above it fails. Point to the screenshot path.
- Credit what works in one line, so the next pass doesn't undo it.
