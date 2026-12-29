#!/usr/bin/env bash
# Put the Bubs engine inside Bubs Desktop: a private Python and the Bubs app's code with its web parts,
# in src-tauri/engine/, which `tauri build` ships as a resource. Desktop runs it by itself, so nobody has
# to install or start the Bubs web app. Run from desktop/ before `npx tauri build`.
#
# The Python is python-build-standalone (a relocatable CPython), pinned by release, version and SHA-256.
# The engine is the Bubs app from this checkout (bubs-app/ with the bubs-v2 skill vendored, as
# tools/make_bubs_app.py builds it), installed with its "web" extra into engine/lib.
set -euo pipefail
cd "$(dirname "$0")/.."
PBS_TAG=20261215
PY=3.12.16
# One Python per system Desktop is built for (BUBS_ENGINE_TARGET overrides; the default is this machine).
# Intel Macs aren't covered: on-computer voice (pywhispercpp) ships no Intel Mac wheel.
TARGET="${BUBS_ENGINE_TARGET:-}"
if [ -z "$TARGET" ]; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) TARGET=linux-x64 ;;
    Darwin-arm64) TARGET=macos-arm64 ;;
    MINGW*-x86_64|MSYS*-x86_64|CYGWIN*-x86_64) TARGET=windows-x64 ;;
    *) echo "bundle_engine.sh: no engine for $(uname -s) $(uname -m)" >&2; exit 1 ;;
  esac
fi
case "$TARGET" in
  linux-x64)   TRIPLE=x86_64-unknown-linux-gnu; SHA=482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad ;;
  macos-arm64) TRIPLE=aarch64-apple-darwin;     SHA=608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255 ;;
  windows-x64) TRIPLE=x86_64-pc-windows-msvc;   SHA=51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da ;;
  *) echo "bundle_engine.sh: unknown target $TARGET" >&2; exit 1 ;;
esac
FILE="cpython-${PY}+${PBS_TAG}-${TRIPLE}-install_only_stripped.tar.gz"
OUT=src-tauri/engine
CACHE="${BUBS_ENGINE_CACHE:-$HOME/.cache/bubs-engine}"
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
# Windows' python.exe wants C:\... paths, not Git Bash's /tmp/...
native() { if command -v cygpath >/dev/null; then cygpath -w "$1"; else printf '%s' "$1"; fi; }
mkdir -p "$CACHE"
if [ ! -f "$CACHE/$FILE" ]; then
  curl -fsSL "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${FILE}" -o "$CACHE/$FILE.part"
  mv "$CACHE/$FILE.part" "$CACHE/$FILE"
fi
if [ "$(sha256 "$CACHE/$FILE")" != "$SHA" ]; then
  echo "bundle_engine.sh: $FILE doesn't match its pinned SHA-256" >&2; exit 1
fi
rm -rf "$OUT/python" "$OUT/lib"
mkdir -p "$OUT"
tar -xzf "$CACHE/$FILE" -C "$OUT"            # makes $OUT/python
P="$OUT/python"
if [ "$TARGET" = windows-x64 ]; then PYEXE="$P/python.exe"; STD="$P/Lib"; else PYEXE="$P/bin/python3.12"; STD="$P/lib/python3.12"; fi
# The app as the release zip has it (skill vendored inside), from this checkout.
ZIP=$(ls ../dist/bubs-app-*.zip | head -1)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
"$PYEXE" -m zipfile -e "$(native "$ZIP")" "$(native "$TMP")"   # unzip with the private Python: Git Bash on Windows has no unzip
"$PYEXE" -m pip install --disable-pip-version-check --no-warn-script-location -q \
  --target "$(native "$OUT/lib")" "$(native "$TMP/bubs-app")[web,voice]"
# Byte-code, tests and pip itself aren't needed at run time.
rm -rf "$OUT/lib/bin" "$STD/site-packages/pip" "$STD/ensurepip" "$STD/test" "$STD/idlelib" "$STD/tkinter" \
       "$STD/turtledemo" "$STD/lib2to3" "$STD/pydoc_data"
if [ "$TARGET" = windows-x64 ]; then
  # python.exe needs python312.dll, python3.dll and the vcruntime DLLs beside it; Tcl/Tk, headers,
  # import libraries, pip's launchers and CPython's own test modules go.
  rm -rf "$P/include" "$P/libs" "$P/tcl" "$P/Scripts" "$P/pythonw.exe" "$P"/DLLs/_tkinter.pyd "$P"/DLLs/tcl*.dll \
         "$P"/DLLs/tk*.dll "$P"/DLLs/_test*.pyd
  ENGINE_PY="$P/python.exe"
else
  # The python3.12 binary is linked statically, so libpython's shared copy, Tcl/Tk, headers and man pages go.
  rm -rf "$P/include" "$P/share" "$P"/lib/libpython3* "$P"/lib/libtcl* "$P"/lib/libtk* "$P"/lib/tcl* "$P"/lib/tk* \
         "$P"/lib/itcl* "$P"/lib/thread* "$P"/lib/pkgconfig "$STD"/lib-dynload/_tkinter* "$STD"/config-3.12-*
  # One real python3 (packages copy a link as a second 21 MB file).
  find "$P/bin" -mindepth 1 ! -name python3.12 -delete
  mv "$P/bin/python3.12" "$P/bin/python3"
  ENGINE_PY="$P/bin/python3"
fi
find "$OUT" -name __pycache__ -type d -prune -exec rm -rf {} +
if [ "$TARGET" = macos-arm64 ]; then
  # Apple Silicon runs no unsigned code: give the Python and every library a local (ad-hoc) signature, the
  # same kind the Bubs app itself gets until it is signed with a developer certificate.
  find "$OUT" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0 | while IFS= read -r -d '' f; do
    if file -b "$f" | grep -q Mach-O; then codesign --force --sign - "$f"; fi
  done
fi
"$ENGINE_PY" -s -c "import sys; sys.path.insert(0, r'$(native "$OUT/lib")'); import bubs_core, bubs_app.server, uvicorn; print('engine', bubs_core.__version__, sys.platform)"
du -sh "$OUT"
