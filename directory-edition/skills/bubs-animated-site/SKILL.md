---
name: bubs-animated-site
description: "Build a storytelling or scroll-animated website from a sequence of frames, generated with an image tool or drawn in code, with the frame speed tuned so it plays smoothly on phones. Use when someone asks for a scrollytelling page, an animated landing page, an Apple-style scroll animation, a frame-by-frame story, an image sequence on scroll, AI-generated frames for a site, or a site that animates as you scroll, even if they don't say frames."
---

# Animated storytelling site

Read the `bubs` skill's SKILL.md first (in the `bubs` folder next to this skill's folder). It holds the
protocol this skill runs on: triage, tight briefs, token rules, and how to work when you can't spawn
agents. Role cards are in that folder's `roles/`. Keep brief notes on task state when 2 or more roles
run; a single-role run needs none.

Roles: ✍️ content-writer (the story), 🎨 designer (storyboard, style sheet, keyframes), 💻 developer
(in-betweens and the player), then 🧪 qa-tester (frame speed, mobile, reduced motion) and 🪞 design-critic
(taste) in parallel, from the `animated-site` team. The craft is in the `bubs` skill's
`references/frame-sequence.md`: every brief points to it.

1. **Story first.** Five to eight beats: what the viewer should understand at each, the copy beside
   it, and how long it lasts. Agree them with the user before any frame exists, and keep their
   description of the look in their own words as taste notes.
2. **Style sheet and keyframes.** The designer fixes canvas size, palette, line, camera and light, then
   draws one keyframe per beat. Show the keyframes to the user: changing a still is cheap, changing
   200 frames isn't. The check: one keyframe per beat, all on the style sheet.
3. **Frames.** Choose the method in the brief (section 3 of the reference). If an image generator is
   among your tools, use it, with the `bubs` skill's `references/image-prompting.md` in the designer's
   brief: a style anchor pasted verbatim, 3–4 candidates for the first keyframe, then every frame
   anchored to the approved one (reference image or seed), deltas only, a prompt log, and the
   generation count agreed with the user first. Otherwise the designer writes the prompt sheet and the
   user runs it. No generator: code-drawn SVG with scripted in-betweens, or frames from footage. Then
   check the frame folder: numbering gaps, mixed sizes and weight fail it, and work out how long the
   motion and the scroll will be.
4. **The player.** Build it as the reference describes: an fps cap (12 for illustration, 24 for
   footage), 10–14 px of scroll per frame on phones, at most 2–3 frames per tick so a flick catches up
   instead of jumping, no loop while idle, paused off-screen, one still per beat under reduced motion,
   progressive loading, and draw counts QA can read. It is visual work, so it needs both checks.
5. **Check it.** Measure the page basics, then QA scrolls fast and slow at 375 px (touch) and 1440 px
   and reads the player's counts (draws per second at or under the cap, the largest jump at or under
   the step limit), and the design critic judges whether the frames look like one hand made them, from
   one screenshot of a contact sheet of every 6th frame rather than frame by frame. Close what a
   measurement settles yourself; spawn reviewers for the rest.
6. **Report:** the beats, the frame speed (fps, px per frame, frame count, total weight), measured
   playback, and what the user should look at first.

Keep it small: 60–180 frames and 4 MB at most for a page. A story that needs more frames needs fewer
beats.
