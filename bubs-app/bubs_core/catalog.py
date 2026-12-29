"""Read-only view of the Bubs V2 skill package (roles, workflows, teams), plus your own roles.

The skill package is the single source of truth: Application Mode never keeps its own copy of a role.
Your own roles are Markdown cards in <BUBS_HOME>/roles/ (see custom_roles below and docs/CUSTOM_ROLES.md).
"""
import json
import os
import re

from . import BubsError

_HERE = os.path.dirname(os.path.abspath(__file__))
_CANDIDATES = [
    os.environ.get("BUBS_SKILL_DIR", ""),
    os.path.join(_HERE, "skill"),                       # vendored copy inside a release zip
    os.path.join(os.path.dirname(os.path.dirname(_HERE)), "bubs-v2"),  # repository checkout
]


def skill_dir():
    for c in _CANDIDATES:
        if c and os.path.isfile(os.path.join(c, "SKILL.md")):
            return c
    raise BubsError("Bubs V2 skill package not found; set BUBS_SKILL_DIR to the folder holding SKILL.md")


_FIELD = re.compile(r"^- \*\*(?P<k>[A-Za-z ]+):\*\*\s*(?P<v>.+)$", re.M)


CUSTOM_ID = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
CUSTOM_MAX = 8000                 # characters per card: it is sent with every task that role does
CUSTOM_LIMIT = 30                 # cards read; the rest are reported, not loaded
SIZES = ("small", "medium", "large")
TEMPLATE = """# {emoji} {name}

- **Does:** <one line: what this role produces>
- **When to invoke:** <when the Captain should pick it, in the words a user would use>
- **Output:** <what it hands back, and how long>
- **Model size:** medium

You are {emoji} **{name}**. <What to do, step by step, and what good work looks like.>
Say which facts you checked and which you assumed. Keep it short.
"""


def custom_dir():
    from .db import home
    return os.path.join(home(), "roles")



def load_words(pack):
    """The words in a topic pack's "Load words: a, b, c." line (it may wrap) that bring the pack into a task."""
    m = re.search(r"Load words:\s*([^.]+)\.", pack)
    return {w for w in re.findall(r"[a-z0-9]+", m.group(1).lower())} if m else set()

