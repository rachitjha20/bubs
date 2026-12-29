# Pixel's Material pack

Read this only when the user chose Material (Google's design system) or the project already uses it.
Load words: material, m3, android.
Checked in December 2026; trust the project's installed packages over this.

## The system in brief
- Material 3 builds every colour from one seed (source) colour into roles: primary, secondary,
  tertiary, error, surface, and an "on" colour for text on each, plus container variants. Specify the
  roles, not loose hex values, and keep light and dark schemes from the same seed.
- Type scale: display, headline, title, body and label, each large, medium and small. Body large is
  16 px. One family (the brand's, or Roboto / Roboto Flex) is normal.
- Layout on a 4 dp grid (8 dp for most spacing). Window classes: compact under 600, medium 600 to 839,
  expanded 840 and over. Navigation bar on compact, navigation rail on medium, a drawer or rail on
  expanded.
- Shape scale from none to full (pill). Elevation is shown mostly with surface tone (surface container
  lowest to highest), shadows only where something floats.
- States as overlays on the colour: hover 8%, focus and pressed 10%, dragged 16%. Focus is always
  visible.

## Which parts, when
- Top app bar, navigation bar or rail, FAB for the one main creation action per screen, cards only for
  grouped content you can act on, lists for most collections, dialogs only for decisions that block.
- Snackbars for short confirmations with an undo; never for errors that need action.
- Expressive Material (2025) adds bolder shapes, motion springs and emphasis; use it for brand moments,
  not for every control.

## Building it
- Web: Material Web (@material/web) has been in maintenance mode since 2024; check its status before
  choosing it. In React, MUI is the usual Material library; check which Material version it implements.
  Plain CSS custom properties named after the roles (md-sys-color-primary and so on) work anywhere.
- Android: Jetpack Compose Material 3 is the reference implementation.
- Material Theme Builder makes the role colours from a seed; name the seed in the design file.

## Before you hand back
- Every colour you used is a role, with its "on" pair, and both meet 4.5:1 for text.
- Compact, medium and expanded layouts are each described.

Written from Google's public Material 3 guidance; no text copied.
