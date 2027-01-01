"""Wire the engines together from config. Used by the CLI and the web app alike."""
import json
import os

from . import config as cfgmod
from . import profile, providers, tools
from .catalog import Catalog
from .db import Database, default_path
from .memory import MemoryStore
from .orchestrator import Orchestrator
from .usage import Ledger
from . import BubsError

RULE_PREFIX = "tool_rule."
RULES = ("allow", "ask", "deny")


def make_provider(cfg):
    """The main provider, wrapped with the backup models in ``fallbacks`` when there are any."""
    from .providers import fallback
    return fallback.wrap(_one(cfg), cfg, lambda e: _one({**e, "num_ctx": cfg.get("num_ctx")}))


def _own_ai(cfg, e):
    """A provider for one team_ai or role_ai entry. It keeps the backup models; one on the main provider keeps
    its address (base_url) too."""
    same = e["provider"] == cfg.get("provider")
    return make_provider({**cfg, "provider": e["provider"], "model": e.get("model"),
                          "base_url": cfg.get("base_url") if same else None})


def team_providers(cfg, main):
    """An AI per kind of task, from team_ai, while "different AIs for different jobs" is on. A kind left
    out uses the main AI."""
    if not cfgmod.split_on(cfg):
        return {}
    return {g: _own_ai(cfg, e) for g, e in (cfg.get("team_ai") or {}).items()
            if g in cfgmod.TEAM_GROUPS and isinstance(e, dict) and e.get("provider")}


def role_providers(cfg, main):
    """An AI for one helper, from role_ai (2.0.0b47), while "different AIs for different jobs" is on. It wins
    over its kind's AI in team_ai. A role left out uses its kind's AI, else the main AI."""
    if not cfgmod.split_on(cfg):
        return {}
    return {r: _own_ai(cfg, e) for r, e in (cfg.get("role_ai") or {}).items()
            if r != "captain" and isinstance(e, dict) and e.get("provider")}


def _one(cfg):
    kw = {"num_ctx": cfg.get("num_ctx")} if cfg.get("provider") == "ollama" else {}
    return providers.make(cfg["provider"], model=cfg.get("model"), base_url=cfg.get("base_url"), **kw)


