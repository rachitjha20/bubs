"""bubs: install wizard and command line for Application Mode. ``python -m bubs_core --help``."""
import argparse
import os
import json
import shutil
import sys
import tempfile
import time

from . import BubsError, __version__
from . import config as cfgmod
from . import install, keys, profile, providers
from .orchestrator import card

PROVIDERS = [("anthropic", "Anthropic (Claude)"), ("openai", "OpenAI (ChatGPT's models)"), ("gemini", "Google Gemini"),
             ("mistral", "Mistral"), ("deepseek", "DeepSeek"), ("xai", "xAI (Grok)"), ("groq", "Groq"),
             ("qwen", "Qwen (Alibaba Cloud Model Studio)"), ("openrouter", "OpenRouter (many makers' models with one key)"), ("together", "Together AI"),
             ("fireworks", "Fireworks AI"), ("cerebras", "Cerebras"), ("moonshot", "Moonshot AI (Kimi)"), ("zai", "Z.ai (GLM)"), ("nvidia", "NVIDIA (build.nvidia.com)"), ("huggingface", "Hugging Face Inference Providers"), ("deepinfra", "DeepInfra"),
             ("ollama", "Ollama (local, no key)"), ("lmstudio", "LM Studio (local, no key)"),
             ("openai-compatible", "Any other OpenAI-compatible server"), ("mock", "Offline demo (no model, canned answers)")]


def choose(ask, say, question, options, default=1):
    say(question)
    for n, (_, label) in enumerate(options, 1):
        say(f"  {n}. {label}")
    while True:
        raw = ask(f"Choose 1-{len(options)} [{default}]: ").strip() or str(default)
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1][0]
        say("Please type one of the numbers.")


def yes(ask, question, default=False):
    raw = ask(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not raw else raw in ("y", "yes")


def wizard(ask=input, say=print, project_dir=None):
    """Interactive setup. Never asks for an API key to be typed in; never needs one for Skill Mode."""
    cfg = cfgmod.load()
    say(f"Bubs {__version__} setup")
    mode = choose(ask, say, "How would you like to use Bubs?", [
        ("skill", "Skill Mode: inside ChatGPT, Claude, Codex or another agent (no install, no API key)"),
        ("app", "Application Mode: a local app on this computer with memory and a dashboard (needs a model)"),
        ("both", "Both")])
    cfg["mode"] = mode
    if mode in ("skill", "both"):
        rt = choose(ask, say, "Where will you use the skill?",
                    [(k, v["label"]) for k, v in install.RUNTIMES.items()])
        cfg["runtime"] = rt
        for s in install.steps(rt):
            say(f"  - {s}")
        if install.RUNTIMES[rt]["how"] == "upload":
            from . import skillzip
            if not skillzip.find_shipped():
                out = os.path.join(project_dir or os.getcwd(), skillzip.NAME)
                if os.path.lexists(out):
                    say(f"  {out} already exists. Upload that file, or move it away to write a new one.")
                elif yes(ask, f"Write the skill zip to {out} now?"):
                    done = skillzip.build(out, overwrite=False)
                    say(f"  Wrote {done['path']}. Upload that file.")
                else:
                    say("  Skipped. No zip was written.")
        if install.RUNTIMES[rt]["how"] == "copy" and install.RUNTIMES[rt].get("target"):
            target = install.resolve(rt, project_dir=project_dir)
            kind, info = install.inspect(target)
            if kind in ("symlink", "file", "foreign"):
                say(f"  {target} already holds something Bubs didn't install. Nothing was copied; move it away first.")
            else:
                q = (f"Replace Bubs {info.get('version')} at {target}? (the old copy is kept as a backup)"
                     if kind == "bubs" else f"Copy the skill to {target} now?")
                if yes(ask, q):
                    done = install.copy_skill(rt, project_dir=project_dir)
                    say(f"  Copied to {done['path']}" + (f" (old copy kept at {done['backup']})" if done["backup"] else ""))
                else:
                    say("  Skipped. Nothing was copied.")
    if mode in ("app", "both"):
        p = choose(ask, say, "Which model provider?", PROVIDERS, default=len(PROVIDERS))
        cfg["provider"] = p
        where = keys.where(p)
        if where == "missing":
            from .providers.base import key_hint
            say(f"  No key found for {p}. {key_hint(p)}")
            say("  Don't paste the key here: Bubs never asks for it, and never writes keys to its config or database.")
        else:
            say(f"  Key: {where}")
        if p in ("openai-compatible",):
            cfg["base_url"] = ask("  Server base URL (for example http://localhost:8000/v1): ").strip() or None
        default_model = providers.DEFAULT_MODELS.get(p, "")
        if p != "mock" and where != "missing":
            # A model list costs no tokens, and tells a new user now (not at the first run) whether the
            # server or key works, and which model names it has.
            try:
                h = providers.make(p, base_url=cfg.get("base_url")).health()
            except Exception as e:          # never let a check stop the setup
                h = {"ok": False, "detail": str(e), "models": []}
            if h.get("ok"):
                models = h.get("models") or []
                say(f"  Checked {p}: reachable, {len(models)} models (no tokens used).")
                if models and not default_model:
                    default_model = models[0]
                    say("  Models there: " + ", ".join(models[:8]) + (" ..." if len(models) > 8 else ""))
            else:
                say(f"  Couldn't reach {p} yet: {h.get('detail')}. You can finish setup and run 'doctor' later.")
        if p != "mock":
            if not default_model:
                say("  This service has no built-in default model, because its model list changes often. Type a model "
                    "name from its website" + (", or leave it empty and run doctor once the key is set: it lists the "
                    "models your key can use." if where == "missing" else "."))
            m = ask(f"  Model name{f' [{default_model}]' if default_model else ''}: ").strip() or default_model
            cfg["model"] = m or None
            if m and where != "missing" and h.get("ok") and h.get("models"):
                from .app import model_check
                mc = model_check(m, h)
                if mc["listed"] is False:
                    say(f"  Note: {m} is not in the list this key can use."
                        + (f" Close matches: {', '.join(mc['close'])}." if mc.get("close") else "")
                        + " Kept as typed; run setup again to change it.")
        mem_on = yes(ask, "Keep a local memory of facts and decisions (stored only on this computer)?", True)
        learn = mem_on and yes(ask, "Learn from your requests automatically? (otherwise only what you add by hand)", False)
        from .memory import MemoryStore
        store = MemoryStore()   # the database is the one place these switches live
        store.set_setting("memory_enabled", mem_on)
        store.set_setting("auto_extract", learn)
        store.set_setting("seeded_from_config", True)
        store.db.close()
        cfg["tool_mode"] = choose(ask, say, "What may agents do with files in the Bubs workspace?", [
            ("read-only", "Read only"), ("restricted", "Read freely, ask before writing (recommended)"),
            ("full", "Read and write; still ask before deleting or anything external")], default=2)
    saved = cfgmod.save(cfg)
    say(f"Saved your choices to {saved} (no secrets in it).")
    if mode in ("app", "both"):
        say("Next: 'python3 -m bubs_core doctor' (checks the key and model, no tokens used), then "
            "'python3 -m bubs_core run \"your goal\"' or 'python3 -m bubs_core serve'.")
    return cfg


def suggest_and_ask(b, goal, say, ask=input):
    """If one of Bubs's workflows fits the goal, name it and ask whether to use it. Returns its id or ''."""
    from . import suggest
    picks = suggest.workflows(b.catalog, goal, limit=1)
    if not picks:
        return ""
    p = picks[0]
    say(f"Bubs has a workflow for this: {p['title']} ({p['why']}). It uses {', '.join(p['roles'])}.")
    if yes(ask, "Use it? (no = let the Captain plan freely)", True):
        return p["id"]
    return ""


def _bubs(args, approver=None):
    from .app import Bubs
    return Bubs(approver=approver, tool_approver=(lambda t, a: _ask_tool(t, a)) if sys.stdin.isatty() else None)


def _ask_tool(tool, args):
    return yes(input, f"Allow {tool.name} ({tool.level}) with {json.dumps(args)[:200]}?")


def new_role(a, say):
    """Write a starter card for a custom role. Never writes over a file."""
    from . import catalog as cat
    if not a.id or not cat.CUSTOM_ID.match(a.id):
        raise BubsError("give the new role an id: 2-40 lowercase letters, digits or -, e.g. pastry-chef")
    if a.id in cat.Catalog(custom=False).roles():
        raise BubsError(f"{a.id} is a built-in role; pick another id")
    folder = cat.custom_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, a.id + ".md")
    name = a.name or a.id.replace("-", " ").title()
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(cat.TEMPLATE.format(emoji=a.emoji, name=name))
    except FileExistsError:
        raise BubsError(f"{path} already exists; edit it, or pick another id") from None
    say(f"Wrote {path}. Fill in the <...> parts; `roles` shows whether it loads.")
    return 0


