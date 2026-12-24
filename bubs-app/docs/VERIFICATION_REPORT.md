# Verification report

This file travels inside the zip, so it can't contain the zip's own checksum. The authoritative record for
a release is the file generated **from the built archive** and published next to it:

- `bubs-app-<version>.zip.sha256`: checksum of the exact archive
- `bubs-app-<version>.verification.md`: compile, shipped tests and wheel build, run from that archive
  extracted into a clean folder, with the source commit

Both are produced by `python3 tools/verify_bubs_app.py` in the repository, and by CI on every pull request.

## Check it yourself

```bash
sha256sum -c bubs-app-2.0.0b2.zip.sha256 bubs-v2-skill.zip.sha256
unzip bubs-app-2.0.0b2.zip && python3 bubs-app/tools/verify_release.py
```

`verify_release.py` compiles the code, runs `python -m unittest discover -s tests` (no network, no keys),
builds a wheel, and checks the shipped `dist/bubs-v2-skill.zip` (one top folder `bubs/`, `SKILL.md`
with `name` and `description`, byte-identical to a fresh build from the vendored skill). It fails if the
skill zip is missing or wrong. With FastAPI and httpx installed the web app tests run too; without them they are
skipped and the count of skips says so.

## 2.0.0b3 results at release time (2026-12-24, Linux, Python 3.13.18, SQLite 3.55.0)

| Check | Result |
|---|---|
| Full repository suite, with FastAPI + httpx2 | 992 ran, OK, 9 skipped |
| Shipped tests from the extracted zip | 542 ran, OK, 47 skipped |
| Docker image built from the unzipped release, run on Linux | `/health` ok, API with the token, demo run ok, wrong Host refused (403), health check "healthy" |
| `compose.yaml` with Ollama | `docker compose config` valid; not run with a real model |
| `open` | started the web app in the background and opened it |
| CI for 2.0.0b2 (PR 50) | Linux, Windows and macOS 3.13 passed, installer included; macOS 3.10 was cancelled without a machine |

## 2.0.0b2 results at release time (2026-12-24, Linux, Python 3.13.18, SQLite 3.55.0)

| Check | Result |
|---|---|
| Full repository suite, with FastAPI + httpx2 | 976 ran, OK, 9 skipped |
| New: backups models, profile, update notifier, `upgrade`, service, API token, web additions | `test_app_complete.py` (41) |
| `install.sh` from a freshly built zip, then `--version`, `doctor`, a run, the API and `/health` | works on Linux; a wrong checksum installs nothing (`InstallerTest`, opt-in with `BUBS_TEST_INSTALLER=1`) |
| `install.ps1`, and `install.sh` on macOS | in CI only (no Windows or Mac here) |
| Background service under a real systemd, launchd or Task Scheduler | **not run**: tested with the service commands faked |
| Team stage in the web app | checked in headless Chromium: every pose drawn, states follow a slowed demo run, no page errors |
| Live provider calls | **not run** (no keys) |

## 2.0.0b1 results at release time (2026-12-24, Linux, Python 3.13.18, SQLite 3.55.0)

| Check | Result |
|---|---|
| Full repository suite, with FastAPI + httpx2 | 935 ran, OK, 8 skipped |
| New: Ctrl-C or Ctrl-D at a question stops without a traceback | `CliTest.test_ctrl_d_or_ctrl_c_at_a_question_stops_without_a_traceback` |
| New: install docs and release files name the shipped version | `tests/test_release_docs.py` (6) |
| First run from the release zip (setup, doctor, a startup-team run on the offline demo) | works; Ctrl-D in setup printed a traceback, fixed above |
| CI on main before this release | Linux and Windows pass; macOS jobs are often cancelled before a machine starts them (last full pass: 8130539) |
| Live provider calls | **not run** (no keys) |

## 2.0.0a10 results at release time (2026-12-23, Linux, Python 3.13.18)

| Check | Result |
|---|---|
| Full repository suite, with FastAPI + httpx2 | 830 ran, OK, 8 skipped |
| New: model per role size, token limit per run, documents | `test_app_cost.py` (13), `test_app_documents.py` (9), mock provider |
| Added since (Unreleased): your own roles, workflows, follow-up runs, cost in money | `test_app_custom_roles.py` (9), `test_app_workflows.py` (11), `test_app_follow_up.py` (9), `test_app_prices.py` (8) |
| Live provider calls | **not run** (no keys) |

## 2.0.0a9 results at release time (2026-12-23, Linux, Python 3.13.18)

| Check | Result |
|---|---|
| Full repository suite, with FastAPI + httpx2 | 758 ran, OK, 8 skipped |
| New: web search and exact replay (Anthropic, OpenAI) | `test_app_web_search.py`, plain and streamed, fake servers |
| Live provider calls | **not run** (no keys) |

