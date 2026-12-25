#!/bin/sh
# Bubs app installer for Linux and macOS. Installs the app into its own Python virtual environment and
# adds a `bubs-app` command. Your data (~/.bubs) is never touched; uninstalling leaves it too.
#
#   curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh
#   sh install.sh [--version 2.0.0b13] [--from bubs-app-2.0.0b13.zip] [--no-web] [--keyring] [--uninstall]
#
# Installs the newest published GitHub release (or the release of --version), never unreleased work.
# Every download is checked against its published SHA-256 before anything is installed.
# Testers only: --main installs the newest (or --version) zip on the main branch instead.
set -eu

REPO="rachitjha20/bubs"
REPO_RAW="https://raw.githubusercontent.com/$REPO/main"
DIST="https://github.com/$REPO/raw/main/dist"
API="https://api.github.com/repos/$REPO/releases?per_page=30"
RELEASE_DL="https://github.com/$REPO/releases/download"
VERSION="" FROM="" EXTRAS="web" UNINSTALL=0 KEYRING=0 MAIN=0

while [ $# -gt 0 ]; do
  case "$1" in
    --version) VERSION="${2:?--version needs a value}"; shift ;;
    --version=*) VERSION="${1#*=}" ;;
    --from) FROM="${2:?--from needs a zip file}"; shift ;;
    --from=*) FROM="${1#*=}" ;;
    --no-web) EXTRAS="" ;;
    --keyring) KEYRING=1 ;;
    --uninstall) UNINSTALL=1 ;;
    --main) MAIN=1 ;;
    -h|--help) sed -n '2,10p' "$0" 2>/dev/null || true; exit 0 ;;
    *) echo "bubs installer: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done
[ "$KEYRING" = 1 ] && EXTRAS="${EXTRAS:+$EXTRAS,}keyring"

say() { printf '%s\n' "$*"; }
die() { printf 'bubs installer: %s\n' "$*" >&2; exit 1; }

case "$(uname -s)" in
  Darwin) BASE="${BUBS_APP_DIR:-$HOME/Library/Application Support/bubs-app}" ;;
  Linux|*BSD) BASE="${BUBS_APP_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/bubs-app}" ;;
  *) die "this script is for Linux and macOS; on Windows use install.ps1" ;;
esac
BIN="${BUBS_BIN_DIR:-$HOME/.local/bin}"
LINK="$BIN/bubs-app"

if [ "$UNINSTALL" = 1 ]; then
  if [ -x "$BASE/venv/bin/bubs-app" ]; then "$BASE/venv/bin/bubs-app" service uninstall >/dev/null 2>&1 || true; fi
  [ -L "$LINK" ] && rm -f "$LINK"
  [ -d "$BASE" ] && rm -rf "$BASE"
  say "Removed the Bubs app from $BASE. Your data in ${BUBS_HOME:-$HOME/.bubs} is still there; delete it yourself if you want it gone."
  exit 0
fi

# ---- Python 3.10 or newer
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
[ -n "$PY" ] || die "needs Python 3.10 or newer. Install it (macOS: brew install python, or python.org; Debian/Ubuntu: sudo apt install python3 python3-venv; Fedora: sudo dnf install python3) and run this again."
"$PY" -c 'import sqlite3; sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(x)")' 2>/dev/null \
  || die "$PY has no SQLite full-text search (FTS5). Use a python.org, Homebrew or distribution Python 3.10+."

fetch() {  # fetch URL FILE
  if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 2 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then wget -q -O "$2" "$1"
  else die "needs curl or wget to download"; fi
}
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
  else "$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"; fi
}

TMP="$(mktemp -d 2>/dev/null || mktemp -d -t bubs)"
trap 'rm -rf "$TMP"' EXIT INT TERM

# ---- which zip
if [ -n "$FROM" ]; then
  [ -f "$FROM" ] || die "no such file: $FROM"
  ZIP="$FROM"
  VERSION="$(basename "$FROM" | sed -n 's/^bubs-app-\(.*\)\.zip$/\1/p')"
  [ -n "$VERSION" ] || die "expected a file named bubs-app-<version>.zip"
  SUM_FILE="$FROM.sha256"
  [ -f "$SUM_FILE" ] || die "no $SUM_FILE next to it; download the .sha256 file too"
elif [ "$MAIN" = 1 ]; then
  if [ -z "$VERSION" ]; then
    fetch "$REPO_RAW/bubs-app/bubs_core/__init__.py" "$TMP/v.py" || die "couldn't reach GitHub to find the version on main"
    VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$TMP/v.py")"
    [ -n "$VERSION" ] || die "couldn't read the version on main"
  fi
  say "Note: --main installs work that may not be released or fully tested yet."
  URL="$DIST/bubs-app-$VERSION.zip"
