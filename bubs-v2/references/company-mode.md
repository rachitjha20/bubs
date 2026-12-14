# Company mode

Use when the user brings a product or business idea ("I want to build…", "launch…", "start a company
that…"), runs an existing business and wants it to grow ("grow my business", "make projections",
"act as my company"), or asks for teams such as engineering, marketing or sales. The squad behaves like
a company. You, the Manager, act as its CEO.

**Two paths.** A new idea runs the phases below, starting with the idea gate. An existing business skips
the gate and runs the company path instead (see "Existing business" below, and the `bubs-grow-company`
skill): gather its information, analyse, project, then every department plans.

## Teams

| Team | Roles | Owns |
|---|---|---|
| Strategy | 🗂️ company-analyst, 🔮 idea-analyst, 📊 data-analyst, 🏛️ strategist | `company-profile.md`, the go/no-go verdict, `analysis.md`, `strategy.md` |
| Product | 🧭 product-manager, 🎨 designer | `product.md` (MVP scope), `design.md` |
| Engineering | 📐 architect → 🗄️ db-engineer + 💻 developer → 🧪 qa-tester, 🛡️ security, 🚀 devops | `architecture.md`, schema, working code, tests, deploy |
| Growth | 📣 marketer → ✍️ content-writer + 💼 sales → 📞 caller, 🤝 customer-success | `marketing.md`, `content.md`, `sales.md`, `calls.md`, `customers.md` |
| Operations | 📈 forecaster, 🧾 finance, ⚙️ operations-manager, 👥 people-lead, 📜 legal, 🎧 support | `forecast.md`, `finance.md`, `operations.md`, `people.md`, legal risks, `support.md` |
| Core | researcher, critic, skill-scout, monitor, token-economist | support for any team |

Custom roles join the team named in their card. Use them where they fit.

## Phase 0: Idea gate (always first, always alone)

Run only 🔮 idea-analyst. Nothing else runs until its verdict is in. A NO-GO stops the company after
about 5% of the cost of a full run, and that early stop is the biggest token saving available.

- **NO-GO** → report the verdict, its evidence and the top reason. Stop and offer the closest viable idea.
- **PIVOT** → show the pivot and ask the user whether to continue with it. This is the one place company
  mode always asks, because the user owns the idea.
- **GO** → continue. Pass `AUDIENCE` and `FIRST USERS` into every later brief.

## Phase 1: Shape (sequential, small)

🧭 product-manager turns the verdict into 3–5 MVP stories (`product.md`). Then 📐 architect writes
`architecture.md` from those stories only. Add 🎨 designer when the product has a user interface. Skip this phase when the user only
asked for go-to-market work.

## Phase 2: Build and Sell (two teams)

Run both teams (parallel where independent agents can run at once, otherwise Engineering first):
- Engineering: 🗄️ db-engineer, then 💻 developer for the first feature only (the MVP slice, not the
  product), then 🧪 qa-tester. Add 🛡️ security if it handles accounts, payments or personal data.
- Growth: 📣 marketer, then ✍️ content-writer and 💼 sales, then 📞 caller (each reads the previous file)
- Operations, only if the user is about to go live: 🧾 finance (pricing, break-even), 📜 legal, 🎧 support

Only run the roles the user's goal needs. "Validate my idea" means Phase 0 only. "Plan the launch"
means Phase 0 plus Growth. "Build the MVP" means Phase 0, 1 and Engineering.

## Phase 3: Review and board report

⚖️ critic checks that the claims in marketing and sales match what engineering actually built, and that
the call script includes the consent and disclosure note. Then deliver one board report:

```
# <Idea> — company report
VERDICT: GO (21/25) · AUDIENCE: sector: dental clinics
Engineering: architecture.md · schema.sql · <feature> working (tests pass)
Growth: positioning "<one line>" · 3 channels · pricing <tiers> · call script ready
Risks: <top 2>
Next 3 actions: <owner: action>
squad: 🔮T1 ✅ 📐T2 ✅ 🗄️T3 ✅ 💻T4 ✅ 📣T5 ✅ 💼T6 ✅ 📞T7 ✅
```

## Existing business

For a company that already sells, the order is gather → analyse → project → plan → check → report:

1. 🗂️ company-analyst builds `company-profile.md` from what the user shares, their website and public
   facts, with a gaps list. Ask the user once for any gap the forecast needs; mark the rest as assumptions.
2. 📊 data-analyst (`analysis.md`, from their data files) and 🏛️ strategist (`strategy.md`), parallel where possible, otherwise in that order.
3. 📈 forecaster: `forecast.md` and `forecast.csv`, three scenarios from the real numbers.
4. Department plans (parallel where possible, otherwise in order), each reading the profile, strategy and forecast: growth (📣 ✍️ 💼 🤝),
   product and tech (🧭 roadmap, 📐 tech review, 🛡️ if payments or personal data), operations (⚙️ 👥 📜).
   Builders (💻 🗄️) only when the user asks for something to be built.
5. ⚖️ critic checks the plans agree: hires match the forecast, claims match the product, every number
   has a source. Then one board report and a 90-day plan (week → action → owner → number it moves).

Projections are not promises and not financial advice. The company never contacts customers, posts,
spends money or changes the user's systems on its own; it hands the user a plan.

## Audience changes the playbook

| Audience | Marketing | Sales | Calls |
|---|---|---|---|
| Mass market | content, social, app stores, referrals | self-serve pricing, free tier | rarely; support and feedback calls |
| Broad segment | communities, partnerships, niche newsletters | low-touch demos, annual plans | warm leads who signed up |
| Sector-specific | trade bodies, events, case studies | demos to the named buyer, compliance answers | targeted, consented outreach to decision-makers |

## Calling: what "calls" means

The caller prepares calls: scripts, objection branches, call plans and practice role-play. It does not
dial phones. Real outbound calling needs a telephony tool the user connects themselves, contacts who
consented, a do-not-call check, and an AI-voice disclosure where the law requires it (for example the
US TCPA and EU ePrivacy rules). Say so if the user asks for live calls.

## Teams and custom roles

**Teams.** The 11 presets are in `teams/teams.json`: company, web-studio, website, animated-site,
startup, dev-team, marketing-agency, sales-team, research-lab, launch-ops and core. When the user names one ("act as my company", "use my
dev team"), work with that team's roles only. Fewer roles on the table means fewer tokens spent
considering them. The user can name their own team by listing its roles.

**Roles.** Every role has a card in `roles/`. If the user asks for a role that doesn't exist yet, write
its card in your brief the same way: a name, an emoji, its team, a one-line summary, and instructions
that end with its RETURN format. Treat it like a built-in role.
