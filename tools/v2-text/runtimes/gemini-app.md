# Running Bubs V2 in the Gemini app (skills)

Status: **unverified**. Google replaced Gems with skills in the Gemini app in November and December 2026,
and a skill can be uploaded as a `SKILL.md` folder. This page follows Google's help pages, checked on
2026-12-24. Nobody has uploaded Bubs to the Gemini app yet, so check each point in your own account.

## Install

1. Unzip `bubs-v2-skill.zip`. You get one folder, `bubs/`, with `SKILL.md` in it.
2. On the web (gemini.google.com; the upload isn't in the mobile app), open **Customize**, then **Skills**,
   then **Upload**, and select the `bubs` folder. Google asks for a folder or a `.zip` with `SKILL.md` in its
   main folder. Selecting the folder itself is the case Google describes most plainly. If you upload the zip
   and Gemini says it can't find `SKILL.md`, select the folder instead.
3. The skill's name (`bubs`) is lowercase, and its description is under Google's 1,024-character limit.
4. In a chat, type `/` and pick **bubs**, or let Gemini choose it when a task matches its description.
   Google says the `/` will become `@`.

To update Bubs, upload the whole folder again: the Gemini app has no way to change one file in a skill.

## What works here, and what doesn't

- **Roles are `simulated`.** The Gemini app gives Bubs one conversation: the Captain plays each role in turn,
  as `SKILL.md` describes for that case, and never says a role ran on its own.
- **Files are read when a step needs them.** Gemini reads a skill's name and description first, its
  instructions when it activates, and the other files (role cards, workflows) only when a step calls for
  them, which is how Bubs is written.
- **Web:** mark `web` as `y` only if the chat really has Google Search available to the model.
- **The OpenAI runner (`openai-api/bubs_runner.py`) won't run here.** Google says skill scripts can't reach
  outside websites. The skill ignores it.
- **Connected apps** (Gmail, Drive and others) are `external` capabilities: use them only if they are
  connected in this chat, and only with the approval gates in `security/security-policy.md`. Each outward
  action needs the user's yes in the chat.
- **No usage numbers:** the model can't see token counts in the Gemini app, so the Bubs Card shows none.

## Limits Google lists

The whole upload can be up to 100 MB. Plain-text files, PDFs and images are accepted. Archives, audio and
video, and legacy Office files are not. Bubs is only Markdown, one JSON file and one Python file.
Up to 100 skills can be active at once.

## Sources (checked 2026-12-24)

- Google Gemini Apps Help, Create & manage skills: https://support.google.com/gemini/answer/17094296
- 9to5Google, Gemini skills get files and sharing (2026-11-16): https://9to5google.com/2026/11/16/gemini-skills-files-sharing/