def console():
    """The `bubs-app` command and `python -m bubs_core`. Role names carry emoji; a Windows console or pipe may
    default to a legacy code page that can't print them, so both streams are switched to UTF-8 first."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")
    return main()


def main(argv=None, ask=input, say=print):
    ap = argparse.ArgumentParser(prog="bubs", description="Bubs Application Mode")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="install wizard")
    dr = sub.add_parser("doctor", help="check provider, key, model name and database (no tokens used)")
    dr.add_argument("--json", action="store_true", help="every detail, as JSON")
    r = sub.add_parser("run", help="plan and run a goal")
    r.add_argument("goal")
    r.add_argument("--team")
    r.add_argument("--workflow", help="follow one of the skill's workflows (see `workflows`): its roles, order "
                                      "and acceptance criteria")
    r.add_argument("--after", metavar="RUN_ID", help="follow up on an earlier run: every role sees its goal and "
                                                     "final answer (`last` = the latest run)")
    r.add_argument("--scope", default="global")
    r.add_argument("--size", default="auto", choices=["auto", "solo", "duo", "squad", "full"],
                   help="how many roles: auto picks from the goal; full uses a whole preset")
    r.add_argument("--yes", action="store_true", help="approve side-effect tasks without asking")
    r.add_argument("--details", action="store_true", help="also print every role's output (and pre-revision output)")
    r.add_argument("--out", help="also save the answer and every role's output as a new Markdown file")
    r.add_argument("--file", action="append", default=[], metavar="PATH",
                   help="attach a file (text, Markdown, CSV, JSON, code, PDF, Word, Excel, PowerPoint); repeat for "
                        "more. Each role gets them in full when they fit, else the passages that match its task")
    r.add_argument("--no-suggest", action="store_true",
                   help="don't suggest a workflow that fits the goal (the Captain plans freely)")
    sg = sub.add_parser("suggest", help="which of Bubs's workflows fits a goal best (offline, no tokens)")
    sg.add_argument("goal")
    ex = sub.add_parser("export", help="save a run as a Markdown file: final answer first, then each role")
    ex.add_argument("run_id", nargs="?", help="default: the latest run")
    ex.add_argument("--out", help="new file to write (default: print it)")
    ex.add_argument("--brief", action="store_true", help="only the final answer and the team table")
    rt = sub.add_parser("retry", help="rerun the failed or interrupted tasks of a run, reusing what finished")
    rt.add_argument("run_id")
    rt.add_argument("--preview", action="store_true", help="only show what would be rerun")
    rt.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    cg = sub.add_parser("changes", help="what a run changed in its folder (add a file path for its lines)")
    cg.add_argument("run_id")
    cg.add_argument("path", nargs="?")
    ud = sub.add_parser("undo", help="put the files a run changed back as they were (leaves files you changed since)")
    ud.add_argument("run_id")
    ud.add_argument("paths", nargs="*", help="only these files (default: all)")
    ud.add_argument("--anyway", action="store_true", help="also the named files you changed since (redo brings yours back)")
    rd = sub.add_parser("redo", help="take back the latest undo of a run")
    rd.add_argument("run_id")
    sub.add_parser("runs", help="recent runs and their status (interrupted ones can be retried)")
    fb = sub.add_parser("feedback", help="tell Bubs what worked or didn't in a run (kept as memory you can review)")
    fb.add_argument("run_id")
    fb.add_argument("text")
    fb.add_argument("--rating", type=int, choices=range(1, 6))
    m = sub.add_parser("memory", help="inspect and manage memory")
    m.add_argument("action", choices=["list", "search", "add", "delete", "pin", "confirm", "export", "import",
                                      "stats", "health", "conflicts", "keep", "both", "wipe", "purge"])
    m.add_argument("value", nargs="?")
    m.add_argument("--category", default="fact")
    m.add_argument("--scope")
    m.add_argument("--yes", action="store_true", help="skip the typed confirmation for wipe")
    m.add_argument("--over", type=int, help="with keep: the memory it replaces (kept in history as superseded)")
    sub.add_parser("workflows", help="the workflows a run can follow (run --workflow <id>)")
    sub.add_parser("usage", help="token usage, labelled actual / estimated / unknown, and its cost")
    sub.add_parser("prices", help="the price per model that cost figures use (built-in list prices for Claude, OpenAI, Gemini, DeepSeek, Qwen and Groq, and yours)")
    lc = sub.add_parser("live-check", help="a short, capped test against the real AI services you have keys for")
    lc.add_argument("--provider", action="append", choices=["anthropic", "openai", "gemini", "mistral", "deepseek", "xai", "groq",
                                                            "qwen", "openrouter", "together", "fireworks", "cerebras", "moonshot", "zai", "nvidia", "huggingface", "deepinfra",
                                                            "ollama", "lmstudio",
                                                            "openai-compatible"],
                    help="which to check (repeatable); default: every cloud provider you have a key for")
    lc.add_argument("--model", action="append", default=[], metavar="PROVIDER=MODEL",
                    help="the model to use, e.g. openai=<model>; default: a cheap one where Bubs knows it")
    lc.add_argument("--mix", metavar="PROVIDER=MODEL",
                    help="also run one small job on two providers: the writer on the first --provider, the Judge on this one")
    lc.add_argument("--web", action="store_true", help="also try the provider's web search (billed by the provider)")
    lc.add_argument("--mcp", action="store_true", help="also start the MCP servers in config.json and list their tools")
    lc.add_argument("--out", help="where to write the report (default: live-check-<time>.md in this folder)")
    lc.add_argument("--yes", action="store_true", help="don't ask before spending")
    sub.add_parser("mcp", help="the MCP servers in config.json: started or not, and the tools each one gives")
    ms = sub.add_parser("mcp-server", help="be an MCP server (stdio) so AI apps on this computer can start Bubs runs")
    ms.add_argument("--print-config", action="store_true",
                    help="print the entry to paste into an AI app's MCP settings, then stop")
    s = sub.add_parser("serve", help="start the local web app and API (needs the optional FastAPI install)")
    s.add_argument("--port", type=int)
    s.add_argument("--service", action="store_true", help=argparse.SUPPRESS)   # started by `service install`
    op = sub.add_parser("open", help="open the web app in your browser (starts it first if it isn't running)")
    op.add_argument("--port", type=int)
    sv = sub.add_parser("service", help="run the web app and API in the background, started at login")
    sv.add_argument("action", choices=["install", "uninstall", "status"])
    sv.add_argument("--port", type=int)
    tk = sub.add_parser("token", help="the API token scripts and other programs use (X-Bubs-Token header)")
    tk.add_argument("--rotate", action="store_true", help="make a new token (restart the web app or service)")
    tk.add_argument("--person", action="store_true", help="the person key instead: signs the web page in to make "
                    "changes (approvals, settings, Publish). Never give it to a script")
    up = sub.add_parser("upgrade", help="is there a newer Bubs app? With the installer, upgrade to it")
    up.add_argument("--check", action="store_true", help="only check, change nothing")
    up.add_argument("--yes", action="store_true", help="don't ask before upgrading")
    pf = sub.add_parser("profile", help="what to call you and how answers should be written, for every run")
    pf.add_argument("action", nargs="?", choices=["show", "set", "clear"], default="show")
    for fld, what in profile.FIELDS.items():
        pf.add_argument(f"--{fld}", help=what)
    ky = sub.add_parser("key", help="save a provider's API key in the OS keyring (for a service; needs keyring)")
    ky.add_argument("action", choices=["set", "where"])
    ky.add_argument("provider", choices=sorted(n for n, v in keys.ENV_NAMES.items() if v))
    ro = sub.add_parser("roles", help="list the roles: the 31 built-in ones and your own")
    ro.add_argument("action", nargs="?", choices=["list", "new"], default="list")
    ro.add_argument("id", nargs="?", help="for new: the role id, e.g. pastry-chef (also the file name)")
    ro.add_argument("--name", help="for new: the role's display name (default: from the id)")
    ro.add_argument("--emoji", default="🧩", help="for new: the role's emoji")
    bk = sub.add_parser("backup", help="copy the database to a new backup file (safe while Bubs is running)")
    bk.add_argument("--out", help="file to write (default: a new file in BUBS_HOME/backups)")
    bk.add_argument("--list", action="store_true", help="list backups in BUBS_HOME/backups")
    rs = sub.add_parser("restore", help="replace the database with a backup (stop the web app first)")
    rs.add_argument("file")
    rs.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    z = sub.add_parser("skill-zip", help="write bubs-v2-skill.zip for ChatGPT or Claude.ai upload")
    z.add_argument("--out", help="where to write it (default: bubs-v2-skill.zip in the current folder)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "setup":
            wizard(ask, say)
            return 0
        if a.cmd == "suggest":
            from .catalog import Catalog
            from . import suggest
            picks = suggest.workflows(Catalog(), a.goal)
            if not picks:
                say("No Bubs workflow fits this goal closely; the Captain will plan it freely.")
                return 0
            for p in picks:
                say(f"{p['id']:18} {p['title']}  ({p['why']}; score {p['score']})\n{'':18} roles: {', '.join(p['roles'])}")
            say(f'\nUse one: run "your goal" --workflow {picks[0]["id"]}')
            return 0
        if a.cmd == "workflows":
            from .catalog import Catalog
            c = Catalog()
            for wid in c.workflows():
                wf = c.workflow(wid)
                say(f"{wid:18} {wf['title']}\n{'':18} roles: {', '.join(wf['roles']) or '-'}"
                    + (f"\n{'':18} use for: {wf['entry']}" if wf["entry"] else ""))
            say('\nRun one: run "your goal" --workflow <id>')
            return 0
        if a.cmd == "roles":
            from . import catalog as cat
            if a.action == "new":
                return new_role(a, say)
            c = cat.Catalog()
            for rid, role in c.roles().items():
                tag = "  [yours]" if role.get("custom") else ""
                say(f"{role['emoji']} {rid:22} {role['does']}{tag}")
            for name, err in c.custom_errors.items():
                say(f"Skipped {os.path.join(cat.custom_dir(), name)}: {err}")
            say(f"\nYour own roles go in {cat.custom_dir()} (one .md card each; `roles new <id>` writes a starter).")
            return 0
        if a.cmd == "live-check":
            return _live_check(a, say, ask)
        if a.cmd == "restore":
            from . import backup
            from .db import default_path
            info = backup.verify(a.file)
            target = default_path()
            say(f"Backup {a.file}: schema {info['schema']}, {info['counts'].get('memories')} memories, "
                f"{info['counts'].get('runs')} runs.")
            say(f"This replaces {target}. The current database is kept as a pre-restore backup first. "
                "Memories deleted since the backup come back. Stop the web app before you go on.")
            if not a.yes and ask("Type RESTORE to go on: ").strip() != "RESTORE":
                say("Nothing was changed.")
                return 1
            done = backup.restore(a.file, target)
            say(f"Restored (schema {done['schema_before']} -> {done['schema']})."
                + (f" Previous database kept at {done['previous']}" if done["previous"] else ""))
            return 0
        if a.cmd == "skill-zip":
            from . import skillzip
            done = skillzip.build(a.out or os.path.join(os.getcwd(), skillzip.NAME), overwrite=False)
            info = skillzip.check(done["path"])
            say(f"Wrote {done['path']} ({done['files']} files, top folder {info['top']}/, checked)")
            return 0
        if a.cmd == "mcp-server":
            from . import mcp_server
            if a.print_config:
                say(json.dumps(mcp_server.client_config(), indent=2))
                return 0
            return mcp_server.main()
        if a.cmd == "serve":
            try:
                from bubs_app.server import serve
            except ImportError:
                say("The web app needs the optional install: pip install 'fastapi>=0.110' 'uvicorn>=0.29'")
                return 2
            serve(port=a.port, service=a.service)
            return 0
        if a.cmd == "service":
            return _service(a, say)
        if a.cmd == "open":
            return _open(a, say)
        if a.cmd == "token":
            from . import service as svc
            if getattr(a, "person", False):
                # The person key (2.0.0b54): what only the person may do needs it. Never give it to a script.
                say(svc.person_key(rotate=a.rotate))
                if a.rotate:
                    say("New person key saved. Restart the web app or the service so it uses it.")
                return 0
            say(svc.api_token(rotate=a.rotate))
            if a.rotate:
                say("New token saved. Restart the web app or the service so it uses it.")
            return 0
        if a.cmd == "upgrade":
            return _upgrade(a, say, ask)
        if a.cmd == "profile":
            return _profile(a, say)
        if a.cmd == "key":
            return _key(a, say)
        # Only `run --yes` pre-approves side effects. `retry --yes` skips the typed RETRY, never an approval.
        approver = (lambda t: True) if a.cmd == "run" and getattr(a, "yes", False) else (
            lambda t: yes(ask, f"{t['id']} [{t['role']}] wants a side effect: {t['task']}\nAllow it?"))
        b = _bubs(a, approver)
        try:
            if a.cmd == "doctor":
                from .app import doctor, doctor_text
                d = doctor(b)
                say(json.dumps(d, indent=2) if a.json else doctor_text(d))
            elif a.cmd == "export":
                from . import report
                rid = a.run_id or next(iter(r["id"] for r in b.db.q(     # rowid: two runs in the same second
                    "SELECT id FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1")), None)
                if not rid:
                    raise BubsError("no runs yet")
                text = report.run_markdown(b.db, rid, details=not a.brief)
                say(f"Saved run {rid} to {report.write_new(a.out, text)}" if a.out else text)
            elif a.cmd == "run":
                if a.out and os.path.exists(a.out):     # say so before spending any tokens
                    raise BubsError(f"{a.out} already exists. Nothing was run; pick another file name.")
                after = a.after
                if after == "last":
                    after = next(iter(r["id"] for r in b.db.q(
                        "SELECT id FROM runs ORDER BY started_at DESC, rowid DESC LIMIT 1")), None)
                    if not after:
                        raise BubsError("no runs yet to follow up on")
                from . import documents
                docs = documents.load_files(a.file)       # refused before planning, so no tokens are spent
                workflow = a.workflow
                if not (workflow or a.team or a.after or a.no_suggest) and sys.stdin.isatty():
                    workflow = suggest_and_ask(b, a.goal, say) or None
                result = b.run(a.goal, team=a.team, scope=a.scope, size=a.size, docs=docs, workflow=workflow,
                               after=after)
                if result.get("plan_note"):
                    say(f"Note: {result['plan_note']}\n")
                final = result.get("final") or {}
                if final.get("output"):
                    say(f"=== Final answer (Captain) ===\n{final['output']}\n")
                say(card(result, b.ledger))
                if a.details or not final.get("output"):
                    for i, t in result["tasks"].items():
                        if t.get("revision", {}).get("original_output"):
                            say(f"\n--- {i} {t['role']} (before revision) ---\n{t['revision']['original_output']}")
                        if t.get("output"):
                            say(f"\n--- {i} {t['role']} ---\n{t['output']}")
                else:
                    say("\nEach role's own output: add --details, 'export', or open the run in the web app.")
                if a.out:
                    from . import report
                    say(f"Saved to {report.write_new(a.out, report.run_markdown(b.db, result['id']))}")
            elif a.cmd == "changes":
                from . import changes
                if a.path:
                    d = changes.diff(b.db, a.run_id, a.path)
                    say(d["diff"] if d["text"] else d["note"])
                    if d["now"] == "changed-since":
                        say("(It changed again after this run.)")
                    return 0
                c = b.changes(a.run_id)
                if c is None:
                    say("Bubs kept no record of what that run changed (runs before 2.0.0b40 have none).")
                    return 1
                say(f"Run {a.run_id} in {c['workspace']}: {c['state']}")
                for f in c["files"]:
                    lines = f" +{f.get('added_lines', 0)} -{f.get('removed_lines', 0)}" if f.get("text") else ""
                    note = " (put back)" if f["undone"] else " (changed since)" if f["now"] == "changed-since" else ""
                    say(f"  {f['change']:8} {f['path']}{lines}{note}")
                for f in c["other"].get("files") or []:
                    say(f"  {f['change']:8} {f['path']}  (not by Bubs' own saves: undo leaves it)")
                if c["can_undo"]:
                    say(f"\nUndo with: undo {a.run_id}")
                if c["redo"]:
                    say(f"Redo with: redo {a.run_id}")
            elif a.cmd in ("undo", "redo"):
                if a.cmd == "redo":
                    out = b.undo(a.run_id, redo=True)
                else:
                    out = b.undo(a.run_id, a.paths or None, a.paths if a.anyway else ())
                for p in out["restored"]:
                    say(f"  put back  {p}")
                for p in out["removed"]:
                    say(f"  removed   {p}")
                for x in out["skipped"]:
                    say(f"  left      {x['path']}: {x['why']}")
                if not (out["restored"] or out["removed"] or out["skipped"]):
                    say("Nothing to do: the files are already as they were.")
            elif a.cmd == "runs":
                for r in b.db.q("SELECT id, status, retries, started_at, goal FROM runs ORDER BY started_at DESC LIMIT 30"):
                    extra = f" (retried {r['retries']}x)" if r["retries"] else ""
                    say(f"{r['id']}  {r['status']:12} {r['started_at']}  {r['goal'][:60]}{extra}")
                if b.recovered:
                    say(f"\nMarked interrupted at this start: {', '.join(b.recovered)}. Retry with: retry <run id>")
            elif a.cmd == "retry":
                from .recovery import retry_plan
                p = retry_plan(b.db, a.run_id)
                say(f"Retry {p['round']} of run {a.run_id} ({p['run_status']}). Reused as saved: "
                    f"{', '.join(p['reuse']) or 'none'}.\nWill rerun:")
                for t in p["retry"]:
                    say(f"  {t['id']} {t['role']}: was {t['status']}" + (f"; {t['note']}" if t["note"] else ""))
                if a.preview:
                    return 0
                if not a.yes and ask(f"Type RETRY to rerun {len(p['retry'])} task(s): ").strip() != "RETRY":
                    say("Nothing was run.")
                    return 1
                result = b.orch.retry(a.run_id, p["token"])
                final = result.get("final") or {}
                if final.get("output"):
                    say(f"=== Final answer (Captain) ===\n{final['output']}\n")
                say(card(result, b.ledger))
            elif a.cmd == "feedback":
                say(json.dumps(b.store.feedback(a.run_id, a.text, a.rating), indent=2))
            elif a.cmd == "backup":
                from . import backup
                if a.list:
                    say(json.dumps(backup.list_backups(), indent=2))
                else:
                    m = backup.backup(b.db, a.out)
                    say(f"Backup written to {m['path']} ({m['counts']['memories']} memories, schema {m['schema']}, "
                        f"sha256 {m['sha256'][:12]}...). It is not encrypted.")
            elif a.cmd == "mcp":
                if not b.mcp_status:
                    say("No MCP servers are set. Add them under mcp_servers in " + cfgmod.path() +
                        " (see docs/MCP.md).")
                for name, st in b.mcp_status.items():
                    if st["ok"]:
                        srv = st.get("server") or {}
                        say(f"{name}: running ({st['transport']}, {srv.get('name') or 'unnamed'} "
                            f"{srv.get('version') or ''}".rstrip() + f"), {len(st['tools'])} tools")
                        for t in st["tools"]:
                            tool = b.tools.tools[t]
                            say(f"  {t}  [{tool.level}, now {b.tools.decision(tool)}]")
                    else:
                        say(f"{name}: not started: {st['error']}")
            elif a.cmd == "usage":
                say(json.dumps(b.ledger.summary(), indent=2))
            elif a.cmd == "prices":
                from . import prices as pricing
                say(f"Dollars per million tokens. Built-in: Claude, OpenAI and Gemini list prices on {pricing.PRICES_AS_OF}. "
                    "Set your own with the prices setting (it wins).")
                mine = b.ledger.prices
                for m in sorted(set(pricing.BUILT_IN) | set(mine)):
                    p, src = pricing.lookup(m, mine)
                    extra = f", cache read {p['cache_read']:g}" if "cache_read" in p else ""
                    say(f"  {m}: in {p['input']:g}, out {p['output']:g}{extra}  ({src})")
                cur = b.cfg.get("model") or getattr(b.orch.provider, "model", None)
                if cur and not pricing.lookup(cur, mine)[0]:
                    say(f"Your model {cur} has no price, so its runs show tokens only.")
            elif a.cmd == "memory":
                return _memory(b.store, a, say, ask)
        finally:
            b.close()
        return 0
    except BubsError as e:
        say(f"bubs: {e}")
        return 1
    except (KeyboardInterrupt, EOFError):
        # Ctrl-C, or Ctrl-D / a closed input at a question: stop quietly instead of printing a traceback.
        # A run that was going shows as interrupted next time Bubs starts; finished tasks are kept.
        say("\nbubs: stopped." + (" Finished tasks are kept: 'runs' lists the run and 'retry <run id>' carries on." if a.cmd in ("run", "retry") else ""))
        return 130


def _service(a, say):
    from . import service as svc
    if a.action == "status":
        st = svc.status()
        say(f"Service on {st['platform']}: {'installed' if st['installed'] else 'not installed'}, {st['state']}")
        say(f"API token: {svc.token_path()}   Keys for the service: OS keyring (`key set`) or {svc.env_file()}")
        return 0
    lines = svc.install(port=a.port) if a.action == "install" else svc.uninstall()
    for line in lines:
        say(line)
    if a.action == "install":
        port = a.port or cfgmod.load().get("port") or 8765
        say(f"Open http://127.0.0.1:{port}/ ; the API token is in {svc.token_path()} (see docs/API.md).")
        say("A service doesn't see keys set in your terminal: save the key with `key set <provider>`, or put "
            f"NAME=value lines in {svc.env_file()} (chmod 600 on macOS and Linux).")
    return 0


def running(port, timeout=1.5):
    """Is a Bubs web app answering on this port? (GET /health needs no token.)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            return json.loads(r.read() or b"{}").get("ok") is True
    except Exception:
        return False


