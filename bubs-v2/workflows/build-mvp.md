# Build an MVP

Read `SKILL.md` (the Captain) first. Role cards are in `roles/`.

Roles: 🧭 product-manager → 📐 architect → 🗄️ db-engineer + 💻 developer → 🧪 qa-tester → 🛡️ security
(only if it handles accounts, payments or personal data) → ⚖️ critic.
Needs: files and code execution to build and test. Without code execution the build is delivered as
files that were **not run**, and nothing is called verified.

1. No `idea-verdict.md` and the idea sounds unproven? Offer `workflows/idea-check.md` first in one line,
   then carry on if the user wants to build anyway.
2. 🧭 writes `product.md`. Hold it to 3–5 stories. The MVP is the smallest thing a real user can use.
3. 📐 writes `architecture.md` from those stories only.
4. 🗄️ and 💻: **parallel** only if the runtime runs independent agents at once and they touch
   different files; otherwise **sequential**, 🗄️ first (💻 needs the schema). 💻 builds one story at a
   time, starting with the core job.
5. 🧪 tries to break it, running the tests and the app where code execution exists. Send its bug list
   back to 💻 (2 rounds max). No browser: the user runs the listed checks (`user-assisted`), or the UI
   check is `unavailable` and reported.
6. 🛡️ audits if needed. ⚖️ checks that the build meets the acceptance criteria. In a single-context
   runtime both are self-checks; the test output is the evidence.
7. Reply: what works (with how to run it), the test results you actually ran, known gaps, and the next
   story.

Don't build past the MVP stories. Every extra feature is tokens the user didn't ask to spend.

## Contract (V2)

- **Entry conditions:** build a first working version of a product
- **Use when:** Build the first working version (MVP) of a product with a small engineering team: product scope, architecture, database, code, tests and a security pass. Use when someone says "build me an MVP", "make a first version", "prototype this app", "turn this idea into code", or hands over a spec and wants it built end to end.
- **Required roles:** product-manager → architect → db-engineer + developer → qa-tester → security (accounts, payments, personal data) → critic
- **Task sequence:** steps 1–7
- **Dependencies:** architecture needs product.md; code needs the schema; QA needs the build; the critic needs the test results
- **Approval gates:** installing packages, deploying and overwriting the user's files need the user's yes (security policy)
- **Acceptance criteria:** the MVP stories' acceptance criteria pass in tests that were actually run
- **Failure handling:** no code execution → files delivered as not run, nothing called verified; QA bugs go back to the developer, 2 rounds max, then the user decides
- **Final deliverables:** product.md, architecture.md, the code, how to run it, the real test results, known gaps
- **Execution modes:** as `SKILL.md` section 6 decides from the runtime's real capabilities; reviews in `simulated` mode are self-checks.
