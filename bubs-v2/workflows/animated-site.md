# Animated site

Read `SKILL.md` (the Captain) first. Role cards are in `roles/`.

Roles: ✍️ content-writer (the story), 🎨 designer (storyboard, style sheet, keyframes), 💻 developer
(in-betweens and the player), then 🧪 qa-tester (frame speed, mobile, reduced motion) and
🪞 design-critic (taste), from the `animated-site` team. The craft is in
`references/frame-sequence.md`: every brief points to it.
Needs files and code; an image generator and a browser where available (see step 3 and 5).

1. **Story first.** Five to eight beats: what the viewer should understand at each, the copy beside it,
   and how long it lasts. Agree them with the user before any frame exists (approval gate), and keep
   their description of the look in their own words as taste notes.
2. **Style sheet and keyframes.** The designer fixes canvas size, palette, line, camera and light, then
   one keyframe per beat. Show the keyframes to the user: changing a still is cheap, changing 200
   frames isn't. The check: one keyframe per beat, all on the style sheet.
3. **Frames.** Choose the method in the brief (section 3 of the reference), by capability:
   - **Image generation available** (the runtime shows an image tool): use it, with
     `references/image-prompting.md` in the designer's brief: a style anchor pasted verbatim, 3–4
     candidates for the first keyframe, then every frame anchored to the approved one, deltas only, a
     prompt log, and the generation count agreed with the user first.
   - **No image tool, but the user has one** (`user-assisted`): the designer writes the prompt sheet and
     the user runs it.
   - **Neither:** code-drawn SVG with scripted in-betweens, or frames from the user's footage.
   Never describe images as generated when they weren't. Then check the frame folder: numbering gaps,
   mixed sizes and weight fail it, and work out how long the motion and the scroll will be.
4. **The player.** Build it as the reference describes: an fps cap (12 for illustration, 24 for
   footage), 10–14 px of scroll per frame on phones, at most 2–3 frames per tick so a flick catches up
   instead of jumping, no loop while idle, paused off-screen, one still per beat under reduced motion,
   progressive loading, and draw counts QA can read. It is visual work, so it needs both checks.
5. **Check it.** Measure the page basics, then QA scrolls fast and slow at 375 px (touch) and 1440 px
   and reads the player's counts, and the design critic judges one contact sheet of every 6th frame.
   QA and taste run **parallel** only where independent agents with their own browsers exist,
   otherwise **sequential**. No browser: the user scrolls it and reports (`user-assisted`), and the
   counts are marked "not measured". Close what a measurement settles yourself.
6. **Report:** the beats, the frame speed (fps, px per frame, frame count, total weight), measured
   playback (or "not measured"), and what the user should look at first.

Keep it small: 60–180 frames and 4 MB at most for a page. A story that needs more frames needs fewer
beats.

## Contract (V2)

- **Entry conditions:** a scroll-animated or frame-sequence site
- **Use when:** Build a storytelling or scroll-animated website from a sequence of frames, generated with an image tool or drawn in code, with the frame speed tuned so it plays smoothly on phones. Use when someone asks for a scrollytelling page, an animated landing page, an Apple-style scroll animation, a frame-by-frame story, an image sequence on scroll, AI-generated frames for a site, or a site that animates as you scroll, even if they don't say frames.
- **Required roles:** content-writer, designer, developer, then qa-tester and design-critic
- **Task sequence:** story → style sheet and keyframes → frames → player → check
- **Dependencies:** frames need approved keyframes; the player needs the frames; checks need the player
- **Approval gates:** the story beats and the keyframes are approved by the user; the image generation count is agreed first
- **Acceptance criteria:** one keyframe per beat on the style sheet; frame folder complete; player meets the reference's limits
- **Failure handling:** no image tool → user-assisted prompt sheet or code-drawn frames; no browser → user scrolls and reports, counts not measured
- **Final deliverables:** the story, style sheet, keyframes, frames and the player
- **Execution modes:** as `SKILL.md` section 6 decides from the runtime's real capabilities; reviews in `simulated` mode are self-checks.