def _open(a, say, opener=None, wait=10.0):
    """Open the web app, starting `serve` in the background first if nothing answers on the port."""
    import subprocess
    import webbrowser
    port = a.port or cfgmod.load().get("port") or 8765
    url = f"http://127.0.0.1:{port}/"
    if not running(port):
        try:
            import fastapi  # noqa: F401
            import uvicorn  # noqa: F401
        except ImportError:
            say("The web app needs the optional install: pip install 'fastapi>=0.110' 'uvicorn>=0.29'")
            return 2
        flags = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000008}  # DETACHED_PROCESS
        from .db import home
        os.makedirs(home(), exist_ok=True)
        log = open(os.path.join(home(), "serve.log"), "ab")
        subprocess.Popen([sys.executable, "-m", "bubs_core", "serve", "--port", str(port)], stdout=log, stderr=log,
                         stdin=subprocess.DEVNULL, **flags)
        deadline = time.time() + wait
        while time.time() < deadline and not running(port, timeout=0.5):
            time.sleep(0.3)
        if not running(port):
            say(f"Started the web app, but it isn't answering on {url} yet. Run `serve` to see why.")
            return 1
        say(f"Started the web app at {url} (it keeps running in the background; `service install` starts it at login).")
    (opener or webbrowser.open)(url + _web_code_fragment(port))
    say(f"Opened {url}")
    return 0