class Bubs:
    def __init__(self, cfg=None, db_path=None, approver=None, tool_approver=None, provider=None):
        self.cfg = cfg or cfgmod.load()
        self.db = Database(db_path or default_path())
        self.store = MemoryStore(self.db)
        from .projects import Projects
        self.projects = Projects(self.db)
        from . import recovery
        # Runs left "running" by a process that stopped (crash, power cut, closed terminal) are marked
        # interrupted now. Finished tasks keep their output; nothing is rerun until you ask for a retry.
        self.recovered = recovery.recover(self.db)
        from . import race
        race.recover(self.db)       # a race cut off the same way: its copies stay, nothing is copied in
        self._seed_legacy_settings()
        self.ledger = Ledger(self.db, self.cfg.get("prices"))
        self.catalog = Catalog()
        self.provider = provider or make_provider(self.cfg)
        self.tools = tools.builtin(tools.Registry(self.db, self.cfg.get("tool_mode", "restricted"), tool_approver),
                                   self.cfg["workspace"], self.store)
        # MCP servers from config.json: their tools join the registry, under the same permission rules.
        from . import mcp, runcheck
        runcheck.register(self.tools, self.cfg["workspace"])   # used only with the run_check setting, and asks first
        # The team's run tools: offered to a run only when running code is on for it (setting or project).
        runner = runcheck.register_team(self.tools, lambda: getattr(self.tools, "workspace", None) or self.cfg["workspace"])
        from . import browsertest   # Bubs' own browser test at the end of a build, with running code on
        browsertest.register_team(self.tools, runner)
        browsertest.register(self.tools, lambda: getattr(self.tools, "workspace", None) or self.cfg["workspace"])
        self.mcp_clients, self.mcp_status = mcp.connect_all(self.cfg.get("mcp_servers") or {}, self.tools)
        # Per-tool rules are kept in the database; unknown tools or values in it are ignored, not trusted.
        for name, rule in self.store.settings_with_prefix(RULE_PREFIX).items():
            if name in self.tools.tools and rule in RULES:
                self.tools.rules[name] = rule
        self.orch = Orchestrator(self.catalog, self.provider, self.db, self.store, self.ledger, self.tools,
                                 approver=approver, budget_tokens=int(self.cfg.get("budget_tokens", 12000)),
                                 max_tokens=int(self.cfg.get("max_tokens", 8192)),
                                 max_tokens_ceiling=int(self.cfg.get("max_tokens_ceiling") or 16384),
                                 parallel=int(self.cfg.get("parallel", 4)),
                                 task_timeout=float(self.cfg.get("task_timeout", 180)),
                                 synthesize=bool(self.cfg.get("synthesize", True)),
                                 revise=bool(self.cfg.get("revise", True)),
                                 streaming=bool(self.cfg.get("streaming", True)),
                                 web_search=self.cfg.get("web_search") is True,
                                 run_check=self.cfg.get("run_check") is True,
                                 run_check_ask=self.cfg.get("run_check_ask") or "never",
                                 captain_plans_teams=bool(self.cfg.get("captain_plans_teams", True)),
                                 model_tiers=cfgmod.tiers_for(self.cfg, self.provider),
                                 team_providers=team_providers(self.cfg, self.provider),
                                 role_providers=role_providers(self.cfg, self.provider),
                                 run_token_limit=int(self.cfg.get("run_token_limit") or 0),
                                 run_cost_limit=float(self.cfg.get("run_cost_limit") or 0),
                                 scheduler_settings=self.cfg.get("scheduler") or {})

    def set_tool_settings(self, mode=None, rules=None):
        """Validate the whole change first, then apply and save it. rules: {tool: allow|ask|deny|None}."""
        errors = []
        if mode is not None and mode not in tools.MODES:
            errors.append(f"mode must be one of {', '.join(tools.MODES)}")
        if rules is not None and not isinstance(rules, dict):
            errors.append("rules must be an object")
        for name, rule in (rules or {}).items() if isinstance(rules, dict) else []:
            if name not in self.tools.tools:
                errors.append(f"no tool named {name}")
            if rule is not None and rule not in RULES:
                errors.append(f"{name}: rule must be allow, ask, deny or null")
        if errors:
            raise BubsError("; ".join(errors))
        if mode is not None:
            cfgmod.save({**self.cfg, "tool_mode": mode})
            self.cfg["tool_mode"] = self.tools.mode = mode
        for name, rule in (rules or {}).items():
            if rule is None:
                self.tools.rules.pop(name, None)
                self.store.delete_setting(RULE_PREFIX + name)
            else:
                self.tools.rules[name] = rule
                self.store.set_setting(RULE_PREFIX + name, rule)
        self.tools.audit("user", "tool-settings", None, "changed", {"mode": mode, "rules": rules})

    def update_settings(self, changes):
        """Validate everything, build the new provider if needed, save, and only then change the running app."""
        clean = cfgmod.validate(changes)
        new = {**self.cfg, **clean}
        provider = self.provider
        if {"provider", "model", "base_url", "num_ctx", "fallbacks", "fallback_on"} & set(clean):
            provider = make_provider(new)
        if "role_ai" in clean:
            unknown = sorted(set(clean["role_ai"]) - set(self.catalog.roles()))
            if unknown:
                raise BubsError(f"role_ai: Bubs has no role called {', '.join(unknown)}")
        if "race_ai" in clean and clean["race_ai"]:
            _own_ai(new, clean["race_ai"])       # racer B's AI must be one Bubs can build, before saving
        if {"team_ai", "role_ai", "split_ai"} & set(clean):
            team_providers(new, provider)        # a provider that can't be built fails here, before saving
            role_providers(new, provider)
        cfgmod.save(new)
        self.cfg.update(clean)
        self.cfg.pop("_keys_in_settings", None)     # save wrote them without the key
        self.provider = self.orch.provider = provider
        for k, attr in (("budget_tokens", "budget"), ("max_tokens", "max_tokens"),
                        ("max_tokens_ceiling", "max_tokens_ceiling"), ("parallel", "parallel"),
                        ("task_timeout", "task_timeout"), ("synthesize", "synthesize"), ("revise", "revise"),
                        ("streaming", "streaming"), ("web_search", "web_search"), ("run_check", "run_check"),
                        ("run_check_ask", "run_check_ask"),
                        ("captain_plans_teams", "captain_plans_teams")):
            if k in clean:
                setattr(self.orch, attr, clean[k])
        if {"model_tiers", "provider"} & set(clean):
            self.orch.model_tiers = cfgmod.tiers_for(self.cfg, provider)
        if {"team_ai", "role_ai", "split_ai", "provider", "base_url", "num_ctx", "fallbacks", "fallback_on"} & set(clean):
            self.orch.team_providers = team_providers(self.cfg, provider)
            self.orch.role_providers = role_providers(self.cfg, provider)
        if "scheduler" in clean:
            from . import scheduler
            self.orch.sched = scheduler.settings({"scheduler": clean["scheduler"]})
        if "run_token_limit" in clean:
            self.orch.run_token_limit = clean["run_token_limit"]
        if "prices" in clean:
            self.ledger.prices = clean["prices"]
        if "run_cost_limit" in clean:
            self.orch.run_cost_limit = clean["run_cost_limit"]
        if "tool_mode" in clean:
            self.tools.mode = clean["tool_mode"]
        return {k: v for k, v in self.cfg.items() if k in cfgmod.DEFAULTS}

    def race_provider(self):
        """Racer B's AI (race_ai), or None for the main AI again."""
        e = self.cfg.get("race_ai") or {}
        return _own_ai(self.cfg, e) if e.get("provider") else None

    def use_workspace(self, path=None):
        """Point the file tools (and the opt-in run check) at one run's folder: the one a client picked for
        it, or the configured workspace when it picked none, so one chat's folder never carries over to
        the next. Call it only while holding the run slot (one run at a time). Returns the folder."""
        from . import runcheck
        ws = tools.check_workspace(path) if path else self.cfg["workspace"]
        if getattr(self.tools, "workspace", None) != ws:
            tools.builtin(self.tools, ws, self.store)
            runcheck.register(self.tools, ws)
        return ws

    def changes(self, run_id):
        """What a run changed in its folder, for the change view (None if Bubs kept no record of it)."""
        from . import changes
        return changes.summary(self.db, run_id)

    def undo(self, run_id, paths=None, anyway=(), redo=False):
        """Put back what a run changed (or, with redo, take back its latest undo). Holds the run slot, so no
        run can write in a folder while it is being put back."""
        from . import changes
        if not self.orch.run_lock.acquire(blocking=False):
            raise BubsError("a run is going; undo when it has finished or been stopped")
        try:
            return changes.redo(self.db, run_id) if redo else changes.undo(self.db, run_id, paths, anyway)
        finally:
            self.orch.run_lock.release()

    def reload_keys(self):
        """Read service.env again and rebuild the provider, so a key saved there (by Bubs Desktop, or by
        hand) works without restarting the app. Returns the variable names read and where the current
        provider's key comes from now. Never returns a key."""
        from . import keys, service as svc
        names = svc.load_env_file(override=True)
        self.provider = self.orch.provider = make_provider(self.cfg)
        self.orch.team_providers = team_providers(self.cfg, self.provider)
        self.orch.role_providers = role_providers(self.cfg, self.provider)
        return {"loaded": names, "provider": self.cfg.get("provider"), "key": keys.where(self.cfg.get("provider"))}

    def _seed_legacy_settings(self):
        """2.0.0a1 kept memory switches in config.json. Copy them into the database once, never again."""
        if self.store.setting("seeded_from_config") == "true":
            return
        for k in cfgmod.LEGACY_MEMORY_KEYS:
            if k in self.cfg:
                self.store.set_setting(k, bool(self.cfg[k]))
        self.store.set_setting("seeded_from_config", True)

    def run(self, goal, team=None, scope="global", size="auto", docs=None, workflow=None, after=None):
        self.orch.scope = scope
        if self.store.setting("auto_extract") == "true" and self.store.enabled():
            # Only the user's own words are mined for memory, never model output (it could be poisoned).
            self.store.ingest(goal, scope=scope, source="user", source_ref="goal")
        plan = self.orch.plan(goal, team=team, size=size, docs=docs, workflow=workflow, after=after)
        return self.orch.run(plan)

    def close(self):
        for c in getattr(self, "mcp_clients", {}).values():
            try:
                c.close()
            except Exception:       # a server that won't stop must not keep Bubs from closing
                pass
        self.db.close()


