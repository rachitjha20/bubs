# Regression tests

Automated, run by `python3 -m unittest discover -s tests` in the repository. They check the package
itself, not model behaviour.

| Check | Test |
|---|---|
| 31 role cards, same ids as V1, each with its V1 text and a Contract block | `test_bubs_v2.Package.test_roles` |
| 10 workflows, the same set as V1, each naming its execution modes | `test_bubs_v2.Package.test_workflows` |
| 11 team presets, identical to V1 | `test_bubs_v2.Package.test_teams` |
| Every internal link (`roles/…`, `workflows/…`, `references/…`, …) resolves | `test_bubs_v2.Package.test_internal_links` |
| No unconditional "spawn" or "same turn" claims in V2 text | `test_bubs_v2.Package.test_no_unsupported_execution_claims` |
| No token or efficiency figures on the Bubs Card or in the GPT instructions | `test_bubs_v2.Package.test_card_has_no_fake_telemetry` |
| Every role carries the untrusted-content rule; the policy covers all 10 areas | `test_bubs_v2.Package.test_security` |
| Skill zip: one top-level folder, one `SKILL.md`, reproducible | `test_bubs_v2.Package.test_zip` |
| Custom GPT instructions fit the instructions box; knowledge files ≤ 20 | `test_bubs_v2.Package.test_chatgpt_files` |
| Runner: plan validation, dependency order, parallel batches, approval gate, honest card | `test_bubs_v2.Runner.*` |
| V1 untouched: `skills/` is not modified by the V2 build | `test_bubs_v2.Package.test_v1_untouched` |
| Role contracts carry when-to-invoke and verified-when; workflows carry their contract | `test_v2_hardening.PackageTest` |
| Captain and GPT instructions state the authority order, the capability checks and the states | `test_v2_hardening.PackageTest` |
| Runner: strict validation, 10,000 malformed plans, deep chains, cycles, limits | `test_v2_hardening.ValidationTest`, `FuzzTest` |
| Runner: JSON extraction (fences, prose, braces in strings, ambiguous replies) | `test_v2_hardening.ExtractTest` |
| Runner: timeouts, resets, 429, 5xx, cut-off and malformed responses, bounded retries | `test_v2_hardening.ChaosTest` |
| Runner: approvals, denied tasks never call the API, resume never reruns a side effect | `test_v2_hardening.RunTest` |
| Runner: secret redaction in nested data, errors and saved state; no overwriting output files | `test_v2_hardening.RedactionTest`, `FilesTest` |

## What each kind of test proves

| Kind | Where | Run here? |
|---|---|---|
| Package checks (files, links, sizes, contracts) | the repository's `test_bubs_v2.py` and `test_v2_hardening.py` | yes, every build |
| Runner logic against a fake API (mock provider) | the same files | yes, every build |
| Live OpenAI API runs | opt-in only, need your key and model | **no** |
| Behaviour inside ChatGPT, a Custom GPT or Gemini CLI | `tests/compatibility-tests.md` | **no**: written, not run |

Passing package and fake-API tests does not show that live API calls or hosted runtimes behave.
