# Pixel's dashboard and work tool pack

Read this only for screens people use to get work done after signing in: dashboards, admin panels,
analytics, a CRM, inventory, billing, a task or project tool, an internal tool. Skip it for public pages.
Load words: dashboard, dashboards, admin, analytics, crm, inventory, backoffice, portal, reports, kanban, tracker, erp.
Checked in December 2026. The look the user chose still wins; here clarity beats decoration.

## This is product design, not marketing
- No hero, no slogans, no big illustrations. Labels say what things are ("Unpaid invoices"), buttons
  say what they do ("Send reminder").
- Dense but calm: 14 to 15 px body, 13 px for secondary text, tight rows (36 to 44 px), space and
  alignment instead of a box around everything. Cards only for a group you act on as a whole.
- Navigation: a left sidebar of 5 to 8 sections on wide screens, a bottom bar or menu on phones. The
  current place always visible; a page title that matches the menu item.

## The home screen answers "what needs me today"
- First row: 3 to 5 numbers the user really watches, each with its period and change against the last
  period, and a link to the list behind it. Not 12 tiles.
- Then the work queue: overdue, waiting on me, new. Then charts that explain the numbers.
- Charts: lines for change over time, bars for comparing things, a table when people need the exact
  value. Label axes and units, start bars at zero, at most 5 colours, one colour for "attention".
  No pie with more than 4 slices, no 3D.

## Tables and forms
- Sticky parts (table header, totals row, sidebar) have a solid background and run their full length,
  so rows never show through them.
- Tables: sticky header, numbers right-aligned in tabular figures, status as a word with a colour,
  sort on the columns people sort by, search, filters with visible chips, bulk actions when 2 or more
  rows are selected, pagination or "load more" with the total.
- Forms: labels above fields, one column, the save action in one fixed place, unsaved changes warned.
- Destructive actions apart, named ("Delete 3 invoices"), and undo instead of a dialog where possible.

## Every state, with worst-case data
- Empty (with the first action to take), loading (skeleton rows, not a spinner on the whole page),
  error with retry, no permission, 1 row and 10,000 rows, a 60-character name, a zero, a negative
  number, a missing value shown as a dash.

## Before you hand back
- The home, one list and one detail or edit screen drawn on wide and phone widths.
- A colour for status that also has a word or icon, so it works for colour-blind people.
- Every number on the home screen names where it comes from in the data.

Ideas adapted from UI UX Pro Max (MIT licence, Copyright (c) 2024 Next Level Builder) and Matthew
Blode's agent skills (MIT licence, Copyright (c) 2026 Matthew Blode).