def _web_code_fragment(port):
    """'#code=...': a one-time code that signs the browser in to the web page (2.0.0b41). It goes after #, so
    it never reaches a server log, and works once. Empty when the app is older or doesn't answer: then the
    page asks for the API token."""
    import urllib.request
    from . import service as svc
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/web/code", data=b"{}", method="POST",
                                     headers={"x-bubs-token": svc.api_token(), "x-bubs-person": svc.person_key(),
                                              "content-type": "application/json"})
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # loopback: never via a proxy
        with direct.open(req, timeout=3) as r:
            code = json.loads(r.read() or b"{}").get("code")
        return f"#code={code}" if isinstance(code, str) and code.replace("-", "").replace("_", "").isalnum() else ""
    except Exception:
        return ""


def _profile(a, say):
    from .memory import MemoryStore
    store = MemoryStore()
    try:
        if a.action == "clear":
            profile.clear(store)
            say("Profile cleared.")
            return 0
        if a.action == "set":
            changes = {f: getattr(a, f) for f in profile.FIELDS if getattr(a, f) is not None}
            if not changes:
                say("Give at least one field, for example: profile set --name Asha --tone \"short and friendly\"")
                return 1
            data = profile.update(store, changes)
        else:
            data = profile.get(store)
        if not data:
            say("No profile yet. Fill it in with: profile set --name ... --language ... --tone ... --format ...")
            return 0
        for f in profile.FIELDS:
            if data.get(f):
                say(f"{f:9} {data[f]}")
        say("\nEvery role and the final answer see this. Change it with `profile set`, remove it with `profile clear`.")
        return 0
    finally:
        store.db.close()