## 2.0.0a8 results at release time (2026-12-23, Linux, Python 3.13.18, SQLite 3.55.0)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 325 ran, OK (without FastAPI, so the web tests were among the skips) |
| Full repository suite, with FastAPI 0.168 + Starlette 1.11 + httpx2 | 745 ran, OK, 8 skipped |
| Provider tests through the streaming path | every orchestrator case of the provider fixes also runs streamed (`*StreamingTest`) |
| Upgrade from real 2.0.0a1, a2, a3 and **a7** databases | data kept, schema 5 (`UpgradeTest`) |
| Web app in a real browser | Chromium (Playwright): dashboard, plan preview, run, live list update, report download, formatted output, phone width; no console errors. Markdown renderer checked against script, image and `javascript:` link injection |
| Live provider calls | **not run** (no keys) |

## 2.0.0a7 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 187 ran, OK, 8 skipped (5 opt-in live provider tests, 3 that need the repository) |
| Full repository suite | 561 ran, OK, 8 skipped |
| Live provider calls | **not run** (no keys) |

| Audit finding (2.0.0a6) | Fix | Test |
|---|---|---|
| P2 publish fallback was check-then-rename; a destination created in between was replaced | `fsutil.publish_new`: hard link, else exclusive-create copy; only "links unsupported" errors fall back; others fail closed; used by backup and skill zip | `test_app_fsutil.py` (11 tests), incl. the audit's reproduction `test_fallback_race_keeps_the_file_that_appeared` and `test_backup_race_without_hard_links_keeps_the_competitor`. The race was first reproduced against the 2.0.0a6 code: its backup succeeded and the competing table was gone |

## 2.0.0a6 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 176 ran, OK, 8 skipped (5 opt-in live provider tests, 3 that need the repository) |
| Full repository suite | 550 ran, OK, 8 skipped |
| Live provider calls | **not run** (no keys) |

| Audit finding (2.0.0a5) | Fix | Test |
|---|---|---|
| P2 backup staging at `<file>.part` could overwrite an unrelated SQLite file | exclusive unique staging (`mkstemp`) for backup, restore, pre-restore copy, skill zip and config; exclusive publish; manifest created with `x`; cleanup on failure | `test_app_staging.py` (10 tests; 6 fail on 2.0.0a5), incl. the audit's reproduction `test_existing_part_database_is_untouched` |

## 2.0.0a5 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 166 ran, OK, 8 skipped (5 opt-in live provider tests, 3 that need the repository) |
| Upgrade from real 2.0.0a1, a2, a3 databases | memories, search index, runs, memory switches, tool rules kept (`UpgradeTest`) |
| Backup and restore | 11 tests: manifest, no overwrite, consistent copy during writes, pre-restore copy, refusals (garbage, truncated, foreign, newer, tampered) leave the live file unchanged |
| Full repository suite | 540 ran, OK, 8 skipped |
| Live provider calls | **not run** (no keys) |

## 2.0.0a4 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 149 ran, OK, 8 skipped (5 opt-in live provider tests, 3 that need the repository) |
| Wheel and skill zip from the extracted zip | built and checked |
| Full repository suite | 523 ran, OK, 8 skipped |
| Live provider calls | **not run** (no keys) |
| Windows and macOS | by CI on the pull request, not on this machine |

## Audit items closed in 2.0.0a4 (audit of 2.0.0a3)

| Audit finding | Fix | Test |
|---|---|---|
| Run-start race: two `POST /api/runs` could both start | slot reserved under a lock before planning; released on failure; orchestrator refuses a second concurrent run | `test_two_simultaneous_starts_exactly_one_wins`, `test_second_run_on_the_same_orchestrator_is_refused`, `test_planning_failure_releases_the_slot` |
| Cancel not scoped; a new run could clear another's cancel | cancel takes the run id, checked under the same lock; pending cancel for a run not yet started | `test_cancel_is_scoped_to_the_active_run`, `test_cancel_for_another_run_id_does_not_touch_the_active_run`, `test_cancel_before_start_is_applied_to_that_run_only`, `test_new_run_does_not_reset_a_running_runs_cancel` |
| Cancel can't undo a step under way | stated in the UI, Application Mode and Security docs | `test_cancel_while_a_tool_is_running` (the running call finishes, nothing starts after it) |

The 8 new tests were run against the 2.0.0a3 code first: 6 failed there, as expected.

Still open: per-tool deadline contracts for future long-running tools, provider tokenizers, multilingual or
semantic memory, streaming in the app UI, more tools, live provider runs, backup/restore and upgrade tests.

## 2.0.0a3 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 141 ran, OK, 8 skipped (5 opt-in live provider tests, 3 that need the repository) |
| Wheel from the extracted zip | built; contains the skill, migrations and UI |
| Skill zip from the extracted zip | layout and metadata checked; matches a fresh build |
| Full repository suite | 515 ran, OK, 8 skipped (3 existing + 5 live) |
| Live provider calls | **not run** (no keys) |
| Windows and macOS | by CI on the pull request (see the run linked there), not on this machine |