else
  # The newest published release that ships bubs-app-<version>.zip and its .sha256 (or the one for --version).
  PICK='import json, re, sys
rx = re.compile(r"^bubs-app-((\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?)\.zip$")
pre = {"a": 0, "b": 1, "rc": 2, None: 3}
want, best = sys.argv[2], None
try:
    rels = json.load(open(sys.argv[1], encoding="utf-8"))
except ValueError:
    rels = []
for r in rels if isinstance(rels, list) else []:
    if not isinstance(r, dict) or r.get("draft") or not isinstance(r.get("tag_name"), str):
        continue
    names = {a.get("name") for a in r.get("assets") or [] if isinstance(a, dict)}
    for n in names:
        m = rx.match(n or "")
        if not m or (n + ".sha256") not in names or (want and m.group(1) != want):
            continue
        k = (int(m.group(2)), int(m.group(3)), int(m.group(4)), pre[m.group(5)], int(m.group(6) or 0))
        if best is None or k > best[0]:
            best = (k, m.group(1), r["tag_name"])
if best:
    print(best[1], best[2])'
  fetch "$API" "$TMP/releases.json" || die "couldn't reach GitHub to find the latest release (try again in a minute, or download the zip and use --from)"
  FOUND="$("$PY" -c "$PICK" "$TMP/releases.json" "$VERSION")"
  if [ -z "$FOUND" ]; then
    [ -n "$VERSION" ] && die "Bubs app $VERSION isn't a published release. See https://github.com/$REPO/releases"
    die "found no published release with the Bubs app. See https://github.com/$REPO/releases"
  fi
  VERSION="${FOUND% *}" TAG="${FOUND#* }"
  URL="$RELEASE_DL/$TAG/bubs-app-$VERSION.zip"
fi
if [ -z "$FROM" ]; then
  ZIP="$TMP/bubs-app-$VERSION.zip"
  SUM_FILE="$ZIP.sha256"
  say "Downloading Bubs app $VERSION..."
  fetch "$URL" "$ZIP" || die "couldn't download bubs-app-$VERSION.zip"
  fetch "$URL.sha256" "$SUM_FILE" || die "couldn't download its checksum"
fi
WANT="$(cut -d' ' -f1 < "$SUM_FILE" | tr 'A-F' 'a-f')"
GOT="$(sha256 "$ZIP")"
[ -n "$WANT" ] && [ "$WANT" = "$GOT" ] || die "the zip doesn't match its checksum (expected $WANT, got $GOT). Nothing was installed."
say "Checked the download (SHA-256 $(printf %.16s "$GOT")...)."

# ---- virtual environment and the package
mkdir -p "$BASE"
if [ ! -x "$BASE/venv/bin/python" ]; then
  "$PY" -m venv "$BASE/venv" 2>"$TMP/venv.err" || {
    cat "$TMP/venv.err" >&2
    die "couldn't make a virtual environment. On Debian or Ubuntu: sudo apt install python3-venv, then run this again."
  }
fi
TARGET="$ZIP"
[ -n "$EXTRAS" ] && TARGET="$ZIP[$EXTRAS]"
say "Installing (this takes a minute the first time)..."
"$BASE/venv/bin/python" -m pip install --disable-pip-version-check -q --upgrade "$TARGET" \
  || die "pip couldn't install it; see the messages above. Nothing outside $BASE was changed."
printf '{"version": "%s", "extras": "%s", "installed_at": "%s", "by": "install.sh"}\n' \
  "$VERSION" "$EXTRAS" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$BASE/installer.json"

mkdir -p "$BIN"
ln -sf "$BASE/venv/bin/bubs-app" "$LINK"
INSTALLED="$("$LINK" --version 2>/dev/null || true)"
[ "$INSTALLED" = "$VERSION" ] || die "installed, but \`bubs-app --version\` said '$INSTALLED' instead of $VERSION"

say ""
say "Bubs app $VERSION is installed: $LINK"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) say "Add $BIN to your PATH to type bubs-app anywhere, for example:"
     say "  echo 'export PATH=\"$BIN:\$PATH\"' >> ~/.profile   (zsh: ~/.zshrc), then open a new terminal" ;;
esac
say ""
say "Next:"
say "  bubs-app setup            pick a provider (it names the key to set)"
say "  bubs-app doctor           checks the key and model without using tokens"
say "  bubs-app serve            the web app on http://127.0.0.1:8765/"
say "  bubs-app service install  keep it running in the background, started at login"
say "  bubs-app upgrade          later, to move to a newer version"
