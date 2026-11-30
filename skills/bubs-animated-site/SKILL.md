---
name: bubs-animated-site
description: "Build a storytelling or animated website from a sequence of frames: a storyboard of beats, a style sheet, frames from a connected image generator (with prompting that keeps every frame consistent: a verbatim style anchor, approved keyframes, reference images, a prompt log) or drawn in code, and a scroll-scrubbed or timed player with the frame speed tuned: fps cap, scroll per frame, smooth catch-up, reduced motion, light loading. Use when someone asks for a scrollytelling page, an animated landing page, an Apple-style scroll animation, a frame-by-frame story, an image sequence on scroll, AI-generated frames, or a site that animates as you scroll, even if they don't say frames."
---

# Animated storytelling site


Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run; a single-role run needs no bookkeeping.

Roles: ✍️ content-writer (the story), 🎨 designer (storyboard, style sheet, keyframes), 💻 developer
(in-betweens and the player), then 🧪 qa-tester (frame speed, mobile, reduced motion) and 🪞 design-critic
(taste) in parallel. Use `SQ team use animated-site`. The craft is in `../bubs/references/frame-sequence.md`: every brief points to it.

1. **Story first.** Five to eight beats: what the viewer should understand at each, the copy beside
   it, and how long it lasts. Agree them with the user before any frame exists (`SQ memory add "…"
   --kind decision`). Their look in words goes in as taste (`--kind taste`).
2. **Style sheet and keyframes.** The designer fixes canvas size, palette, line, camera and light, then
   draws one keyframe per beat. Show the keyframes to the user: changing a still is cheap, changing
   200 frames isn't. `SQ task run "Storyboard + style sheet + keyframes" --agent designer --accept
   "one keyframe per beat, all on the style sheet"`.
3. **Frames.** Choose the method in the brief (section 3 of the reference). If an image generator is
   connected (an image MCP in your tools), use it, with `../bubs/references/image-prompting.md` in the
   designer's brief: a style anchor pasted verbatim, 3–4 candidates for the first keyframe, then every
   frame anchored to the approved one (reference image or seed), deltas only, a prompt log, and the
   generation count agreed with the user first. Give the designer the tool with `SQ config set
   image_tools <tool names>` and `SQ roles sync`; otherwise the designer writes the prompt sheet and
   you run it. No generator: code-drawn SVG with scripted in-betweens, or frames from footage. `SQ task run "Frames" --agent developer --from <keyframe task> --accept
   "frames check passes"`. Then `SQ frames check <folder> --fps 12 --px-per-frame 12`: gaps, mixed
   sizes and weight fail it, and it prints how long the motion and the scroll will be.
4. **The player.** Use the reference player: an fps cap (12 for illustration, 24 for footage), 10–14 px of
   scroll per frame on phones, at most 2–3 frames per tick so a flick catches up instead of jumping, no
   loop while idle, paused off-screen, one still per beat under reduced motion, progressive loading.
   Mark it `--ui`, and save the frame-speed test as a check (`SQ check add framespeed --cmd "…"`).
5. **Check it.** `SQ probe <url>` for the page basics, then QA scrolls fast and slow at 375 px (touch)
   and 1440 px and reads `player.stats` (draws per second at or under the cap, `maxJump` at or under
   the step limit), and the design critic judges whether the frames look like one hand made them from
   one screenshot of `SQ frames sheet <folder>` rather than frame by frame.
   Close what a measurement settles yourself; spawn reviewers for the rest.
6. **Report:** the beats, the settings (fps, px per frame, frame count, total weight), measured
   playback, and what the user should look at first.

Keep it small: 60–180 frames and 4 MB at most for a page. A story that needs more frames needs fewer
beats.
