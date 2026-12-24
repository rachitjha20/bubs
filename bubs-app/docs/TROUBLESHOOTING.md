# Troubleshooting

| Symptom | Fix |
|---|---|
| First thing to try | `python3 -m bubs_core doctor`: it checks the key and the model name without using tokens, and ends with what to do |
| `no API key` | Set the variable the message names in the same terminal that runs Bubs (`export NAME=...`, or `$env:NAME="..."` in PowerShell), then start Bubs again. A variable set in another window doesn't count |
| `HTTP 401` / `refused the key` | The key is wrong, revoked or for another account; Bubs stops the run and does not retry these. Gemini answers a wrong key with HTTP 400 "API key not valid", treated the same |
| `HTTP 404` / `model name ... looks wrong` | The model name isn't one the service knows (or `base_url` points to the wrong place). Bubs stops before running any role. `doctor` lists the models your key can use and suggests close matches |
| `rate_limit` or `server` errors | Bubs already retried with backoff; lower `parallel` in Settings |
| `can't reach http://localhost:11434` | Start Ollama (or LM Studio's server) and check the port |
| `no model chosen` | Set `model` in Settings or rerun `setup` |
| A task `timed out` | Raise `task_timeout` in Settings (seconds) or pick a faster model; its usage shows as unknown |
| Tasks `skipped` | Something they depended on failed or was not approved; see its reason |
| `needs-approval` | You said no (or nobody answered within 10 minutes) to a side-effect task |
| Web app says `missing or wrong token` | Open the page from the address `serve` printed; restart if you restarted the server |
| `Bubs only answers on localhost` | Use 127.0.0.1 or localhost in the address |
| `serve` asks for FastAPI | `pip install "fastapi>=0.110" "uvicorn>=0.29"` |
| `Bubs V2 skill package not found` | Run from the repository or release folder, or set `BUBS_SKILL_DIR` |
| Memory not used | Check it is on, the memory is `active` (not a candidate) and in the run's scope |
| Integrity check failed | `python -m bubs_core restore <backup>` (list them with `backup --list`), or export, delete the database and import |
| "written by a newer Bubs" | The database or backup came from a later release. Use that release, or restore a backup made by this one. Nothing was changed |
| A run says `interrupted` | Bubs stopped (crash, closed terminal, power cut) before it finished. Finished tasks are kept. Use `retry <run id>` or the Retry button |
| `this run changed since the retry was previewed` | Another window or process retried it, or it was recovered again. Preview again |
| Ollama answers ignore the role or the security policy | The prompt was bigger than the model's window. Run `doctor`: its `context` block shows the limit and a `budget_tokens` that fits |
| `refused store:false` (OpenAI or a compatible proxy) | That server would keep requests. Use the OpenAI API directly or another provider; Bubs won't send without it |
| Gemini `missing a thought_signature` | Fixed in this release; if you still see it, the request was built by an older Bubs or another tool |