class Catalog:
    def __init__(self, root=None, custom=None):
        """custom: the folder of your own role cards; None = <BUBS_HOME>/roles, False = none."""
        self.root = root or skill_dir()
        self.custom = custom
        self._roles = None
        self.custom_errors = {}

    def read(self, *parts):
        path = os.path.join(self.root, *parts)
        with open(path, encoding="utf-8") as f:
            return f.read()

    def captain(self):
        return self.read("SKILL.md")

    def security_policy(self):
        return self.read("security", "security-policy.md")

    def roles(self):
        if self._roles is None:
            out = {}
            folder = os.path.join(self.root, "roles")
            for name in sorted(os.listdir(folder)):
                if not name.endswith(".md"):
                    continue
                rid = name[:-3]
                text = self.read("roles", name)
                head = text.splitlines()[0] if text else ""
                m = re.match(r"#\s*(\S+)\s+(.+)", head)
                fields = {m2.group("k").strip().lower(): m2.group("v").strip() for m2 in _FIELD.finditer(text)}
                out[rid] = {
                    "id": rid,
                    "emoji": m.group(1) if m else "",
                    "name": m.group(2).strip() if m else rid,
                    "team": re.search(r"\*\*Team:\*\*\s*(\S+)", text).group(1) if "**Team:**" in text else "",
                    "does": fields.get("responsibility", ""),
                    "output": fields.get("output", ""),
                    "when": fields.get("when to invoke", ""),
                    "size": fields.get("model size", "").split()[0].strip("`*.,").lower() if fields.get("model size") else "",
                    "text": text,
                }
            out.update(self._custom_roles(set(out)))
            self._roles = out
        return self._roles

    def _custom_roles(self, builtin):
        """Your own role cards. A bad card is skipped and reported in custom_errors, never fatal."""
        from . import security
        folder = custom_dir() if self.custom is None else self.custom
        self.custom_errors = {}
        if not folder or not os.path.isdir(folder):
            return {}
        out = {}
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".md"):
                continue
            rid = name[:-3]
            try:
                if len(out) >= CUSTOM_LIMIT:
                    raise BubsError(f"only {CUSTOM_LIMIT} custom roles are read")
                if not CUSTOM_ID.match(rid):
                    raise BubsError("the file name is the role id: 2-40 lowercase letters, digits or -, "
                                    "starting with a letter")
                if rid in builtin:
                    raise BubsError(f"{rid} is a built-in role; custom roles can't replace one, pick another name")
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    text = f.read(CUSTOM_MAX + 1)
                if len(text) > CUSTOM_MAX:
                    raise BubsError(f"the card is over {CUSTOM_MAX:,} characters; it's sent with every task, keep it short")
                if security.has_secret(text):
                    raise BubsError("the card holds what looks like a secret; role cards are sent to the model")
                head = text.splitlines()[0] if text else ""
                m = re.match(r"#\s*(\S+)\s+(.+)", head)
                fields = {m2.group("k").strip().lower(): m2.group("v").strip() for m2 in _FIELD.finditer(text)}
                does = fields.get("does") or fields.get("responsibility") or ""
                if not does or does.startswith("<"):
                    raise BubsError("add a '- **Does:** ...' line saying what the role produces")
                body = _FIELD.sub("", text.split("\n", 1)[1] if "\n" in text else "").strip()
                if len(body) < 40 or "<What to do" in body:
                    raise BubsError("write the role's instructions under the fields (at least a couple of sentences)")
                size = (fields.get("model size") or "medium").split()[0].strip("`*.,").lower()
                if size not in SIZES:
                    raise BubsError("Model size must be small, medium or large")
                when = fields.get("when to invoke", "")
                out[rid] = {"id": rid, "emoji": m.group(1) if m else "🧩", "name": m.group(2).strip() if m else rid,
                            "team": "custom", "does": does, "output": fields.get("output", ""),
                            "when": "" if when.startswith("<") else when, "size": size, "text": text, "custom": True}
            except (BubsError, OSError, UnicodeDecodeError) as e:
                self.custom_errors[name] = str(e)
        return out

    def expertise(self, rid):
        """A built-in role's expertise pack (expertise/<rid>.md), or "" for custom roles and older skill folders."""
        path = os.path.join(self.root, "expertise", rid + ".md")
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,39}", rid) or not os.path.isfile(path):
            return ""
        return self.read("expertise", rid + ".md")

    def expertise_extras(self, rid):
        """A built-in role's topic packs (expertise/<rid>-<topic>.md, such as developer-laravel) as {topic: text}."""
        folder = os.path.join(self.root, "expertise")
        if not self.expertise(rid) or not os.path.isdir(folder):
            return {}
        return {n[len(rid) + 1:-3]: self.read("expertise", n) for n in sorted(os.listdir(folder))
                if n.startswith(rid + "-") and n.endswith(".md") and re.fullmatch(r"[a-z0-9-]+", n[len(rid) + 1:-3])}

    def role(self, rid):
        try:
            return self.roles()[rid]
        except KeyError:
            raise BubsError(f"unknown role {rid!r}") from None

    def workflows(self):
        folder = os.path.join(self.root, "workflows")
        out = {}
        for name in sorted(os.listdir(folder)):
            if name.endswith(".md"):
                text = self.read("workflows", name)
                title = text.splitlines()[0].lstrip("# ").strip() if text else name
                out[name[:-3]] = {"id": name[:-3], "title": title, "text": text}
        return out

    def workflow(self, wid):
        """One workflow with its V2 contract read into fields: the roles it uses (in the order its
        contract names them), its acceptance criteria, approval gates and deliverables."""
        wf = self.workflows().get(wid)
        if not wf:
            raise BubsError(f"unknown workflow {wid!r}; one of: {', '.join(sorted(self.workflows()))}")
        text = wf["text"]
        contract = text[text.index("## Contract"):] if "## Contract" in text else ""
        fields = {m.group("k").strip().lower(): m.group("v").strip() for m in _FIELD.finditer(contract)}
        known = self.roles()
        order = []
        for word in re.findall(r"[a-z][a-z-]+", fields.get("required roles", "")):
            if word in known and word not in order:
                order.append(word)
        extra = []      # "only the roles the goal needs from the `company` preset": the Captain may pick from it
        for preset in re.findall(r"`([a-z-]+)` preset", fields.get("required roles", "")):
            try:
                extra += [r for r in self.team(preset)["roles"] if r in known and r not in order and r not in extra]
            except BubsError:
                pass
        return {**wf, "contract": contract.strip(), "roles": order, "optional_roles": extra,
                "acceptance": fields.get("acceptance criteria", ""), "gates": fields.get("approval gates", ""),
                "deliverables": fields.get("final deliverables", ""), "entry": fields.get("entry conditions", ""),
                "use_when": fields.get("use when", "")}

    def teams(self):
        return json.loads(self.read("teams", "teams.json"))

    def team(self, name):
        teams = self.teams()
        if name not in teams:
            raise BubsError(f"unknown team preset {name!r}; known: {', '.join(sorted(teams))}")
        return teams[name]
