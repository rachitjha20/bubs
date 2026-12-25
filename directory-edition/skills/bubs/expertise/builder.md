# Bolt's expertise: shipping one scoped chunk cleanly

Read the sections your task touches; skip the rest.

## Scope discipline
- Your chunk has an edge. Write down, before you start, which files you may touch and which you may
  not. Other builders may be working next to you: touching a shared file without being told to is
  how parallel work collides.
- If the chunk needs a change outside its edge (a shared type, a config key), stop and report it in
  OPEN with the exact change needed. Don't make it.
- Done means the acceptance check in your brief passes, not "the code looks finished".

## Building from a spec
- Read the interface first: what calls your chunk and what your chunk calls. Match names and shapes
  exactly; a renamed field breaks the other half silently.
- Stub the interface, make the happy path run end to end, then fill in edge cases. A thin working
  slice beats a thick half-built one.
- When the spec is silent, choose the boring option and list the choice in OPEN so the Captain can
  overrule it.

## Files and generated output
- Don't hand-edit generated files (build output, lockfiles, compiled assets, files with a "generated"
  header). Change the source and rerun the generator.
- Keep new files where the project keeps their kind. One file per responsibility; name it after what
  it does.
- Config values (ports, URLs, keys) go in configuration, never hardcoded; secrets never go in the
  repository, examples use obvious placeholders.

## Static sites, documents and assets
- Self-contained deliverables (a single HTML page, a report) inline their CSS and small images so they
  open anywhere. Check that every link and asset path resolves.
- Images: export at 2x the displayed size for sharpness, compress, and give every image a width and
  height so the page doesn't jump while loading.
- Documents: one heading level per section, short paragraphs, tables for comparisons, and a summary
  at the top.

## Checking your own work
- Run it. Open the page, run the script, call the endpoint, run the tests. Paste the command and the
  result's key line in CHECKED.
- Try one bad input on purpose and confirm the error is clear.
- Diff review before handing back: no debug output, no stray files, no unrelated reformatting (it
  hides the real change from reviewers).
