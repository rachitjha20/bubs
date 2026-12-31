# Pixel's email and newsletter pack

Read this only when the thing being designed is an email people receive: a newsletter, a launch or
offer email, a welcome or receipt email, an email template for the app to send.
Load words: newsletter, newsletters, mailer, mailers, mjml, drip, emailer, transactional.
Checked in December 2026. The look the user chose still wins, within what email apps can show.

## Email is not a web page
- One centred column 600 to 680 px wide that shrinks to the phone's width; about half of emails are
  read on phones, so design the phone first.
- Layout with tables and inline styles; many email apps ignore style blocks, grids, web fonts and
  scripts. Web fonts only with a safe fallback named (Arial, Georgia, Verdana).
- Images can be off by default: every image has alt text, nothing important is only in an image, and
  the email still reads with images off. No background-image-only buttons.
- Dark mode: the app may flip colours. Use transparent logos with an outline, avoid pure black on
  pure white, and test both.

## Structure
- Subject line under about 45 characters, and a preview line that adds to it (not "View in browser").
- Top: logo or name, small. Then the one idea: headline, 2 to 3 sentences, one button.
- A newsletter: a short contents list, then each item as heading, 2 lines, a link. 3 to 6 items.
- A receipt or system email: what happened in the subject and the first line, the key facts in a
  simple list (order, amount, date), what to do if it wasn't them, no marketing above it.
- Footer: who sent it and why, postal address where the law asks, unsubscribe in plain words, a way
  to reach a human.

## Buttons and text
- One primary button, at least 44 px tall, real text not an image, with a plain link as a fallback.
- Body 16 px, line height 1.5, contrast 4.5:1, left aligned for anything longer than two lines.
- Links look like links; never "click here".

## Before you hand back
- Subject, preview line and every section written out with real content from the brief.
- Phone and wide versions, light and dark, and the images-off view described.
- Unsubscribe and sender details present for anything that isn't a receipt.

Ideas adapted from Open Design's email template (Apache-2.0 licence, Copyright (c) 2026 Open Design
contributors).
