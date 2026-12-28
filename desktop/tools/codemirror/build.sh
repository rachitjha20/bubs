#!/usr/bin/env bash
# Build src/vendor/codemirror.js (the Files tab's editor) from the pinned CodeMirror packages, and the
# licence file next to it. Run `npm ci` first. CI runs this and fails if the result differs from the
# committed files, so the bundle in the repository is always exactly what these sources build.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=src/vendor
mkdir -p "$out"
npx --no-install esbuild tools/codemirror/entry.js --bundle --minify --format=esm --target=es2020 \
  --legal-comments=none --log-level=warning \
  --banner:js="/* CodeMirror 6 and its language packages, MIT licence: see codemirror-LICENSES.txt. Built by tools/codemirror/build.sh. */" \
  --outfile="$out/codemirror.js"
node tools/codemirror/licenses.mjs > "$out/codemirror-LICENSES.txt"