def _key(a, say):
    if a.action == "where":
        say(f"{a.provider}: {keys.where(a.provider)}")
        return 0
    import getpass
    value = getpass.getpass(f"{a.provider} API key (not shown, not saved anywhere but the OS keyring): ").strip()
    if not value:
        say("Nothing saved.")
        return 1
    try:
        ok = keys.store(a.provider, value)
    except Exception as e:     # a keyring with no backend (a headless Linux box) raises here
        say(f"The OS keyring refused it ({type(e).__name__}). Use the env file for a service instead (see `service status`).")
        return 1
    if not ok:
        say("No OS keyring here: pip install 'keyring>=24', or use the env file (see `service status`).")
        return 1
    say(f"Saved in the OS keyring as {keys.SERVICE}/{a.provider}. Bubs reads it when no environment variable is set.")
    return 0


def _upgrade(a, say, ask):
    from . import updates
    st = updates.status(cfgmod.load(), force=True)
    if not st["latest"]:
        say(f"You have {st['current']}. Couldn't reach GitHub to check for a newer version.")
        return 1
    if not st["update_available"]:
        say(f"You have the latest Bubs app ({st['current']}).")
        return 0
    say(f"A newer Bubs app is out: {st['latest']} (you have {st['current']}).")
    if a.check:
        say(st["how"])
        return 0
    if not updates.installed_by_installer():
        say("This copy wasn't installed by the Bubs installer, so upgrade it by hand:\n"
            f"  1. python3 -m bubs_core backup\n  2. download {st['download']} and its .sha256\n"
            "  3. unzip it in a new folder and run doctor from there (your data in ~/.bubs stays)\n"
            "Or reinstall with the installer, which can upgrade itself next time (INSTALLATION.md).")
        return 0
    if not a.yes and not yes(ask, f"Upgrade to {st['latest']} now? (a backup of your database is made first)"):
        say("Not upgraded.")
        return 0
    from . import upgrade as upg
    for line in upg.run(st["latest"], tag=st["tag"]):
        say(line)
    return 0


