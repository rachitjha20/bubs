"""Wire the engines together from config. Used by the CLI and the web app alike."""
import os

from . import config as cfgmod
from . import providers, tools
from .catalog import Catalog
from .db import Database, default_path
from .memory import MemoryStore
from .orchestrator import Orchestrator
from .usage import Ledger


class Bubs:
    def __init__(self, cfg=None, db_path=None, approver=None, tool_approver=None, provider=None):
        self.cfg = cfg or cfgmod.load()
        self.db = Database(db_path or default_path())
        self.store = MemoryStore(self.db)
        self._seed_legacy_settings()
        self.ledger = Ledger(self.db)
        self.catalog = Catalog()
        self.provider = provider or providers.make(self.cfg["provider"], model=self.cfg.get("model"),
                                                   base_url=self.cfg.get("base_url"))
        self.tools = tools.builtin(tools.Registry(self.db, self.cfg.get("tool_mode", "restricted"), tool_approver),
                                   self.cfg["workspace"], self.store)
        self.orch = Orchestrator(self.catalog, self.provider, self.db, self.store, self.ledger, self.tools,
                                 approver=approver, budget_tokens=int(self.cfg.get("budget_tokens", 12000)),
                                 max_tokens=int(self.cfg.get("max_tokens", 2048)),
                                 parallel=int(self.cfg.get("parallel", 4)),
                                 task_timeout=float(self.cfg.get("task_timeout", 180)))

    def _seed_legacy_settings(self):
        """2.0.0a1 kept memory switches in config.json. Copy them into the database once, never again."""
        if self.store.setting("seeded_from_config") == "true":
            return
        for k in cfgmod.LEGACY_MEMORY_KEYS:
            if k in self.cfg:
                self.store.set_setting(k, bool(self.cfg[k]))
        self.store.set_setting("seeded_from_config", True)

    def run(self, goal, team=None, scope="global", size="auto"):
        self.orch.scope = scope
        if self.store.setting("auto_extract") == "true" and self.store.enabled():
            # Only the user's own words are mined for memory, never model output (it could be poisoned).
            self.store.ingest(goal, scope=scope, source="user", source_ref="goal")
        plan = self.orch.plan(goal, team=team, size=size)
        return self.orch.run(plan)

    def close(self):
        self.db.close()


def doctor(b):
    from . import keys
    h = b.provider.health()
    return {
        "provider": b.provider.name,
        "model": b.provider.model,
        "provider_health": h,
        "key": keys.where(b.provider.name),
        "keyring_available": keys.keyring_available(),
        "database": b.db.path,
        "integrity": b.store.integrity(),
        "encryption": "not encrypted by Bubs; use your OS disk encryption",
        "skill_package": b.catalog.root,
        "workspace": b.cfg["workspace"],
        "tool_mode": b.tools.mode,
        "memory": {k: b.store.setting(k) for k in ("memory_enabled", "auto_extract", "allow_sensitive", "summarize_runs")},
    }


def exists():
    return os.path.exists(cfgmod.path())
