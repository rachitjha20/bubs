"""Read-only view of the Bubs V2 skill package (roles, workflows, teams).

The skill package is the single source of truth: Application Mode never keeps its own copy of a role.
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


class Catalog:
    def __init__(self, root=None):
        self.root = root or skill_dir()
        self._roles = None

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
            self._roles = out
        return self._roles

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
                "deliverables": fields.get("final deliverables", ""), "entry": fields.get("entry conditions", "")}

    def teams(self):
        return json.loads(self.read("teams", "teams.json"))

    def team(self, name):
        teams = self.teams()
        if name not in teams:
            raise BubsError(f"unknown team preset {name!r}; known: {', '.join(sorted(teams))}")
        return teams[name]
