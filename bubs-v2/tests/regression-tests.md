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
