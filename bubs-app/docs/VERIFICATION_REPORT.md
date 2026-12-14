# Verification report

This file travels inside the zip, so it can't contain the zip's own checksum. The authoritative record for
a release is the file generated **from the built archive** and published next to it:

- `bubs-app-<version>.zip.sha256`: checksum of the exact archive
- `bubs-app-<version>.verification.md`: compile, shipped tests and wheel build, run from that archive
  extracted into a clean folder, with the source commit

Both are produced by `python3 tools/verify_bubs_app.py` in the repository, and by CI on every pull request.

## Check it yourself

```bash
sha256sum -c bubs-app-2.0.0a2.zip.sha256
unzip bubs-app-2.0.0a2.zip && python3 bubs-app/tools/verify_release.py
```

`verify_release.py` compiles the code, runs `python -m unittest discover -s tests` (no network, no keys),
and builds a wheel. With FastAPI and httpx installed the web app tests run too; without them they are
skipped and the count of skips says so.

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
