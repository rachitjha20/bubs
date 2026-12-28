#!/usr/bin/env bash
# Bubs (agent squad) manual installer for Claude Code. Prefer the plugin:  /plugin install bubs --marketplace rachitjha20/bubs
#   ./install.sh            → user-wide  (~/.claude)
#   ./install.sh --project  → this project only (./.claude)
#   add --no-hooks / --no-statusline to skip those parts
#   --yes                   change settings.json without asking (for scripts; otherwise you are asked first)
#   --install-mode=ask|trusted|direct   how skill installs from GitHub are handled (asked if omitted)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="$HOME/.claude"; HOOKS=1; STATUS=1; MODE=""; YES=0; AGAIN=""
for a in "$@"; do
  case "$a" in
    --project) TARGET="$PWD/.claude"; AGAIN="$AGAIN --project" ;;
    --no-hooks) HOOKS=0; AGAIN="$AGAIN --no-hooks" ;;
    --no-statusline) STATUS=0; AGAIN="$AGAIN --no-statusline" ;;
    --yes|-y) YES=1 ;;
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
echo "✓ install mode → $(python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.bubs/config.json'))).get('install_mode','ask'))")  (change later: bubs.py config set install_mode ask|trusted|direct)"
echo "✓ skills → $TARGET/skills ($(ls -d "$HERE"/skills/*/ | wc -l): bubs, bubs-setup and the quick-start skills)"
echo "✓ agents → $TARGET/agents/bubs-*.md ($(ls "$TARGET"/agents/bubs-*.md | wc -l) roles; add your own: bubs.py roles add <id> ...)"

if [ $HOOKS = 1 ] || [ $STATUS = 1 ]; then
  SETTINGS="$TARGET/settings.json"
  # Work out what would change first, show it, and only write after a yes (or --yes).
  settings_py() {
    python3 - "$1" "$SETTINGS" "$SKILL_DIR/scripts/bubs.py" "$HOOKS" "$STATUS" <<'PY'
import json, os, sys
action, path, script, hooks, status = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1", sys.argv[5] == "1"
cfg = {}
if os.path.exists(path):
    with open(path) as f:
        cfg = json.load(f)
original = json.loads(json.dumps(cfg))
cmd = f'python3 "{script}"'
added = []
if status and "statusLine" not in cfg:
    cfg["statusLine"] = {"type": "command", "command": f"{cmd} statusline"}
    added.append("status line: shows the squad's progress at the bottom of Claude Code")
elif status and action == "plan":
    print("  (you already have a status line; Bubs keeps yours)")
if hooks:
    h = cfg.setdefault("hooks", {})
    new_events = []
    def add(event, matcher=None):
        entry = {"hooks": [{"type": "command", "command": f"{cmd} hook"}]}
        if matcher:
            entry["matcher"] = matcher
        lst = h.setdefault(event, [])
        if not any("bubs.py" in json.dumps(e) for e in lst):
            lst.append(entry)
            new_events.append(event + (f" ({matcher})" if matcher else ""))
    add("PreToolUse", "Task|Agent"); add("PostToolUse", "Task|Agent")
    add("UserPromptSubmit"); add("Stop"); add("StopFailure"); add("Interrupt"); add("SessionStart"); add("SessionEnd")
    add("SubagentStart"); add("SubagentStop")
    if new_events:
        added.append("hooks that record what the squad does, on: " + ", ".join(new_events))
if action == "plan":
    if not added:
        print(f"✓ settings → {path} already has Bubs' hooks and status line; nothing to change")
        sys.exit(3)
    print(f"Bubs would like to add to {path}:")
    for a in added:
        print(f"  - {a}")
    print(f"  Each runs: {cmd} ...  (a local script; it sends nothing over the network)")
    if os.path.exists(path):
        print(f"  Your current file is copied to {path}.bubs-backup first.")
    sys.exit(0)
if os.path.exists(path):
    with open(path + ".bubs-backup", "w") as f:
        json.dump(original, f, indent=2)
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w") as f:
    json.dump(cfg, f, indent=2)
print(f"✓ settings → {path}" + (" (backup: settings.json.bubs-backup)" if original else ""))
PY
  }
  echo
  set +e; settings_py plan; rc=$?; set -e
  if [ $rc = 0 ]; then
    if [ $YES = 1 ]; then
      ok=1
    elif [ -t 0 ]; then
      read -r -p "Add them? [y/N]: " ans
      case "$ans" in y|Y|yes|YES|Yes) ok=1 ;; *) ok=0 ;; esac
    else
      echo "  No terminal to ask on, so nothing was changed. Run again with --yes to allow it."
      ok=0
    fi
    if [ $ok = 1 ]; then
      settings_py apply
    else
      echo "✗ settings.json left as it was. Bubs still works; the corner widget and status line won't follow runs."
      echo "  Add them later:  ./install.sh$AGAIN --yes"
    fi
  elif [ $rc != 3 ]; then
    exit $rc
  fi
fi

echo
echo "Done. In Claude Code try /bubs-idea-check, /bubs-build-mvp, or just say: use bubs to <your task>"
echo "Note: the bubs-* agents load in your NEXT Claude Code session. Until then Bubs runs each role as a general agent."
echo "Corner widget:  python3 \"$SKILL_DIR/scripts/bubs.py\" serve   → http://localhost:8765"
