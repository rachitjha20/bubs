# Live check: test Bubs against the real AI services

The test suite talks to stand-in servers that behave the way each provider's documentation describes.
`live-check` is the step that checks Bubs against the real thing. It makes a handful of tiny real calls per
provider you have a key for and writes a report you can send back. It costs real money, but very little:
with the default models (Claude Haiku 5.5, GPT-6 Luna, Gemini 3.8 Flash) a provider's whole check is well under
5 US cents. The run stage has a hard cap of $0.10, or 40,000 tokens when Bubs has no price for the model.

## What it checks

| Stage | Calls | What could break against a real API |
|---|---|---|
| models | 0 (model list) | the key, the address, the model name |
| reply | 1 | the request shape, the answer text, usage reported by the provider |
| stream | 1 | streamed text matching the final answer |
| tools | 2 | a tool call and its answer going back: thinking signatures (Claude, Gemini) and reasoning items (OpenAI) replayed as-is |
| tools-stream | 2 | the same, streamed, which is how real runs call tools |
| run | 2 or 3 | a real Bubs run in a throwaway home: the Captain plans in JSON, one role answers, cost is counted |
| web (`--web`) | 1 | the provider's own web search returning cited sources (billed by the provider) |
| MCP (`--mcp`) | 0 | each MCP server in your config.json starts and lists its tools; none is called |

A failed `models` stage (usually a wrong key) skips the rest, so nothing else is spent.

## Run it

1. Open a terminal in the folder where you unzipped the Bubs app (the one with `bubs_core/` in it).
2. Set the key for each provider you want to check, **in that terminal only** (never paste a key into a chat):
   - macOS or Linux: `export ANTHROPIC_API_KEY=...` (and `OPENAI_API_KEY`, `GEMINI_API_KEY`)
   - Windows PowerShell: `$env:ANTHROPIC_API_KEY = "..."`
3. Run `python3 -m bubs_core live-check` (Windows: `py -m bubs_core live-check`). It lists what it will
   call and asks before sending anything.
   - Mistral, DeepSeek, xAI, Groq, OpenRouter and Together need a model name: for example `--model xai=<model>`.
   - Another model: `--model anthropic=claude-sonnet-5-6`.
   - Only one provider: `--provider gemini`. A local model: `--provider ollama --model ollama=<model>`.
   - Add `--web` to try web search and `--mcp` to try your MCP servers.
4. It writes `live-check-<date>-<time>.md` in that folder. Send that file back as it is.

## What the report holds, and what it doesn't

It holds, per provider: the model name, each stage's result, seconds, token counts, the cost, and the
error text when a stage fails. It doesn't hold keys: every key value Bubs can read is replaced with
`[KEY]`, even if a provider echoes it back in an error, and anything else that looks like a secret is
masked. It doesn't hold your own prompts, files, memory or settings either: the check uses fixed test prompts
and a throwaway Bubs home that is deleted afterwards. The exit code is 0 when nothing failed, and 2 otherwise.
