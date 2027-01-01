# Where the role packs' borrowed ideas come from

Bubs' expertise packs (`skills/bubs/expertise/`) are written in Bubs' own words. Some take ideas from
published agent skills and guides. Each one was read in full before use (nothing in them was run), and
only material its licence allows was adapted (packs with a name only, like `support`, mean `support.md`), with credit in the pack itself. Checked December 2026.

| Source | Licence | Why it was chosen | Used in |
|---|---|---|---|
| [Anthropic, frontend-design](https://github.com/anthropics/skills/tree/main/skills/frontend-design) | Apache-2.0 | Names the concrete defaults that make generated pages look alike, and a plan, check, build order | `designer.md` |
| [Google Labs, Stitch taste-design](https://github.com/google-labs-code/stitch-skills) | Apache-2.0 | A banned-patterns list that includes invented statistics and filler copy | `designer.md` |
| [Google Chrome, Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) | Guides CC BY 4.0 | Written by the Chrome team and checked with published evals (about +37 points for Claude Code on their tasks) | `developer-web.md` |
| [Meta, Astryx](https://github.com/meta/astryx) | MIT | Meta's open-source React design system, with docs meant for agents | `designer-astryx.md` |
| [Supabase, Postgres best practices](https://github.com/supabase/agent-skills) | MIT | Maintained by a Postgres host, rules ranked by impact with wrong and right SQL | `db-engineer.md`, `db-engineer-postgres.md` |
| [Anthropic, webapp-testing](https://github.com/anthropics/skills/tree/main/skills/webapp-testing) | Apache-2.0 | Look at the rendered page before acting, wait for it to settle | `qa-tester-web.md` |
| [obra/superpowers](https://github.com/obra/superpowers) | MIT | Widely used rules on finding the cause first and on fresh evidence before claiming done | `developer.md`, `critic.md` |
| [Anthropic, knowledge-work plugins](https://github.com/anthropics/knowledge-work-plugins) | Apache-2.0 | Anthropic's own skills for support, sales, finance, legal, data, HR, operations and product work | `support`, `customer-success`, `data-analyst`, `forecaster`, `finance`, `legal`, `sales`, `product-manager`, `people-lead`, `operations-manager`, `researcher`, `company-analyst`, `caller`, `marketer` (brand voice), `content-writer` (brand voice), `finance-cashflow.md`, `legal-contracts.md`, `devops-release.md` |
| [Corey Haines, marketingskills](https://github.com/coreyhaines31/marketingskills) | MIT | A widely used marketing set by a marketer; concrete tests for copy, landing pages and cold email | `content-writer`, `marketer`, `sales`, `discovery-researcher`, `marketer-launch.md`, `marketer-pricing.md` |
| [Next Level Builder, UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | MIT | About 190 product types mapped to page patterns, plus landing patterns and app interface rules; only structure was taken, not its style picks | `designer-landing`, `designer-shop`, `designer-booking`, `designer-portfolio`, `designer-editorial`, `designer-marketplace`, `designer-dashboard`, `designer-mobile`, `designer-game`, `designer-slides`, `designer-brand`, `designer-print` |
| [Vercel, Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) | MIT | Concrete, testable rules for forms, focus and feedback from a team that ships web UI daily | `designer-flows` |
| [Matthew Blode, agent skills](https://github.com/mblode/agent-skills) | MIT | Keeps product screens and marketing pages apart, and tests UI with worst-case data | `designer-dashboard`, `designer-portfolio`, `designer-slides` |
| [Open Design](https://github.com/nexu-io/open-design) (its own email template only) | Apache-2.0 | A working single-column email layout with one call to action | `designer-newsletter` |
| [Charlie Hills, social media skills](https://github.com/charlie947/social-media-skills) | MIT | Hooks, carousels, captions and thumbnails from a working creator | `designer-social`, `content-writer-social` |
| Google Material 3 and Apple Human Interface Guidelines | Public guidance, not copied | The user can choose these looks; the packs describe them in our own words | `designer-material.md`, `designer-apple.md` |

Not used:
- Apple's skills inside Xcode carry no licence that allows sharing them, so nothing was taken from them.
- Trail of Bits' security skills are CC BY-SA 4.0; their share-alike terms would bind Bubs' packs, so
  they were read as background only and the security pack stays in Bubs' own words.
- Open Design also bundles skills copied from other publishers under their own terms; only its own email
  template was read for ideas. Meng To's skills (MIT) were read but not needed.
- `architect-system-design.md` is Bubs' own; no official system design skill was found.
- Every role's "Fit it to this user" section is Bubs' own: it makes each role write the user's brief
  (audience, voice, limits, their real content) first and check the result against it.

## Fonts in the look kit

The look kit (`bubs-app/bubs_core/look/fonts/`) ships 29 font families so the apps Bubs builds show the
fonts their design chose, served by the app itself. Every one is under the SIL Open Font License 1.1, which
allows bundling, embedding and redistributing the fonts with software, including the apps people build,
as long as the licence travels with them and the fonts aren't sold on their own. Each family's licence
(with its copyright line) sits next to its files as `OFL.txt`, and Bubs copies it into the project as
`look/fonts/OFL-<family>.txt` with the font files. The files are the unmodified Latin subsets published by
[Fontsource](https://fontsource.org) (npm `@fontsource/<family>`), checked December 2026: Fraunces,
Playfair Display, Cormorant Garamond, DM Serif Display, Instrument Serif, Young Serif, Lora, Bodoni Moda,
Bricolage Grotesque, Space Grotesk, Syne, Outfit, Unbounded, Archivo Black, Inter, DM Sans, Manrope,
Plus Jakarta Sans, Source Sans 3, IBM Plex Sans, Work Sans, Nunito Sans, Hind, Atkinson Hyperlegible,
Figtree, Public Sans, Karla, JetBrains Mono and IBM Plex Mono. The kit's drawings and icons are Bubs' own.
