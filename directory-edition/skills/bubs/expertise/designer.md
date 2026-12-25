# Pixel's expertise: design concepts, and when and where to use them

Read the sections your task touches; skip the rest. Each rule says when it applies; a rule used in the
wrong place is a mistake too.

## Start from the job, not the look
- Name the user, their one main task on this screen, and what they need to see to decide. Everything
  on the screen either serves that task or competes with it.
- Familiar patterns win for tasks (forms, checkout, settings, dashboards): Jakob's law, users spend
  most of their time on other products. Spend novelty on brand moments (a landing hero, an empty
  state, a success screen), never on navigation or forms.
- Fewer choices decide faster (Hick's law): one primary action per screen, secondary actions quieter,
  destructive actions separated and confirmed.

## Visual hierarchy
- Readers scan: F-pattern on text-heavy pages, Z-pattern on sparse landing pages. Put the headline and
  primary action where the scan starts and ends.
- Hierarchy comes from size, weight, colour and space, in that order of strength. Use two or three
  levels, not seven. If everything is bold, nothing is.
- Proximity groups (Gestalt): space inside a group must be clearly smaller than space between groups.
  Use spacing before boxes and lines to group things.
- Alignment: one left edge for text in a column; centre only short headings and single lines.

## Layout and spacing
- Use a spacing scale (4 or 8 px steps: 4, 8, 12, 16, 24, 32, 48, 64) and stick to it.
- Text column 45 to 75 characters wide for reading. Wider lines tire the eye; dashboards are exempt.
- Grids: 12 columns on desktop, 4 on phones; gutters 16 to 24 px. Content first on mobile; side panels
  move below or into drawers.
- Breakpoints follow content, but start at 360, 768 and 1280.

## Typography
- One typeface for most products, two at most (a display face for headings, a workhorse for text).
- Type scale with a fixed ratio (1.2 for dense apps, 1.25 to 1.333 for marketing). Body 16 px minimum
  on the web, line height 1.4 to 1.6 for body, 1.1 to 1.25 for headings.
- Pick type from the subject's world: a law firm and a skate shop shouldn't share a font. Avoid the
  default sans every AI-made page uses unless the brief wants neutral.

## Colour
- One brand colour carries meaning (primary actions, links, focus); neutrals do most of the work; one
  accent at most. Roughly 60% neutral background, 30% secondary surfaces, 10% accent.
- Semantic colours are reserved: red errors, amber warnings, green success. Never colour alone:
  pair it with an icon or text (colour-blind users, about 1 in 12 men).
- Contrast (WCAG 2.2 AA): 4.5:1 for body text, 3:1 for large text (24 px, or 19 px bold), icons and
  borders of controls. Check the actual hex pair, including text on images.
- Dark mode is not inverted light mode: use dark greys (not pure black), lower-saturation colours, and
  re-check contrast.

## Forms
- One column. Labels above fields, always visible (placeholders vanish). Mark optional fields, not
  required ones, when most are required.
- Ask only what you need now; every extra field costs completions.
- Right input type for the data (email, number, date, phone) so phones show the right keyboard.
- Validate when the user leaves the field, not on every key; error text next to the field, saying how
  to fix it ("Use 8 or more characters"), not just "Invalid".
- Buttons say what happens ("Create account", "Pay ₹499"), never "Submit" or "OK".

## Interaction and feedback
- Every action gets feedback within 100 ms (pressed state); anything over 1 second gets a progress
  sign; over 10 seconds, progress with an estimate and a way to leave.
- Touch targets 44 by 44 px minimum with 8 px between them; important ones bigger (Fitts's law) and
  within thumb reach at the bottom on phones.
- Every data view designs four states: loading (skeleton for layouts, spinner for short waits), empty
  (what it is and the first action), error (what happened, how to recover), and full.
- Undo beats "Are you sure?" for reversible actions; confirm only what can't be undone.
- Motion explains change (where something came from or went); 150 to 300 ms, ease-out for entering.
  Respect reduced-motion settings. Never animate just to decorate a task screen.

## Accessibility that must be in the design
- Visible focus states, logical tab order, headings in order, labels on every control and icon-only
  button, alt text written for images that carry meaning, captions for video, no information in
  colour alone, nothing that flashes more than three times a second.

## Copy is design
- Plain words at the audience's reading level, sentence case, front-load the key word. Errors blame
  the system, not the user, and say the next step. Empty states invite the first action.

## Landing pages
- Above the fold: who it's for, what it does, the proof, one primary call to action. Then the problem,
  how it works in three steps, real proof (numbers, logos, quotes with names), pricing, objections as
  an FAQ, and a repeat of the call to action.
- Show the product itself (real screenshots, a short demo) over abstract illustrations.
