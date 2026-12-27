# The Bubs engine inside Bubs Desktop

`tools/bundle_engine.sh` fills this folder before a release build: `python/` is a private CPython
(python-build-standalone, pinned by SHA-256) and `lib/` is the Bubs app with its web parts. `tauri build`
ships the folder as a resource, and Bubs Desktop runs the engine by itself (`src/engine.rs`).

Both are left out of git. Without them (a plain `cargo build`), Desktop uses a Bubs app installed on
this computer instead, or says that the engine is missing.
