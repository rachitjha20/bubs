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
FILE="cpython-${PY}+${PBS_TAG}-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
SHA=482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad
OUT=src-tauri/engine
CACHE="${BUBS_ENGINE_CACHE:-$HOME/.cache/bubs-engine}"
mkdir -p "$CACHE"
if [ ! -f "$CACHE/$FILE" ]; then
  curl -fsSL "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${FILE}" -o "$CACHE/$FILE.part"
  mv "$CACHE/$FILE.part" "$CACHE/$FILE"
fi
echo "$SHA  $CACHE/$FILE" | sha256sum -c - >/dev/null
rm -rf "$OUT/python" "$OUT/lib"
mkdir -p "$OUT"
tar -xzf "$CACHE/$FILE" -C "$OUT"            # makes $OUT/python
# The app as the release zip has it (skill vendored inside), from this checkout.
ZIP=$(ls ../dist/bubs-app-*.zip | head -1)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
unzip -q "$ZIP" -d "$TMP"
"$OUT/python/bin/python3" -m pip install --disable-pip-version-check --no-warn-script-location -q \
  --target "$OUT/lib" "$TMP/bubs-app[web,voice]"
# Byte-code, tests and pip itself aren't needed at run time.
rm -rf "$OUT/lib/bin" "$OUT/python/lib/python3.12/site-packages/pip" "$OUT/python/lib/python3.12/ensurepip" \
       "$OUT/python/lib/python3.12/test" "$OUT/python/lib/python3.12/idlelib" "$OUT/python/lib/python3.12/tkinter" \
       "$OUT/python/lib/python3.12/turtledemo"
# The python3.12 binary is linked statically, so libpython's shared copy, Tcl/Tk, headers and man pages go.
P="$OUT/python"
rm -rf "$P/include" "$P/share" "$P"/lib/libpython3*.so* "$P"/lib/libtcl* "$P"/lib/libtk* "$P"/lib/tcl* "$P"/lib/tk* \
       "$P"/lib/itcl* "$P"/lib/thread* "$P"/lib/pkgconfig "$P"/lib/python3.12/lib-dynload/_tkinter* \
       "$P"/lib/python3.12/config-3.12-* "$P"/lib/python3.12/lib2to3 "$P"/lib/python3.12/pydoc_data
# One real python3 (packages copy a link as a second 21 MB file).
find "$P/bin" -mindepth 1 ! -name python3.12 -delete
mv "$P/bin/python3.12" "$P/bin/python3"
find "$OUT" -name __pycache__ -type d -prune -exec rm -rf {} +
"$OUT/python/bin/python3" -s -c "import sys; sys.path.insert(0, '$OUT/lib'); import bubs_core, bubs_app.server, uvicorn; print('engine', bubs_core.__version__)"
du -sh "$OUT"