def doctor(b):
    from . import keys
    h = b.provider.health()
    return {
        "provider": b.provider.name,
        "model": b.provider.model,
        "provider_health": h,
        "model_check": model_check(b.provider.model, h),
        "key": keys.where(b.provider.name),
        "keyring_available": keys.keyring_available(),
        "database": b.db.path,
        "integrity": b.store.integrity(),
        "encryption": "not encrypted by Bubs; use your OS disk encryption",
        "skill_package": b.catalog.root,
        "workspace": b.cfg["workspace"],
        "tool_mode": b.tools.mode,
        "interrupted_runs": [r[0] for r in b.db.q("SELECT id FROM runs WHERE status = 'interrupted' ORDER BY started_at DESC LIMIT 20")],
        "context": context_check(b),
        "mcp": b.mcp_status,
        "models_by_role_size": models_by_size(b),
        "ai_by_kind": ai_by_kind(b),
        "ai_by_role": ai_by_role(b),
        "split_ai": cfgmod.split_on(b.cfg),
        # Settings where a key had been typed into a model box: not used, gone after the next save. Names only.
        "keys_in_settings": list(b.cfg.get("_keys_in_settings") or []),
        "custom_roles": custom_roles(b),
        "run_token_limit": b.orch.run_token_limit or "none",
        "run_cost_limit": (f"${b.orch.run_cost_limit:g}" + (f" (no price for {', '.join(b.orch.unpriced_models())}: runs are refused)"
                                                            if b.orch.unpriced_models() else "")) if b.orch.run_cost_limit else "none",
        "memory": {k: b.store.setting(k) for k in ("memory_enabled", "auto_extract", "allow_sensitive", "summarize_runs")},
        "fallbacks": fallback_status(b),
        "profile": sorted(profile.get(b.store)),
        "update": update_status(b),
    }


