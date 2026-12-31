# Provider setup

Keys are read at call time from environment variables (or the OS keyring if the `keyring` package is
installed). Bubs never writes a key to its config, database, logs or prompts.

**First time?** Run `python3 -m bubs_core setup`, pick a provider, and set the key it names in the same
terminal (`export NAME=...` on macOS or Linux, `$env:NAME="..."` in Windows PowerShell). Then run
`python3 -m bubs_core doctor`: it checks that the key works and that the model name is one the key can
use, without spending tokens, and ends with what to do next. Never paste a key into a chat or a file.

| Provider | `provider` value | Key | Default base URL | API used |
|---|---|---|---|---|
| OpenAI | `openai` | `OPENAI_API_KEY` | `https://api.openai.com/v1` | Responses API `POST /responses` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1` | Messages API `POST /messages` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) | `https://generativelanguage.googleapis.com/v1beta` | `models/{model}:generateContent` |
| Ollama | `ollama` | none | `http://localhost:11434` | `POST /api/chat` |
| LM Studio | `lmstudio` | none | `http://localhost:1234/v1` | OpenAI-compatible `POST /chat/completions` |
| Mistral | `mistral` | `MISTRAL_API_KEY` | `https://api.mistral.ai/v1` | OpenAI-compatible `POST /chat/completions` |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` | `https://api.deepseek.com/v1` | OpenAI-compatible `POST /chat/completions` |
| xAI (Grok) | `xai` | `XAI_API_KEY` | `https://api.x.ai/v1` | OpenAI-compatible `POST /chat/completions` |
| Groq | `groq` | `GROQ_API_KEY` | `https://api.groq.com/openai/v1` | OpenAI-compatible `POST /chat/completions` |
| Qwen (Alibaba Cloud Model Studio) | `qwen` | `DASHSCOPE_API_KEY` | `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` (Singapore) | OpenAI-compatible `POST /chat/completions` |
| OpenRouter (many providers' models) | `openrouter` | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` | OpenAI-compatible `POST /chat/completions` |
| Together | `together` | `TOGETHER_API_KEY` | `https://api.together.xyz/v1` | OpenAI-compatible `POST /chat/completions` |
| Fireworks AI | `fireworks` | `FIREWORKS_API_KEY` | `https://api.fireworks.ai/inference/v1` | OpenAI-compatible `POST /chat/completions` |
| Cerebras | `cerebras` | `CEREBRAS_API_KEY` | `https://api.cerebras.ai/v1` | OpenAI-compatible `POST /chat/completions` |
| Moonshot AI (Kimi) | `moonshot` | `MOONSHOT_API_KEY` | `https://api.moonshot.ai/v1` | OpenAI-compatible `POST /chat/completions` |
| Z.ai (GLM) | `zai` | `ZAI_API_KEY` | `https://api.z.ai/api/paas/v4` | OpenAI-compatible `POST /chat/completions` |
| NVIDIA (build.nvidia.com) | `nvidia` | `NVIDIA_API_KEY` | `https://integrate.api.nvidia.com/v1` | OpenAI-compatible `POST /chat/completions` |
| Hugging Face Inference Providers | `huggingface` | `HF_TOKEN` | `https://router.huggingface.co/v1` | OpenAI-compatible `POST /chat/completions` |
| DeepInfra | `deepinfra` | `DEEPINFRA_API_KEY` | `https://api.deepinfra.com/v1/openai` | OpenAI-compatible `POST /chat/completions` |
| Other compatible servers | `openai-compatible` | `BUBS_COMPAT_API_KEY` if needed | set `base_url` | `POST /chat/completions` |
| Offline demo | `mock` | none | none | no model; usage is labelled estimated |

Override a base URL with `BUBS_<PROVIDER>_BASE_URL` (for example `BUBS_OLLAMA_BASE_URL`) or the
`base_url` setting.

Models: with no `model` set, Anthropic uses `claude-opus-5-5`, OpenAI `gpt-6.2-sol` and Gemini
`gemini-3.8-flash` (checked against their models pages on 2026-12-24). `model_tiers: "auto"` puts small
roles on `claude-haiku-5-5`, `gpt-6-luna` or `gemini-3.5-flash-lite` (and medium ones on `claude-sonnet-5-6`
or `gpt-6.1-terra`). For Mistral, DeepSeek, xAI, Groq, Qwen, OpenRouter, Together and local servers, pick a
model name your account or server has: model names there change too often to build in. Built-in list prices
(checked 2026-12-30): Claude, OpenAI, Gemini, DeepSeek (`deepseek-flash`, `deepseek-v4-pro`, at the peak-hour
price at all hours), Qwen (Singapore prices for the Max and Plus models) and Groq's priced models. Set
`prices` for any other model if you want costs or a cost limit; `doctor` or the Providers page lists them (it calls the provider's model-list endpoint, which
uses no tokens).

### A different AI for each kind of task (2.0.0b19)

`team_ai` gives a kind of task its own provider and model; everything else, and the Captain, stays on the
main AI. For example, code on OpenAI and the Judge on Gemini:

```json
"team_ai": {"engineering": {"provider": "openai", "model": "gpt-6.2-sol"}, "checking": {"provider": "gemini"}}
```

Kinds: `engineering` (developer, architect, database, devops, QA, security), `product` (product manager,
designer, design critic), `strategy` (strategist, analysts, discovery research), `growth` (marketing,
content, sales, customer success), `operations` (finance, legal, people, support, forecasting), `core`
(researcher, builder and other helpers) and `checking` (the Judge). Each provider needs its own key. Bubs
Desktop sets this under Settings, Who does the work.

### One AI for everything, or different AIs for different jobs (2.0.0b47)

`split_ai` is the switch: `false` (one AI for everything) leaves `team_ai` and `role_ai` saved but unused,
`true` uses them. Left unset, they apply when either has an entry, so a setup saved before 2.0.0b47 keeps
working. A new install has neither, which is one AI.

`role_ai` gives one helper its own AI, which comes before its kind's in `team_ai`. For example, code on
DeepSeek and only the security helper on Qwen:

```json
"split_ai": true,
"team_ai": {"engineering": {"provider": "deepseek", "model": "deepseek-flash"}},
"role_ai": {"security": {"provider": "qwen", "model": "qwen4-max"}}
```

Keys are role ids (Bubs Desktop and the web app show the helpers' names). The Captain always uses the main
AI. With `run_cost_limit` set, every model a run can call needs a price (built in, or yours in `prices`):
without one, the run refuses to start and names the model, its provider and the helper it is for. Desktop
and the web app ask for the missing price next to the picks.

## Provider notes

- **OpenAI**: requests send `store: false` and ask for `reasoning.encrypted_content`, so reasoning models
  keep their reasoning across tool steps without OpenAI storing the conversation. If a model or server
  refuses `include`, Bubs drops it for that model and retries once (`store: false` stays). If it refuses
  `store`, Bubs stops instead. See SECURITY.md for what `store: false` does and does not guarantee.
- **Gemini**: Gemini 3 and newer return thought signatures on tool calls and refuse the next step without
  them. Bubs replays the model's original parts unchanged and sends all tool results for one step in one
  message. Models that return no signatures work as before. Errors and `SAFETY` finishes that arrive inside
  a stream raise a provider error, as they do for a normal call. With no model set, Bubs uses
  `gemini-3.8-flash` (no shutdown date on Google's deprecations page on 2026-12-24; `gemini-3.5-flash`,
  the earlier default, now routes to 3.6). Bubs calls `generateContent`, which Google's docs now file
  under "legacy" next to the newer Interactions API; it is still documented, with no shutdown date.
- **Gemini web search** (off by default): set `web_search: true` and Gemini may ground answers with Google
  Search (`google_search` tool). Google bills it per search query on Gemini 3 and newer (a monthly free
  allowance, then paid), so it is opt-in. With Bubs's own tools in the same request Bubs also sends
  `includeServerSideToolInvocations` and `VALIDATED` function calling, which Google marks as a preview
  feature. The search queries and source links are kept in the run trace (`web_search` events); the pages'
  content is not. Google's terms require showing its Search Suggestions with grounded answers; Bubs does
  not render that HTML widget, so check Google's grounding terms before showing grounded answers to others.
- **OpenAI web search** (same `web_search` setting): adds the Responses `web_search` tool. OpenAI runs and
  bills the searches. The queries (`web_search_call` items) and cited pages (`url_citation` annotations) go
  in the trace.
- **Anthropic web search** (same setting): adds the server tool `web_search` (`web_search_20260318` on Claude
  4.6 and later, `web_search_20250305` on older models), at most 5 searches per call. Anthropic runs and
  bills them. A long search turn can end with `pause_turn`; Bubs sends the turn back unchanged so the model
  continues (each continuation counts as one of the 6 tool steps). Queries and result pages go in the trace;
  the encrypted result content does not.
- **Anthropic replay**: current Claude models think on every turn and check that earlier assistant turns
  come back exactly as sent. Bubs keeps each tool-calling turn's original content blocks (thinking blocks
  and signatures included) in memory and replays them unchanged, streamed or not; they are never logged or
  saved. A turn cut off at `max_tokens` runs none of its partial tool calls.
- **Replies cut off at the output limit**, on every provider (Anthropic `max_tokens`, OpenAI
  `max_output_tokens`, Chat Completions and Ollama `length`, Gemini `MAX_TOKENS`): the reply is unfinished,
  so none of its tool calls run. Bubs asks the same step again with twice the room, up to
  `max_tokens_ceiling` (default 16,384; never past what the model's context window leaves). At the ceiling,
  cut-off text is kept and marked incomplete; a cut-off tool call fails the task with a clear reason. The
  plan and the final answer grow the same way. A role that can write files is first asked, up to 3 times, to
  go on one file at a time at the same limit (2.0.0b20), since a whole app in one reply passes any limit. `max_tokens` (the first limit) is 8,192 for new installs.
- **Failed calls count**: a call that broke part way (a stream error, a reply that couldn't be read) is
  recorded in the usage ledger with the provider's own count where it sent one, else Bubs's estimate,
  labelled so. So the run's cost and the token and cost limits include it. What a model spent before a
  fallback answered is counted too.
- The local and compatible providers ignore `web_search`.
- **Ollama**: every request sets `num_ctx`. Bubs asks `/api/show` for the model's context length once, and
  if input budget + output is more than that, it lowers the input budget (output keeps at most half the
  window) and says so in the Context view and the run trace. Set `num_ctx` in Settings to choose the
  window yourself (Bubs then trusts it and does not ask the server). If the model gives no context length,
  Bubs asks for exactly what it needs and `doctor` warns. Bubs can't see your VRAM: a large window on a
  small GPU may be slow or fail to load, so lower `num_ctx` or `budget_tokens` if that happens.
- `doctor --json` shows a `context` block: configured and effective budget and output, the window requested, the
  model's limit and where it came from, and a suggested `budget_tokens` when they don't fit.

## Common interface

Every adapter implements `generate`, `stream`, tool calling (with opaque per-provider replay data kept
in memory only), an optional context-window check (`plan_window`), normalised usage (`actual` / `estimated` /
`unknown`), `health`, and error kinds (`auth`, `rate_limit`, `server`, `timeout`, `network`,
`bad_request`, `refusal`, `config`). Retries with backoff apply to rate limits, overloads, timeouts and
network errors, honouring `retry-after`.

## Why raw HTTP

The core is standard-library only and must speak to six providers the same way, so each adapter is a
small mapping over `urllib`. If you prefer an official SDK for one provider, the adapter interface is
four methods (`build`, `parse`, `stream_events`, `headers`).

- **Qwen**: a Model Studio key works only in its own region. The default address is the international
  (Singapore) one; for the US (Virginia), China (Beijing) or your workspace's own address
  (`https://<WorkspaceId>.<region>.maas.aliyuncs.com/compatible-mode/v1`, which Alibaba now recommends), set
  `BUBS_QWEN_BASE_URL` or `base_url`.
- **Mistral, DeepSeek, xAI, Groq, Qwen, OpenRouter, Together**: Bubs knows each one's address and key name, and
  talks to them through the same Chat Completions adapter as `openai-compatible`: tools, streaming and usage
  as each service supports them. Tested against a local stand-in server only. `live-check --provider xai
  --model xai=<model>` tries one for real.

## Live tests

To check Bubs against the real services with your own keys, run `live-check`: see [LIVE_CHECK.md](LIVE_CHECK.md).

None of the provider notes above has been checked against the live services: the tests use a local fake
server that behaves as each provider's documentation describes. `tests/test_app_live.py` calls the real APIs only when `BUBS_LIVE=1` and the provider's key (and
`BUBS_LIVE_<PROVIDER>_MODEL`) are set. It is skipped otherwise, so the normal suite costs nothing.
