# Provider setup

Keys are read at call time from environment variables (or the OS keyring if the `keyring` package is
installed). Bubs never writes a key to its config, database, logs or prompts.

| Provider | `provider` value | Key | Default base URL | API used |
|---|---|---|---|---|
| OpenAI | `openai` | `OPENAI_API_KEY` | `https://api.openai.com/v1` | Responses API `POST /responses` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1` | Messages API `POST /messages` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) | `https://generativelanguage.googleapis.com/v1beta` | `models/{model}:generateContent` |
| Ollama | `ollama` | none | `http://localhost:11434` | `POST /api/chat` |
| LM Studio | `lmstudio` | none | `http://localhost:1234/v1` | OpenAI-compatible `POST /chat/completions` |
| Other compatible servers | `openai-compatible` | `BUBS_COMPAT_API_KEY` if needed | set `base_url` | `POST /chat/completions` |
| Offline demo | `mock` | none | none | no model; usage is labelled estimated |

Override a base URL with `BUBS_<PROVIDER>_BASE_URL` (for example `BUBS_OLLAMA_BASE_URL`) or the
`base_url` setting.

Models: Anthropic defaults to `claude-opus-5-5`. For the others, pick a model name your account or local
server has; `doctor` or the Providers page lists them (it calls the provider's model-list endpoint, which
uses no tokens).

## Common interface

Every adapter implements `generate`, `stream`, tool calling, normalised usage (`actual` / `estimated` /
`unknown`), `health`, and error kinds (`auth`, `rate_limit`, `server`, `timeout`, `network`,
`bad_request`, `refusal`, `config`). Retries with backoff apply to rate limits, overloads, timeouts and
network errors, honouring `retry-after`.

## Why raw HTTP

The core is standard-library only and must speak to six providers the same way, so each adapter is a
small mapping over `urllib`. If you prefer an official SDK for one provider, the adapter interface is
four methods (`build`, `parse`, `stream_events`, `headers`).

## Live tests

`tests/test_app_live.py` calls the real APIs only when `BUBS_LIVE=1` and the provider's key (and
`BUBS_LIVE_<PROVIDER>_MODEL`) are set. It is skipped otherwise, so the normal suite costs nothing.