def fallback_status(b):
    """The backup models, each with where its key would come from (never the key)."""
    from . import keys
    return [{"provider": f.name, "model": f.model, "key": keys.where(f.name)}
            for f in getattr(b.provider, "fallbacks", [])]


def update_status(b):
    from . import updates
    try:
        return updates.status(b.cfg)
    except Exception as e:   # never let the check break doctor
        return {"error": type(e).__name__}


def model_check(model, health):
    """Is the configured model in the list the key can use? Costs no tokens. Services list ids in
    different shapes (Gemini says models/x), so both forms count. Never claims more than the list shows."""
    import difflib
    names = health.get("models") or []
    if not health.get("ok") or not names:
        return {"listed": None, "detail": "not checked (no model list)"}
    if not model:
        return {"listed": False, "detail": "no model chosen", "close": names[:5]}
    short = {n.split("/", 1)[1] if n.startswith("models/") else n for n in names}
    if model in names or model in short:
        return {"listed": True, "detail": "the key can use it"}
    close = difflib.get_close_matches(model, sorted(short), n=5, cutoff=0.5)
    return {"listed": False, "detail": "not in the list this key can use", "close": close}


def doctor_text(d):
    """doctor's result for a person: what works, what doesn't, and the one next step."""
    h, mc = d["provider_health"], d.get("model_check") or {}
    lines, todo = [f"Provider: {d['provider']}   Model: {d['model'] or '(none chosen)'}"], []
    if d["key"] == "missing":
        from .providers.base import key_hint
        lines.append("Key: missing")
        todo.append(key_hint(d["provider"]))
    else:
        lines.append(f"Key: {d['key']}")
    if h.get("ok"):
        lines.append(f"Service: reachable, {len(h.get('models') or [])} models listed (no tokens used)")
    elif d["key"] != "missing" and h.get("kind") == "auth":
        from .providers.base import key_hint
        lines.append("Service: reachable, but it refused the key")
        todo.append(key_hint(d["provider"], refused=True))
    elif d["key"] != "missing":
        lines.append(f"Service: not reachable: {h.get('detail')}")
        todo.append("Fix the problem above, then run doctor again."
                    + (" For a local server, check that it is running." if d["provider"] in ("ollama", "lmstudio") else ""))
    if d.get("keys_in_settings"):
        todo.append("An API key was typed where a model name goes (" + ", ".join(d["keys_in_settings"]) + "). Bubs "
                    "isn't using it. Save the key under Key for in Bubs Desktop (or as an environment variable), "
                    "then pick a model there; saving settings once removes it from config.json.")
    if not d["model"] and d["provider"] != "mock" and not mc.get("listed") is False:
        todo.append("Choose a model: run setup again, or set `model` in the web app's Settings.")
    if mc.get("listed") is True:
        lines.append(f"Model: {d['model']} is available to this key")
    elif mc.get("listed") is False:
        close = mc.get("close") or []
        lines.append(f"Model: {d['model'] or '(none)'} {mc.get('detail')}"
                     + (f". Close matches: {', '.join(close)}" if close else ""))
        todo.append("Pick a model the key can use: run setup again, or change `model` in the web app's Settings.")
    integ = d["integrity"]
    lines.append(f"Database: {d['database']} ({'ok' if integ.get('ok') else 'PROBLEM: ' + json.dumps(integ)})")
    lines.append(f"Workspace: {d['workspace']} (agents may: {d['tool_mode']})")
    if d.get("interrupted_runs"):
        lines.append(f"Interrupted runs you can retry: {', '.join(d['interrupted_runs'])}")
    for name, s in (d.get("mcp") or {}).items():
        lines.append(f"MCP server {name}: {'ok' if s.get('ok') else 'not started: ' + str(s.get('error') or s.get('detail'))}")
    for f in d.get("fallbacks") or []:
        lines.append(f"Fallback: {f['provider']} {f['model'] or '(its default model)'} (key: {f['key']})")
        if f["key"] == "missing":
            todo.append(f"The fallback {f['provider']} has no key, so it can't step in. Set its key or remove it.")
    up = d.get("update") or {}
    if up.get("update_available"):
        lines.append(f"Update: {up['latest']} is out (you have {up['current']})")
        todo.append(up.get("how") or "Upgrade the Bubs app.")
    if d["provider"] == "mock":
        todo.append("You're on the offline demo: answers are canned. Run setup and pick a real provider for real answers.")
    lines.append("")
    if todo:
        lines.append("To do:")
        lines += [f"  - {t}" for t in todo]
    else:
        lines.append('All set. Try: python3 -m bubs_core run "your goal"')
    lines.append("(Full details: python3 -m bubs_core doctor --json)")
    return "\n".join(lines)


