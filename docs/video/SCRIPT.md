# Bubs videos: script

Two videos, one message: **one assistant becomes a small, honest team.** Neither video has a
voice-over; the lines below are the on-screen words. The *Narration* lines are written to be read
aloud if a voice-over is added later, and are timed to fit each scene.

---

## 1. Demo walkthrough (`bubs-demo.mp4`, 1:54, 16:9)

| Time | Scene | On screen | Caption | Narration (optional VO) |
|---|---|---|---|---|
| 0:00 | Title | **Bubs** · *Your AI, with a team behind it.* · How to use it · what it does · in under 2 minutes | Meet Bubs: a team of AI specialists led by one Captain. | This is Bubs. Your AI, with a team behind it. |
| 0:07 | What is Bubs? | One assistant becomes a token-frugal squad, or a whole mini company. Cards: Plans · Smallest team · ~150-token briefs · Verifies · Sleeps | It only spins up the team a job actually needs, and saves tokens doing it. | A Captain plans the job, picks the smallest team that can do it, briefs each specialist in about a hundred and fifty tokens, has someone else check the work, and goes to sleep. |
| 0:16 | Step 1 · Install | Three lines in Claude Code. `/plugin install bubs --marketplace rachitjha20/bubs` · `/bubs:bubs-setup` · `use bubs to build me a CSV summarizer with tests`. Also works in Claude.ai, ChatGPT, Gemini CLI, Cursor, Copilot, Codex, Windsurf, Cline. | Install the plugin, run setup once, then just ask in plain English. | Install the plugin, run setup once, then ask for what you want in plain English. It also works in Claude.ai, ChatGPT, Gemini and most coding agents. |
| 0:30 | Step 2 · Just ask | "use bubs: add a --month filter to summarize.py, with tests". The Captain triages to a Duo; Dev builds (UNVERIFIED); Probe fails "rejects 2026-13" and opens correction T1.c1; Dev fixes it; Probe verifies; the Captain sleeps. | Agents report "done", but only an independent check marks work verified. | Ask for a small change and the Captain sends two agents, not twenty. The developer says done. That's only a claim. The tester finds a bug, a correction opens, it gets fixed, and only then is the task verified. |
| 0:47 | The ledger | Every move is a command you can inspect. Real output of `agent select`, `task verify --fail`, `task list`. | Behind the scenes, a small Python ledger records every task and handoff. | Every step is a real command in a small Python ledger, so nothing is lost, duplicated, or claimed without proof. |
| 0:57 | The team | 23 roles, each on the cheapest model that can do it. Lead, Core, Strategy, Product, Engineering, Growth, Operations. | Cheap models for search and QA, stronger ones for architecture, security and review. | Twenty-three roles, from researcher to lawyer, each running on the cheapest model that can do the job. |
| 1:07 | Quick-start skills | One command per common job: idea-check, build-mvp, launch-plan, pitch-deck, research-report, code-review. | Skip the setup talk: quick-start skills run a whole workflow for you. | Or skip straight to a workflow: check an idea, build an MVP, plan a launch, write a pitch deck, research a topic, or review code. |
| 1:16 | Company mode | "use bubs: AI appointment reminders for dental clinics. Judge it, then plan the launch." Idea gate → Engineering → Growth → Board report. | Give it a startup idea and the squad runs like a company, idea gate first. | Give it a startup idea and it runs like a company. The idea gate goes first, and a no-go stops everything before another token is spent. |
| 1:27 | Under the hood | Reliability kernel · Independent verification · Project memory · Event-driven Captain · Token budget · Safe skill installs | A reliability kernel, memory and events keep long jobs honest across sessions. | Under the hood: crash recovery, independent checks, memory that survives sessions, and a budget that tightens as tokens run low. |
| 1:37 | See it working | `python3 bubs.py serve` → localhost:8765 · the widget panel · the status-line bots | Watch the squad work in a corner widget or your Claude Code status line. | Watch the squad work in a corner widget, or right in your status line. |
| 1:46 | End | **Try Bubs.** `/plugin install bubs --marketplace rachitjha20/bubs` · github.com/rachitjha20/bubs · Apache 2.0 · zero dependencies | Open source. Install it in one line. | Bubs is open source. Install it in one line. |

---

## 2. Social reel (`bubs-reel.mp4`, 0:30, 9:16)

Music: synthesized house, D dorian, 128 bpm. One bar = 1.875 s. No voice-over by default.

| Time | On screen | Narration (optional VO, ~2.5 words/s) |
|---|---|---|
| 0:00 | **One AI.** | One AI… |
| 0:02 | **A whole team.** | …a whole team. |
| 0:04 | **23 specialists.** | Twenty-three specialists, |
| 0:07 | *One line in Claude Code.* · `> /plugin install bubs --marketplace rachitjha20/bubs` · ✓ installed · 23 agents | one line to install. |
| 0:11 | **Just ask.** · "add a --month filter, with tests" · *2 steps → 2 agents, not 23.* | Ask, and it sends only the team the job needs. |
| 0:15 | Dev: *"done"* · stamp **UNVERIFIED** · Probe: **FAIL** · *accepts 2026-13* | "Done" is just a claim. |
| 0:19 | *pytest 9 passed* · stamp **VERIFIED** · the Captain sleeps | Someone else has to prove it. |
| 0:22 | **Remembers.** **Recovers.** **Saves tokens.** | It remembers, recovers, and saves tokens. |
| 0:26 | **Bubs** · *Your AI, with a team behind it.* · github.com/rachitjha20/bubs | Bubs. Your AI, with a team behind it. |

**Post caption** (for Reels, Shorts, TikTok):

> One AI → a whole team. Bubs is an open-source Claude Code plugin: a Captain picks the smallest
> squad for the job, and nothing counts as done until someone else verifies it.
> github.com/rachitjha20/bubs

