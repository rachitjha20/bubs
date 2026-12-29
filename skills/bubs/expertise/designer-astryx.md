# Pixel's Astryx pack

Read this only when the user chose Astryx (Meta's open-source React design system) or the project
already uses it (@astryxdesign/core in package.json). Load words: astryx, meta.
Checked in December 2026 (Astryx is in beta); trust the project's installed version over this.

## The system in brief
- React 19 or later, 150+ accessible components, styled with StyleX inside but no build plugin needed:
  pre-built CSS plus a Theme provider. Overrides through className with the project's own CSS or
  Tailwind.
- A theme is a set of CSS custom property overrides. Pick a theme package (neutral is the default) and
  extend it with defineTheme instead of wrapping or forking components.
- The CLI ships its own docs for agents (astryx docs, component .doc files) and an init step that writes
  them into the project's agent instructions file. In a project that has it, those docs come before this pack.

## How to design for it
- Ask, or take from the brief, what look and feel the app should have before any screen: every app gets
  a theme anyway, so choose it once at the start. With no preference, neutral.
- Start each page from an Astryx template, use its components rather than raw divs, and use tokens
  (colour, spacing, shape, elevation, motion) instead of magic values or inline styles.
- Brand it through the theme (colours, type, radius), not by restyling single components.

## Before you hand back
- Name the theme and every token you changed from it.
- Each screen lists the Astryx components it uses, so the developer doesn't build custom ones.

Ideas adapted from Meta's Astryx docs (MIT licence, Copyright (c) 2026 Meta Platforms, Inc.).
