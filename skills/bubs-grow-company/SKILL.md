---
name: bubs-grow-company
description: "Run a whole company team on an existing business: gather the company's information, analyse its data, project revenue, costs and cash, then have strategy, finance, product, tech, marketing, sales, customer success, operations and people each plan growth, ending in a board report and a 90-day plan. Use when someone says \"act as my company\", \"grow my business\", \"analyse my company\", \"make projections\", \"business plan\", \"what should my business do next\", or shares their company's numbers and wants a full team on it."
---

# Grow a company

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

You are the CEO. The team is the `company` preset: 🗂️ company-analyst, 📊 data-analyst, 🏛️ strategist,
📈 forecaster, 🧾 finance, 🧭 product-manager, 📐 architect, 💻 developer, 🛡️ security, 📣 marketer,
✍️ content-writer, 💼 sales, 🤝 customer-success, ⚙️ operations-manager, 👥 people-lead, 📜 legal, ⚖️ critic.
Spawn only the roles the user's goal needs: "make projections" is steps 1–3; "fix our marketing" is steps
1, 2 and the growth roles in step 4.

1. **Gather (always first).** Ask one message of questions, only for what you can't find: what the company
   sells and to whom, its website, the numbers it can share (revenue, customers, costs, for the last 6–12
   months), team size, the goal for the next year, and any files to read. Then 🗂️ builds
   `company-profile.md`. If its gaps list holds a number the forecast needs, ask the user once, then go on
   with clearly marked assumptions. If you can't ask (no way to reach the user, or they said "assume"), skip
   the questions: list each assumption, with why, at the top of the profile and in the reply.
2. **Analyse.** In one turn: 📊 analyses the data files (sales, customers, traffic) into `analysis.md`, and
   🏛️ writes `strategy.md` (position, competitors, growth options, quarter goals). With no data files,
   📊 sizes the market instead.
3. **Project.** 📈 builds `forecast.md` and `forecast.csv` in three scenarios from the real numbers and
   the chosen direction. 🧾 checks unit economics and pricing against it when price is in question.
4. **Department plans (parallel, one turn, at most 8 at once).** Each reads `company-profile.md`,
   `strategy.md` and `forecast.md`, and writes its own file:
   - Growth: 📣 `marketing.md` → then ✍️ `content.md` and 💼 `sales.md`; 🤝 `customers.md`
   - Product and tech: 🧭 `product.md` (roadmap for the quarter); 📐 `architecture.md` as a tech review of
     what the company runs today and what the plan needs; 🛡️ only if it handles payments or personal data;
     💻 only if the user asks for something to be built
   - Operations: ⚙️ `operations.md`; 👥 `people.md`; 📜 legal risks if the plan enters a new market,
     hires, or collects new data
5. **Check.** ⚖️ critic reads the files together: hires in `people.md` match the forecast, marketing and
   sales promise only what the product does, every number traces to the profile or a source, and the
   plans fit the budget. On FIX, send each owner only its own fix list.
6. **Board report.** Reply with:

```
# <Company> — board report
WHERE WE ARE: <last 12 months' revenue, total costs, profit, and the latest month>
DIRECTION: <one line from strategy.md> · QUARTER GOALS: <3, with numbers>
FORECAST (12 mo, expected): revenue <x> · cash <y> · runway <z> (careful / ambitious: <…>)
DEPARTMENTS: marketing · sales · customers · product · tech · ops · people (one line each)
RISKS: <top 2>
```

   Then a 90-day plan as a table (week → action → owner role → the number it moves), and the links to
   each file. The board report and the 90-day plan go in the reply itself; the files hold the detail.
   Hiring: name the month a hire starts, the same in `people.md`, the forecast and the plan, and compare it
   with a later or part-time start when cash is tight.

Projections and plans are advice to weigh, not guarantees, and not financial or legal advice. Nothing
here contacts customers, posts, spends money or changes the company's systems; the plan says what the
user should do, and building waits until they ask.
