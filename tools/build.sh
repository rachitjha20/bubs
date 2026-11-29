#!/usr/bin/env bash
# Rebuild everything generated from the role cards and the skill folder. Run after editing roles or the skill.
set -euo pipefail
cd "$(dirname "$0")/.."
S=skills/agent-squad/scripts/squad.py
# 1. Claude Code plugin agents (paths resolve inside the installed plugin)
rm -f claude-agents/squad-*.md
python3 "$S" roles sync --builtin-only --out claude-agents --skill-path '${CLAUDE_PLUGIN_ROOT}/skills/agent-squad'
python3 - <<'PY'
import json, glob
p = ".claude-plugin/plugin.json"; d = json.load(open(p))
d["agents"] = ["./" + f for f in sorted(glob.glob("claude-agents/*.md"))]
json.dump(d, open(p, "w"), indent=2)
PY
# 2. Upload zips for Claude.ai / Claude desktop / ChatGPT (folder at the top level, as they require)
rm -f dist/*.zip
(cd skills && zip -qr ../dist/agent-squad.zip agent-squad -x '*/__pycache__/*' && zip -qr ../dist/bubs-setup.zip bubs-setup)
# 3. Check
command -v claude >/dev/null && claude plugin validate . | tail -1 || true
ls -la dist
