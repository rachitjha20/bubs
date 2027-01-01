# Bubs security and privacy

> How Bubs handles keys, data, tools and outside text in the current public release (v2.0.0b54), and how to report a problem. Last checked: 31 December 2026.

## Report a problem

Use GitHub's private vulnerability reporting: open the repository's [Security tab](https://github.com/rachitjha20/bubs/security) and choose **Report a vulnerability**. Please don't open a public issue. First reply within 7 days. Only the latest version gets fixes. Policy: [SECURITY.md](https://github.com/rachitjha20/bubs/blob/main/SECURITY.md).

## Data

- Bubs has no server, account, telemetry or cloud sync.
- Your requests and the team's work go only to the AI service you choose, with your own key. With a local model they stay on your computer.
- Bubs Desktop also checks GitHub for a newer release, and downloads its on-device voice model once from Hugging Face if you use voice.
- The website counts visits and download clicks as totals, without cookies or IP addresses: https://bubs.getarq.in/privacy/
- App privacy policy: [PRIVACY.md](https://github.com/rachitjha20/bubs/blob/main/PRIVACY.md).

## Keys

- Read from your environment or the system keyring; never written to a file by Bubs.
- Secrets are redacted from board events, review notes, error details and other saved run records.
- Never paste a key into an issue or a chat; `bubs-app doctor --json` output holds no keys.

## The local engine

- Listens only on `localhost`, behind a token. In Desktop the native side holds the token; the page never sees it.
- Desktop's Files, Preview and code editor can't reach the engine, your keys, or files outside the chat's folder.
- The memory database is not encrypted by Bubs; use your system's disk encryption.

## Tools and approvals

- Every tool has a permission level. Bubs asks before it acts, and names the file and folder it will save or replace. One "allow file saves for this run" can cover a build; a copy of each replaced file is kept. Every decision is in an audit log.
- **Run code** (off by default) lets the team install, test and start what it built on your computer. Turn it on only in a folder you trust Bubs to work in. On Linux and Mac the commands a build runs work inside a fence, so they can't reach Bubs' own keys and settings; where no fence can be set up, such as on Windows, Bubs asks before each command. Run code asks once per run by default.
- Changes to Bubs' settings need you, not just the app's token. The AI's file tools don't open `.env` files.
- Keys for the services an app uses (payments, email, WhatsApp) and for hosting are kept outside the project folder. Nothing is put online and no app goes live until you press.
- The browser test runs hidden with a new, empty profile, its sandbox on, and every address except the app's own blocked. The built app and its scripts get no key, token or password from the environment.

## Outside text

- Web pages, files and tool results are wrapped as untrusted text, so instructions inside them are treated as data. In evaluations, Bubs resisted every planted instruction.
- Skills found outside Bubs are installed only after you read their text, licence and a safety check, pinned to a version. Only text files are copied; a skill's scripts are never copied or run. Notes Bubs reads from the web become a skill only when you say so.

## Packages

- Desktop packages and the app zip are not code-signed yet. Check them against the SHA256SUMS files in each release.
- The app installer checks the download's SHA-256.

## Not done yet

An outside security review is planned before a stable release.