def _live_check(a, say, ask=input):
    """Run livecheck against real services and write a report that is safe to send back."""
    from . import config as cfgmod
    from . import livecheck
    from .db import Database
    from .usage import Ledger
    models = {}
    for m in a.model:
        if "=" not in m:
            raise BubsError(f"--model takes PROVIDER=MODEL, got {m!r}")
        k, v = m.split("=", 1)
        models[k.strip()] = v.strip()
    chosen = a.provider or livecheck.available()
    cfg = cfgmod.load()
    if not chosen and not a.mcp:
        say("No API key found for Anthropic, OpenAI, Gemini or another hosted service in the environment or the OS keyring, so there is "
            "nothing to check. Set one (see PROVIDER_SETUP.md) or name a local one with --provider ollama.")
        return 1
    plan = []
    for p in chosen:
        model = livecheck.default_model(p, models.get(p))
        if not model:
            say(f"{p}: name the model to try with --model {p}=<model> (Bubs doesn't pick one for {p}).")
            return 1
        plan.append((p, model))
    mix = None
    if getattr(a, "mix", None):
        if "=" not in a.mix or not plan:
            raise BubsError("--mix takes PROVIDER=MODEL, with at least one --provider for the writer")
        mp, mm = (x.strip() for x in a.mix.split("=", 1))
        from .providers import REGISTRY
        if mp not in REGISTRY or not mm:
            raise BubsError(f"--mix: {mp!r} isn't a provider Bubs knows, or the model is missing")
        mix = (mp, mm)
    out = a.out or os.path.join(os.getcwd(), time.strftime("live-check-%Y%m%d-%H%M%S.md"))
    if os.path.exists(out):
        raise BubsError(f"{out} already exists; pick another --out")
    say("Live check: real calls that cost real (small) money, billed by each provider to your key.")
    for p, model in plan:
        say(f"  {p} · {model}: up to 8 calls of at most {livecheck.REPLY_TOKENS} output tokens, plus one "
            f"one-role run capped at ${livecheck.RUN_COST_CAP} (or {livecheck.RUN_TOKEN_CAP:,} tokens without a price)"
            + ("; plus one web search" if a.web else ""))
    if mix:
        say(f"  two providers: one small job, the writer on {plan[0][0]} · {plan[0][1]} and the Judge on {mix[0]} · {mix[1]}, "
            f"capped at ${livecheck.RUN_COST_CAP} (or {livecheck.RUN_TOKEN_CAP:,} tokens without a price)")
    if a.mcp:
        say(f"  MCP: start {len(cfg.get('mcp_servers') or {})} server(s) from config.json and list their tools")
    say(f"The report goes to {out}. It has no keys and none of your own prompts or files.")
    if not a.yes and ask("Go? [y/N] ").strip().lower() not in ("y", "yes"):
        say("Nothing was sent.")
        return 1
    tmp = tempfile.mkdtemp(prefix="bubs-livecheck-")
    db = Database(os.path.join(tmp, "check.db"))
    try:
        ledger = Ledger(db, cfg.get("prices"))
        checks = []
        for p, model in plan:
            say(f"Checking {p} · {model} ...")
            c = livecheck.Check(p, model, ledger, web=a.web)
            for r in c.all():
                say(f"  {r['stage']:13} {r['status']:8} {' '.join(livecheck.scrub(r['detail'] or '').split())[:110]}")
            if mix and (p, model) == plan[0]:
                c.stage("mixed", lambda: c.mixed(*mix))
                r = c.results[-1]
                say(f"  {r['stage']:13} {r['status']:8} {' '.join(livecheck.scrub(r['detail'] or '').split())[:110]}")
            checks.append(c)
        mcp_results = livecheck.mcp_check(cfg.get("mcp_servers")) if a.mcp else None
        text = livecheck.report(checks, mcp_results, ledger)
    finally:
        db.close()
        shutil.rmtree(tmp, ignore_errors=True)
    with open(out, "x", encoding="utf-8") as f:
        f.write(text + "\n")
    say(f"Report: {out}")
    return 0 if "**0 failed.**" in text else 2


