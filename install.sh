#!/usr/bin/env bash
# Bubs (agent squad) manual installer for Claude Code. Prefer the plugin:  /plugin install bubs --marketplace rachitjha20/bubs
#   ./install.sh            → user-wide  (~/.claude)
#   ./install.sh --project  → this project only (./.claude)
#   add --no-hooks / --no-statusline to skip those parts
#   --install-mode=ask|trusted|direct   how skill installs from GitHub are handled (asked if omitted)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="$HOME/.claude"; HOOKS=1; STATUS=1; MODE=""
for a in "$@"; do
  case "$a" in
    --project) TARGET="$PWD/.claude" ;;
    --no-hooks) HOOKS=0 ;;
    --no-statusline) STATUS=0 ;;
    --install-mode=*) MODE="${a#*=}" ;;
    *) echo "unknown option $a"; exit 1 ;;
  esac
done

mkdir -p "$TARGET/skills" "$TARGET/agents"
OLD_CFG=""
[ -f "$HOME/.bubs/config.json" ] && OLD_CFG="$(cat "$HOME/.bubs/config.json")"

if [ -z "$MODE" ] && [ -z "$OLD_CFG" ] && [ -t 0 ]; then
  echo "When the squad finds a skill on GitHub you asked it to install, what should it do?"
  echo "  1) ask      always show me the pick and the safety review, and wait for my OK  [default]"
  echo "  2) trusted  install without asking from well-known sources if the review passes; ask otherwise"
  echo "  3) direct   install without asking whenever the safety review passes"
  read -r -p "Choose 1/2/3 [1]: " ans
  case "$ans" in 2) MODE=trusted ;; 3) MODE=direct ;; *) MODE=ask ;; esac
fi
case "${MODE:-}" in ""|ask|trusted|direct) ;; *) echo "--install-mode must be ask, trusted or direct"; exit 1 ;; esac
for d in "$HERE"/skills/*/; do
  name="$(basename "$d")"
  rm -rf "$TARGET/skills/$name" && cp -R "$d" "$TARGET/skills/$name"
done
SKILL_DIR="$TARGET/skills/bubs"
# generate one Claude Code agent per role card (built-in + your custom roles), with real paths baked in
python3 "$SKILL_DIR/scripts/bubs.py" roles sync --out "$TARGET/agents" >/dev/null
chmod +x "$SKILL_DIR/scripts/bubs.py"
if [ -n "$MODE" ] || [ -z "$OLD_CFG" ]; then
  python3 "$SKILL_DIR/scripts/bubs.py" config set install_mode "${MODE:-ask}" >/dev/null
fi
echo "✓ install mode → $(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.bubs/config.json')))['install_mode'])")  (change later: bubs.py config set install_mode ask|trusted|direct)"
echo "✓ skills → $TARGET/skills ($(ls -d "$HERE"/skills/*/ | wc -l): bubs, bubs-setup and the quick-start skills)"
echo "✓ agents → $TARGET/agents/bubs-*.md ($(ls "$TARGET"/agents/bubs-*.md | wc -l) roles; add your own: bubs.py roles add <id> ...)"

if [ $HOOKS = 1 ] || [ $STATUS = 1 ]; then
  SETTINGS="$TARGET/settings.json"
  python3 - "$SETTINGS" "$SKILL_DIR/scripts/bubs.py" "$HOOKS" "$STATUS" <<'PY'
import json, os, sys
path, script, hooks, status = sys.argv[1], sys.argv[2], sys.argv[3] == "1", sys.argv[4] == "1"
cfg = {}
if os.path.exists(path):
    with open(path) as f:
        cfg = json.load(f)
    with open(path + ".bubs-backup", "w") as f:
        json.dump(cfg, f, indent=2)
cmd = f'python3 "{script}"'
if status and "statusLine" not in cfg:
    cfg["statusLine"] = {"type": "command", "command": f"{cmd} statusline"}
if hooks:
    h = cfg.setdefault("hooks", {})
    def add(event, matcher=None):
        entry = {"hooks": [{"type": "command", "command": f"{cmd} hook"}]}
        if matcher:
            entry["matcher"] = matcher
        lst = h.setdefault(event, [])
        if not any("bubs.py" in json.dumps(e) for e in lst):
            lst.append(entry)
    add("PreToolUse", "Task|Agent"); add("PostToolUse", "Task|Agent")
    add("UserPromptSubmit"); add("Stop"); add("StopFailure"); add("Interrupt"); add("SessionStart"); add("SessionEnd")
    add("SubagentStart"); add("SubagentStop")
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w") as f:
    json.dump(cfg, f, indent=2)
print(f"✓ settings → {path} (backup: settings.json.bubs-backup)")
PY
fi

echo
echo "Done. In Claude Code try /bubs-idea-check, /bubs-build-mvp, or just say: use bubs to <your task>"
echo "Note: the bubs-* agents load in your NEXT Claude Code session. Until then Bubs runs each role as a general agent."
echo "Corner widget:  python3 \"$SKILL_DIR/scripts/bubs.py\" serve   → http://localhost:8765"
