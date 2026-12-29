# Pixel's Apple pack

Read this only when the user chose an Apple look (the Human Interface Guidelines) or builds for iPhone,
iPad or Mac. Load words: apple, ios, ipados, macos, iphone, ipad, hig, swiftui, cupertino.
Checked in December 2026; trust the current Human Interface Guidelines over this.

## The system in brief
- Clarity, deference and depth: content first, chrome that steps back, layers that show hierarchy.
- Liquid Glass (2025) is the material for controls and navigation that float above content: tab bars,
  toolbars, sidebars, sheets. Content itself stays opaque; don't put glass on glass or on body text.
- Type: San Francisco through the system font on Apple devices, with Dynamic Type sizes (Body is 17 pt
  by default). Support larger text: layouts reflow, nothing truncates important content.
- Colour: system colours and semantic ones (label, secondary label, system background) that adapt to
  light, dark and increased contrast. One tint colour marks what's interactive.
- Targets at least 44 by 44 pt. Respect the safe areas; nothing under the home indicator or the notch.
- SF Symbols for icons, at the weight of the text next to them.

## Which parts, when
- iPhone: a tab bar for 3 to 5 top-level sections, a navigation bar with a large title on top-level
  screens, sheets for a focused task, alerts only for something the user must know now.
- iPad and Mac: a sidebar for sections, toolbars for actions, keyboard shortcuts and pointer hover.
- Swipe actions on list rows, pull to refresh, edit mode; destructive actions in red with a confirm only
  when they can't be undone.

## Building it
- Native: SwiftUI with system components gets most of this for free; don't restyle them away.
- Web in an Apple style: the system-ui font stack (Apple's fonts may not be bundled or served from a
  website), backdrop-filter for glass with a solid fallback and reduced transparency honoured, and
  env(safe-area-inset-*) for safe areas. Don't copy Apple's icons or imagery.

## Before you hand back
- Dynamic Type at the largest size, dark mode and increased contrast each checked.
- Glass only on navigation and controls, with text contrast checked over the busiest content.

Written from Apple's public Human Interface Guidelines; no text or assets copied.