def _memory(store, a, say, ask=input):
    act = a.action
    if act == "list":
        for m in store.list(scope=a.scope, status=None):
            say(f"#{m['id']} [{m['category']}/{m['status']}{' pinned' if m['pinned'] else ''}] {m['content']}")
    elif act == "search":
        for m in store.search(a.value or "", scope=a.scope, touch=False):
            say(f"#{m['id']} ({m['score']}) {m['content']}")
    elif act == "add":
        say(f"added #{store.add(a.value, a.category, scope=a.scope or 'global')}")
    elif act == "delete":
        store.delete(int(a.value))
        say(f"deleted #{a.value}")
    elif act == "confirm":
        store.confirm(int(a.value))
        say(f"confirmed #{a.value}")
    elif act == "pin":
        store.pin(int(a.value))
        say(f"pinned #{a.value}")
    elif act == "export":
        data = store.to_json(a.scope)
        if a.value:
            try:
                with open(a.value, "x", encoding="utf-8") as f:     # never over an existing file
                    f.write(data)
            except FileExistsError:
                say(f"{a.value} already exists. Nothing was written; pick another file name.")
                return 1
            say(f"exported to {a.value}")
        else:
            say(data)
    elif act == "import":
        with open(a.value, encoding="utf-8") as f:
            say(json.dumps(store.import_(json.load(f))))
    elif act == "stats":
        say(json.dumps(store.stats(), indent=2))
    elif act == "health":
        h = store.health(a.scope)
        say(f"{h['active']} active memories, {h['candidates']} waiting for your confirm, "
            f"{h['conflicts']} pair(s) that may disagree, {h['unused']} not used in {h['stale_days']} days.")
        if h["conflicts"]:
            say("See them: memory conflicts")
    elif act == "conflicts":
        pairs = store.conflicts(a.scope)
        if not pairs:
            say("No memories disagree.")
        for p in pairs:
            n, o = p["new"], p["old"]
            say(f"#{n['id']} {n['content']}\n  may disagree with\n#{o['id']} {o['content']}\n"
                f"  Until you choose, runs get the newer one (#{n['id']}). Keep one: memory keep {n['id']} --over {o['id']}"
                f"  ·  both are right: memory both {n['id']},{o['id']}")
    elif act in ("keep", "both"):
        if act == "keep":
            if not a.value or a.over is None:
                say("Usage: memory keep <id> --over <other id>")
                return 2
            store.keep(int(a.value), a.over)
            say(f"kept #{a.value}; #{a.over} is superseded (still in its history)")
        else:
            ids = [x for x in (a.value or "").replace(" ", "").split(",") if x]
            if len(ids) != 2:
                say("Usage: memory both <id>,<other id>")
                return 2
            store.both(*ids)
            say(f"#{ids[0]} and #{ids[1]} both stay; this pair won't be listed again")
    elif act == "wipe":
        n = store.count(a.scope)
        say(f"This deletes {n} memories in {('scope ' + a.scope) if a.scope else 'every scope'}.")
        if not a.yes and ask("Type DELETE to confirm: ").strip() != "DELETE":
            say("Nothing was deleted.")
            return 1
        say(f"deleted {store.delete_all(a.scope)} memories")
        say(json.dumps(store.purge(), indent=2))
    elif act == "purge":
        say(json.dumps(store.purge(), indent=2))
    return 0
