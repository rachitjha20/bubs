# Prompting an image generator for frames

An image generator makes great single pictures and inconsistent sequences. A sequence works when every
prompt shares one fixed description of the world, only the change between frames is described, and
each new image is anchored to an approved one. This guide is for frame sequences, storyboards and
any set of images that must look like one hand made them.

## 1. Know the tool before you prompt

Find the image tool (names often contain `image`, `generate_image`, `imagen`, `flux`, `dall`,
`ideogram`, `stable`, `replicate` or `fal`) and read its parameters. Each one changes the method:

| If the tool has… | Use it for… |
|---|---|
| a **reference / style image** or image-to-image input | anchoring every frame to the approved keyframe: the strongest consistency tool |
| a **seed** | keeping composition and texture stable while only the action changes |
| **strength / denoise** (image-to-image) | in-betweens: 0.25–0.4 changes a little, 0.6+ redraws |
| **aspect ratio / size** | the canvas from the style sheet, every time |
| a **negative prompt** | the standing "no text, no watermark, no extra limbs…" list |

No reference input and no seed? Generate keyframes only and animate them with crossfades and layered
motion (section 5), not with generated in-betweens.

## 2. The style anchor: one block, pasted verbatim

Write it once from the style sheet, get it approved with the first keyframe, and paste it unchanged
into every prompt. Rewording it, even slightly, is the main cause of drift.

```
STYLE ANCHOR: flat gouache illustration with visible paper grain, warm morning light from the left,
palette turmeric #E8A33D, chilli #B5321E, chai brown #6B4A2E, cream #F6E6C8, deep teal #1F4E4A;
soft 2px ink outlines, no gradients, no photorealism; eye-level camera, 35mm lens, horizon at one third
from the bottom; calm, homely, Pune street-corner mood.
```

## 3. Prompt anatomy (in this order)

1. **Subject and action:** who or what, doing exactly what, in this frame. One action.
2. **Setting:** the place, and what's in the background.
3. **Composition:** shot size (wide, medium, close-up), where the subject sits (left third, centre),
   camera height and angle, what's cropped. Keep it the same within a beat.
4. **The style anchor**, verbatim.
5. **Technical:** aspect ratio and size, "no text, no lettering, no watermark, no border".

Keep the language concrete and visual: "steam rising in three thin curls above the kadhai", not
"a beautiful steaming dish". Name colours by the anchor's hex values rather than adjectives. Leave
out artists' names; describe the medium and technique instead.

**Never ask for words in the image.** Headlines and labels go in the page's HTML over the frame, so
they stay sharp, translatable and readable by screen readers.

## 4. Keyframes first, then the in-betweens

1. **Beat 1, 3–4 candidates:** same prompt, different seeds. The user (or the design critic) picks one.
   It becomes the **reference image** for everything after it. Record its seed.
2. **The other keyframes:** the same anchor and seed, the reference image attached, and only the
   subject/action/composition lines changed. Prompt the *difference*: "same stall, same light; now the
   vendor lifts the kadhai lid and steam fills the upper third".
3. **Approve all keyframes together** on a contact sheet before generating anything else. Fixing a
   keyframe costs one image; fixing it after the in-betweens costs fifty.
4. **In-betweens (only with image-to-image):** start from the previous frame at strength 0.25–0.35
   with a small prompt change, and re-anchor to the beat's keyframe every 6–8 frames so drift doesn't
   pile up. Generate 6–12 per beat, not 24: the player's fps and crossfades do the rest.

## 5. Motion without generating every frame

Often better and far cheaper than generated in-betweens:
- **Layered parallax:** generate the background, the middle ground and the subject as separate images
  (subject on a plain or transparent background) and move the layers at different speeds in the
  player. Three images can give 200 smooth frames of camera movement.
- **Crossfades between keyframes:** 6–10 blended frames per transition, rendered in the browser.
- **Small camera moves:** pan or zoom a large keyframe slowly. Generate it 1.5× the canvas size.

## 6. When it goes wrong

| Problem | Fix |
|---|---|
| style drifts frame to frame | paste the anchor verbatim; attach the approved keyframe as the reference; lower strength |
| the character or object changes | describe it identically every time (clothes, colours, proportions); one reference image of it |
| the camera jumps | keep the composition line identical within a beat; only the action line changes |
| text or gibberish lettering appears | "no text, no lettering" in the prompt and the negative prompt; put words in HTML |
| hands, faces or limbs are off | crop or turn them away, or simplify the style; don't regenerate endlessly |
| lighting flips | the light direction is in the anchor; repeat "light from the left" in the composition line |
| colours wander | hex values in the anchor; colour-correct afterwards rather than regenerate |

Two failed tries on the same frame? Change the approach (crop, layer, crossfade) rather than trying
a third prompt.

## 7. Keep a prompt log

Save `frames/prompts.md` beside the frames, one line per image, so any frame can be remade exactly:

```
stall-018  seed 48213  ref stall-001  strength 0.3  "vendor lifts the kadhai lid; steam fills the upper third" + ANCHOR
```

## 8. Budget and finishing

- Count generations before starting: beats × candidates + keyframes + in-betweens. Tell the user the
  number; for most pages it's 20–80, not hundreds.
- Resize every image to the canvas, convert to WebP (about 60–150 KB), and name them `name-001.webp`
  onward with no gaps. Then run the frame check and build a contact sheet for the taste review.