## Audit items closed in 2.0.0a3 (follow-up audit of 2.0.0a2)

| Audit finding | Fix | Test |
|---|---|---|
| P1 tool call could run after cancel or timeout | checks before each provider call, after each response and before each tool call; stop token passed into tool execution and approval waits; timed-out tasks abandoned | `CancelRaceTest` (6 tests) |
| P1 no standalone skill zip in the release | `bubs_core.skillzip` builds it deterministically; shipped in the app zip and as an asset; verifier checks layout and match; wizard prints a path that exists or writes one | `test_app_skillzip.py`, `ReleaseZipTest` |
| P2 per-tool rules not persistent | stored as `tool_rule.<tool>` in the settings table, reloaded on start | `test_tool_rules_survive_restart_and_bad_requests_change_nothing` |
| P2 approval API accepted truthy values | only a JSON boolean; 400 otherwise; tools and orchestrator accept only `True` | `ApprovalApiTest`, `test_only_a_real_true_approves` |
| P2 Gemini CLI not verified | labelled unverified in the wizard and docs; manifest fields checked | `test_gemini_route_is_labelled_unverified`, `test_gemini_manifest_in_the_repository_has_the_fields_the_route_relies_on` |
| P2 settings and tool rules applied piecemeal | whole request validated first (fields, modes, providers, numeric ranges, loopback host) | `test_settings_are_validated_whole`, `test_endpoint_rejects_non_booleans` |
| Gate C token estimates poor for Hindi | non-ASCII characters count as whole tokens; still labelled estimated | `test_estimate_counts_non_latin_characters_as_whole_tokens`, `test_truncate_and_summary_respect_the_budget_for_hindi` |

Still open (gates C/D): a real tokenizer per provider, semantic or multilingual memory, streaming in the app
UI, more tools, live provider runs, upgrade and backup tests, an outside security review.

## 2.0.0a2 results at release time (2026-12-14, Linux, Python 3.13.18, SQLite 3.53.1)

| Check | Result |
|---|---|
| Shipped tests run from the extracted zip | 117 ran, OK, 6 skipped (5 opt-in live provider tests, 1 that needs the repository) |
| Wheel from the extracted zip | built; contains the skill, migrations and UI |
| Full repository suite (`python3 -m unittest discover -s tests` in the repository) | 491 ran, OK, 8 skipped (3 existing + 5 live) |
| Live provider calls | **not run** (no keys) |
| Browser check | Chromium screenshots of the web app, by hand; not part of the automated tests |

## Audit items closed in 2.0.0a2

| Audit finding | Fix | Test |
|---|---|---|
| P1.1 installer could replace an unrelated skill | marker-only replacement, backup, refuses foreign/symlink/file | `WizardTest.test_installer_*`, `test_reinstall_backs_up_and_restore_puts_it_back` |
| P1.2 memory settings reset on restart | database is the single source; one-time legacy import | `SettingsPersistTest`, `WebTest.test_ui_memory_settings_survive_an_app_restart` |
| P1.3 deleted text left in the WAL | checkpoint + truncate on delete, privacy purge, honest docs | `test_delete_removes_text_from_table_index_and_file`, `test_delete_all_and_purge_clear_the_wal`, `test_busy_reader_is_reported_not_hidden` |
| P1.4 no tests in the zip | tests ship in `bubs-app/tests/`; zip test runs them from the extracted zip | `ReleaseZipTest` |
| P2.1 context cache unused | wired into policy, role and memory assembly | `test_context_cache_is_used_and_invalidated_by_memory_writes` |
| P2.2 narrow learning | feedback and opt-in run summaries as reviewable memory; English-only and keyword-only stated | `test_feedback`, `test_run_summaries_are_opt_in_candidates` |
| P2.3 Gemini CLI claimed but absent | wizard entry (prints the command) and capability profile | `test_gemini_cli_gets_the_command_not_a_copy` |
| P2.4 streaming not in the app | documented as adapter-only | docs |
| P2.5 small tool set | documented as the whole set | docs |
| P2.6 CLI wipe unconfirmed | typed DELETE or `--yes`, count shown | `CliTest.test_offline_run_memory_and_usage` |
| P2.7 import not validated | full validation, all-or-nothing transaction | `test_import_validates_everything_before_writing` |
| P2.8 budget overstated | tool schemas subtracted, over-budget traced, wording fixed | `test_budget_reserves_tool_schemas_and_traces_overruns` |
| Fan-out cost | solo / duo / squad / full triage | `test_triage_sizes`, `CliTest.test_feedback_and_size` |

Still open (release gates C/D): live provider runs, streaming in the app UI, more tools, multilingual or
semantic memory, Windows/macOS runs (CI is configured for them but has not run yet), a security review.
