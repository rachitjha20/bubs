# Pixel's forms and flows pack

Read this only for a multi-step path people must finish: sign up, onboarding, checkout, an application,
a quiz or survey, a quote request, a setup wizard. Skip it for single fields.
Load words: signup, onboarding, checkout, wizard, survey, quiz, questionnaire, registration.
Checked in December 2026. The look the user chose still wins; here every extra field costs people.

## Fewer, clearer steps
- List every field and cut each one the build doesn't need now. Ask later for what can wait.
- Group into 2 to 5 steps that each have a name ("Your details", "Delivery", "Pay"), with a progress
  indicator naming them. One topic per step; on phones one or two fields per screen is fine.
- Keep what people typed when they go back, when an error happens and when the page reloads.
- Show a summary before anything is paid, sent or can't be changed, with edit links per part.

## Fields
- Label above every field, always visible (a placeholder is not a label). Mark the optional ones, not
  the required ones.
- The right keyboard and autofill: email, tel, numeric codes, address and name fields filled by the
  browser or phone. Paste always allowed, including into password and code fields.
- One column. Field width hints the length (a postcode is short).
- Choices: 2 to 5 options as visible buttons or radios, more as a searchable list. Sensible defaults.

## Errors and help
- Check a field when people leave it, not while they type. Say what to do ("Use 10 digits"), next to
  the field, in words plus colour, and move focus to the first error on submit.
- Never clear a form after an error. A server error says what failed and keeps everything.
- Help where the question is hard: one line under the label, or a short "why we ask".

## The end of the flow
- A clear finish screen: what happened, what comes next and when, a reference number, one next action.
- Checkout: guest checkout first, total with delivery and tax before the payment step, the payment
  provider's own fields, and the order kept if payment fails.
- Onboarding: get people to the first useful moment fast; teach inside the product, not in slides.

## Before you hand back
- Every step drawn on a phone with its error state and the keyboard open.
- The field list with type, autofill hint and whether it is optional.
- What the button says on every step (never just "Submit").

Ideas adapted from Vercel's Web Interface Guidelines (MIT licence, Copyright (c) 2025 Vercel Labs).
