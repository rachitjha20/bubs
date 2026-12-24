#!/usr/bin/env bash
# Rebuild everything generated from the role cards and the skill folder. Run after editing roles or the skill.
set -euo pipefail
cd "$(dirname "$0")/.."
S=skills/bubs/scripts/bubs.py
# 1. Claude Code plugin agents (paths resolve inside the installed plugin)
mkdir -p claude-agents && rm -f claude-agents/*.md
python3 "$S" roles sync --builtin-only --out claude-agents --skill-path '${CLAUDE_PLUGIN_ROOT}/skills/bubs'
python3 - <<'PY'
import json, glob
p = ".claude-plugin/plugin.json"; d = json.load(open(p))
d["agents"] = ["./" + f for f in sorted(glob.glob("claude-agents/*.md"))]
json.dump(d, open(p, "w"), indent=2)
PY
# 2. Upload zips for Claude.ai / Claude desktop / ChatGPT (folder at the top level, as they require)
rm -f dist/*.zip dist/bubs-app-*.zip.sha256 dist/bubs-app-*.verification.md   # an older version's files go too
python3 tools/make_zips.py
# 3. Directory edition: Markdown/JSON/images only, as the Claude plugin directory accepts from unverified orgs
python3 tools/make_directory_edition.py
# 4. Bubs V2 (runtime-aware): bubs-v2/ and dist/bubs-v2-skill.zip, from the directory edition and tools/v2-text/
python3 tools/make_bubs_v2.py
# 5. ChatGPT edition: Bubs V2 cut down to one lean skill zip, a Custom GPT knowledge file and its instructions
python3 tools/make_chatgpt_edition.py
# 6. Bubs app (Application Mode): dist/bubs-app-<version>.zip with the bubs-v2 skill vendored inside,
#    then verified from the zip itself (checksum + verification report next to it)
python3 tools/verify_bubs_app.py > /dev/null
# 7. The animated team picture for the README and the website (media/bubs-team.svg)
python3 tools/make_team_svg.py > /dev/null
# 8. Check
command -v claude >/dev/null && claude plugin validate . | tail -1 || true
ls -la dist
