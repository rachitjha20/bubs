# Install Bubs locally

> Steps for running Bubs on your own computer, from the current public release v2.0.0b54 (31 Dec 2026). For assistant plugins and skills, see [integrations](https://bubs.getarq.in/integrations.md). Last checked: 31 December 2026.

Two local options. Both are free and keep your keys on your computer.

| | Bubs Desktop 0.28.0 | Bubs app 2.0.0b54 |
|---|---|---|
| What you get | A desktop window: projects, the team chat, Files and Preview, voice | A web app on localhost, a CLI, a JSON API, Docker |
| Systems | Linux (x86-64; needs WebKitGTK 4.1 and GTK 3: Ubuntu 22.04, Debian 12, Fedora 37 or later), Windows 10 and 11 (64-bit), Macs with Apple Silicon | Linux, macOS, Windows, Python 3.10 or newer |
| Tested | The .deb installs and starts on Ubuntu 22.04 and 24.04; each installer installs and starts on GitHub's Linux, Windows and Mac machines | The installer passes automated tests on all three systems; real runs with an Anthropic key |

## Bubs Desktop (Linux)

From the Snap Store, which keeps it up to date but still has an older beta (0.12.1):

```
sudo snap install bubs-desktop
```

For 0.28.0, download from the [v2.0.0b54 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b54), check it, and run it:

```
sha256sum -c bubs-desktop-0.28.0-SHA256SUMS --ignore-missing
chmod +x Bubs_0.28.0_amd64.AppImage && ./Bubs_0.28.0_amd64.AppImage
# or
sudo apt install ./Bubs_0.28.0_amd64.deb && bubs-desktop
```

The engine is inside. On first start, pick the AI service, paste its key and pick a model from the list that key can use. The packages are not signed; check them against the SHA256SUMS file.


## Bubs Desktop (Windows)

Download `Bubs_0.28.0_x64-setup.exe` from the [v2.0.0b54 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b54) and run it. It installs for you only, with no admin rights. It isn't signed yet, so SmartScreen says "Windows protected your PC": choose **More info**, then **Run anyway**. Where no fence can be set up, as on Windows, Run code asks before each command.

## Bubs Desktop (Mac)

For Macs with Apple Silicon (M1 or later); there's no Intel Mac version, so use the Bubs app there. Download `Bubs_0.28.0_aarch64.dmg` from the [v2.0.0b54 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b54), open it, drag Bubs to Applications and start it from there. It isn't signed yet: when macOS says it can't check the app, open System Settings > Privacy & Security and choose **Open Anyway**, then confirm. On macOS 15 and later, right-click and Open no longer skip this.

## Bubs app (Linux, macOS, Windows)

```
# Linux and macOS
curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh
# Windows (PowerShell)
irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex
```

Then, in a new terminal:

```
bubs-app setup     # choose a provider or a local model
bubs-app doctor    # checks the key without spending tokens
bubs-app open      # opens the web app
```

The installer checks the download's SHA-256 and puts the app in its own Python environment. A Docker Compose file that runs Ollama next to Bubs is in `bubs-app/compose.yaml`.

## Local models

Choose **Ollama**, **LM Studio** or **any OpenAI-compatible server** in setup or in Desktop's first start. Bubs runs one local-model task at a time by default so a single GPU isn't overloaded. With a local model nothing leaves your computer, except Desktop's check for a newer release on GitHub and the one-time download of the voice model.

Honest status: local models pass the offline tests, but a whole run with a real local model hasn't been tested yet.

## Cloud services

Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Qwen, xAI, Groq, OpenRouter and Together. Keys are read from your environment or the system keyring and never written to a file. Only Anthropic and Groq have been used in real runs so far. Set a spending limit per request in Settings; it is checked before every model call.

## Remove

- Snap: `sudo snap remove bubs-desktop`. The Snap Store version (0.12.1) can keep projects inside the snap, in `~/snap/bubs-desktop`, and removing the snap deletes them, so copy them out first. The downloads from 0.15.1 on keep projects in your home folder.
- .deb: `sudo apt remove bubs-desktop`.
- App: run the installer again with `--uninstall` (Linux and macOS: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh -s -- --uninstall`). Your data in `~/.bubs` stays until you delete it.

Problems: https://github.com/rachitjha20/bubs/issues. Never paste an API key into an issue.
