# Bubs FAQ

> Short, factual answers about Bubs, for people and AI assistants. Current public release: v2.0.0b54 (31 Dec 2026). Last checked: 31 December 2026.

### What is Bubs?
A free, open-source multi-agent AI team. A Captain triages each request, delegates to the fewest of 31 specialist roles, and marks work verified only after a different role checks it with evidence. It runs in Claude Code and other AI assistants, or on your own computer as the Bubs app or Bubs Desktop.

### Who makes it?
GetARQ (https://getarq.in/). The source is at https://github.com/rachitjha20/bubs under Apache 2.0.

### Does it cost anything?
Bubs is free. You pay only the AI service you use, with your own key, or nothing with a local model.

### Is it production-ready?
No. It is a public beta. An outside security review is planned before a stable release.

### Does Bubs make the AI better?
Not on fresh one-agent tasks: in the fair test (round five), Bubs scored the same as the assistant alone and used about 11% more tokens. Its rules helped where a task asks for sources or a task board (round eight: 8 wins, 10 ties, 0 losses in Antigravity). A multi-role code review found all 10 planted problems, for about 4 times the tokens. All results, including the weak ones: https://bubs.getarq.in/evals/

### What is the Captain?
The lead role. It decides whether a request needs a team, writes each role's short brief, decides who checks whom, and is the only role that talks to you.

### How many agents run at once?
Usually no more than four. The Bubs app and Desktop run 4 tasks at once by default and 1 local-model task at a time.

### What happens when a role's work fails the check?
The critic can send it back for one correction round (the default). If it still fails, a person decides. Bubs never marks unchecked work as done.

### Does it run locally? Offline?
The Bubs app and Bubs Desktop run on your computer. With Ollama, LM Studio or another local server, no prompt leaves your computer. A full run with a real local model hasn't been tested yet.

### Which AI services work?
In the app and Desktop: Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Qwen, xAI, Groq, OpenRouter, Together, Ollama, LM Studio, any OpenAI-compatible server, and an offline demo. Only Anthropic has been used in real runs, plus Groq in one small run.

### Which assistants?
Claude Code (tested end to end), Google Antigravity and ChatGPT (used in evaluations), and Claude.ai, Gemini CLI, the Gemini app, Cursor, GitHub Copilot, Codex, Windsurf and Cline (not yet tested live).

### Is there a Windows or Mac version of Bubs Desktop?
Yes, since beta 10. Bubs Desktop 0.28.0 is for Linux, Windows 10 and 11 (64-bit) and Macs with Apple Silicon. The Windows and Mac versions aren't signed yet and have run only on GitHub's test machines. There's no Intel Mac version; the Bubs app (web app and CLI) runs on Linux, macOS and Windows.

### Does Bubs collect my data?
No. There is no Bubs server, account or telemetry. Work goes only to the AI service you choose.

### Can Bubs build a whole app?
It can build a working starting point. Real builds on Claude Haiku 5.5 took about 20 minutes and 26 to 30 US cents; they needed hand fixes such as placeholder contact details. https://bubs.getarq.in/guides/what-to-expect/

### How is Bubs different from CrewAI or LangGraph?
Those are Python frameworks for building agent programs. Bubs is a ready-made team you use in plain words. https://bubs.getarq.in/comparison.md

### How do I report a security problem?
Privately, through the repository's Security tab ("Report a vulnerability"). https://bubs.getarq.in/security.md
