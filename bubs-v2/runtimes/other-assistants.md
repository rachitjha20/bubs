# Running Bubs V2 in other assistants

Bubs is plain Markdown in the Agent Skills layout (a folder with `SKILL.md`), so it goes wherever an
assistant can read it. Pick the first route your assistant offers.

| Your assistant can... | Do this | Examples (check your own) |
|---|---|---|
| install a skill (a `SKILL.md` folder or zip) | upload `bubs-v2-skill.zip` or the `bubs/` folder | ChatGPT Skills, the Gemini app's skills, Claude.ai, Claude Code, Codex, Gemini CLI, Antigravity CLI |
| take custom instructions plus files | paste `chatgpt/custom-gpt-instructions.md` as the instructions and add the files in `chatgpt/knowledge/` | a Custom GPT; other assistants with a "project", "space" or "agent" that has instructions and files |
| take files in a chat but no instructions | attach `chatgpt/knowledge/*.md` and start with: "Follow 01-captain.md as your instructions for this chat." | most chat assistants |
| only call a model through an API | run the Bubs app with that provider (OpenAI, Claude, Gemini, Mistral, DeepSeek, xAI, Groq, OpenRouter, Together, Ollama, LM Studio, or any OpenAI-compatible server) | your own scripts and servers |

The routes give different results:

- **An installed skill** is the full Bubs. The assistant reads role cards and workflows when it needs them.
- **Instructions plus files** is a condensed Bubs. The instructions hold the Captain's rules, and the files
  hold the roles and workflows in six documents. It searches them, so the files are reference material,
  not an installed skill.
- **Files in a chat** last only for that chat, and the assistant may not read every file. Ask it to say
  which files it could open.
- **The Bubs app** runs each role as its own model call, with real token counts, prices, limits and tools.
  The other routes simulate the roles in one conversation.

The same rules hold everywhere:

- The Captain reports only what the runtime really did: no invented agents, parallel runs, token counts or
  costs.
- An action outside the chat (sending, posting, buying, deleting, installing) needs the user's yes for that
  one action, as `security/security-policy.md` says.
- Mark a capability `y` only if the tool is really in the conversation. The runtime is `other` when it isn't
  one of the names in `SKILL.md`.

Nothing on this page has been tried in an assistant other than the ones named in the other runtime notes.
Product names and menus change, so follow your assistant's own help for where its skills or instructions
live.
