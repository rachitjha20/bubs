# Pitch deck

Read `SKILL.md` (the Captain) first. Role cards are in `roles/`.

Roles: 🔮 idea-analyst (if there's no verdict yet) → 📊 data-analyst (market size) → 🧾 finance
(business model) → 💼 sales (the story) → ⚖️ critic.

1. Ask one question if it isn't clear: investors or customers? The two decks differ.
2. Gather facts: 📊 market size and 🧾 unit economics, all numbers sourced and computed with code.
   **Parallel** where independent agents can run at once, otherwise **sequential** (📊 then 🧾).
3. 💼 writes `deck.md`, 10–12 slides: problem, solution, why now, market, product, traction
   ([PLACEHOLDER] if none), business model, competition, go-to-market, team, ask. Each slide gets a
   headline (the takeaway, not a topic), ≤3 bullets and speaker notes.
4. ⚖️ critic removes any claim without a source or a placeholder.
5. If the runtime can make slide files (a slides or presentation skill or tool), offer to turn `deck.md`
   into real slides. Otherwise deliver `deck.md` and say slides weren't generated.

## Contract (V2)

- **Entry conditions:** an investor or customer deck
- **Use when:** Create an investor or customer pitch deck: story, slide-by-slide content, market numbers with sources, business model, and speaker notes. Use when someone asks for a pitch deck, investor deck, sales deck, fundraising slides, or "help me pitch my startup".
- **Required roles:** idea-analyst (no verdict yet) → data-analyst → finance → sales → critic
- **Task sequence:** steps 1–5
- **Dependencies:** the deck needs the market size and unit economics; the critic needs the deck
- **Approval gates:** the user decides investors or customers if unclear
- **Acceptance criteria:** 10–12 slides; every claim sourced or a placeholder; numbers computed with code
- **Failure handling:** no traction → [PLACEHOLDER]; no slides tool → deck.md only, saying slides weren't generated
- **Final deliverables:** deck.md (and slide files only where a tool makes them)
- **Execution modes:** as `SKILL.md` section 6 decides from the runtime's real capabilities; reviews in `simulated` mode are self-checks.