def custom_roles(b):
    from .catalog import custom_dir
    roles = [r["id"] for r in b.catalog.roles().values() if r.get("custom")]
    return {"folder": custom_dir() if b.catalog.custom is None else b.catalog.custom, "loaded": roles,
            "skipped": dict(b.catalog.custom_errors)}


def ai_by_kind(b):
    """Which AI each kind of task runs on (team_ai), with where its key would come from (never the key)."""
    from . import keys
    out = {}
    for g in cfgmod.TEAM_GROUPS:
        p = b.orch.team_providers.get(g)
        out[g] = ({"provider": p.name, "model": p.model or "", "key": keys.where(p.name)} if p
                  else {"provider": b.provider.name, "model": f"{b.provider.model or ''} (main)".strip(), "main": True})
    return out


def ai_by_role(b):
    """The helpers that have an AI of their own (role_ai), with where its key would come from (never the key)."""
    from . import keys
    return {r: {"provider": p.name, "model": p.model or "", "key": keys.where(p.name)}
            for r, p in sorted(b.orch.role_providers.items())}


def models_by_size(b):
    """Which model each role size runs on, and how many roles have that size."""
    sizes = {}
    for r in b.catalog.roles().values():
        sizes[r.get("size") or "medium"] = sizes.get(r.get("size") or "medium", 0) + 1
    out = {z: {"model": b.orch.model_tiers.get(z) or f"{b.provider.model} (main)", "roles": sizes.get(z, 0)}
           for z in cfgmod.SIZES}
    if b.cfg.get("model_tiers") == "auto" and not b.orch.model_tiers:
        out["note"] = f"model_tiers is auto, but {b.provider.name} has no suggestions: every role uses the main model"
    out["critic"] = ("the checking AI in team_ai" if "checking" in b.orch.team_providers
                     else "always the main model (a check must not be weaker than the work)")
    return out


def context_check(b):
    """Does the configured input budget plus output fit the model's context window? Says how it was found
    out, and what to change when it doesn't fit."""
    w = b.orch.window()
    out = {"configured_budget": b.orch.budget, "configured_max_tokens": b.orch.max_tokens,
           "effective_budget": w["budget"], "effective_max_tokens": w["max_tokens"],
           "context_window_requested": w["window"] or "left to the provider", "model_limit": w["limit"],
           "source": w["source"], "ok": w["budget"] >= b.orch.budget and w["max_tokens"] >= b.orch.max_tokens}
    if w["notes"]:
        out["warnings"] = w["notes"]
    return out


def exists():
    return os.path.exists(cfgmod.path())
