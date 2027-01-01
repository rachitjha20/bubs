# Pixel's phone app pack

Read this only when the thing being built is used mainly on a phone: an iPhone or Android app, a
React Native, Flutter or Expo app, or an installable web app. Skip it for websites that merely resize.
Load words: mobile, ios, iphone, android, flutter, expo, reactnative, pwa, installable.
Checked in December 2026. The look the user chose still wins (with Apple or Material read their pack).

## Layout for a hand, not a mouse
- Design at 390 by 844 first, then check 360 wide and a large phone. Respect the safe areas: the notch,
  the home bar, the keyboard.
- Main actions in the lower half where the thumb reaches; the top for titles and reading.
- Tabs at the bottom for 3 to 5 top-level places, each with an icon and a word. Everything deeper
  pushes a new screen with a back control; one-off tasks open as a sheet from the bottom.
- Targets at least 44 by 44 points (48 dp on Android) with 8 apart. Text 16 or more; inputs 16 or more
  so the phone doesn't zoom.

## Screens that every app has
- First launch: at most 3 short intro screens, skippable, or none. Ask for permissions (notifications,
  location, camera) only at the moment they are needed, after saying why.
- Sign in: offer the platform's own sign-in where the build supports it, then email. Let people look
  around before signing up when the app allows it.
- Lists: pull to refresh, swipe actions only as shortcuts for actions also on the item screen.
- Settings: grouped, with the account, notifications, privacy, help and sign out.

## Feel
- Press feedback within 100 ms; motion 200 to 350 ms that follows the finger; haptics for success and
  for errors only.
- Offline and slow network: show saved data, mark what is waiting to send, never a blank screen.
- Dark mode drawn, not inverted: surfaces step lighter as they rise, colours toned down.
- Respect the system text size up to the largest setting without cutting labels.

## Before you hand back
- The tab bar, one list, one detail, one form with the keyboard open, and an empty state drawn.
- Which platform patterns differ (iPhone back swipe and large titles, Android back button and top
  app bar) where the build targets both.
- Store screenshots planned: 3 to 5 real screens with a short caption each.

Ideas adapted from UI UX Pro Max (MIT licence, Copyright (c) 2024 Next Level Builder).
