"""What a runtime can really do. Model support and host-runtime support are different things.

A model can't install a skill or start a sub-agent by itself: the host runtime does that. So each
capability names who provides it.
"""

CAPABILITIES = ("files", "web", "code", "parallel_agents", "skills_install", "tools", "streaming", "memory")

# Host runtimes: what the host gives the model. "user" means the user must do it by hand.
HOSTS = {
    "claude-code": {"files": True, "web": True, "code": True, "parallel_agents": True,
                    "skills_install": "host", "tools": True, "streaming": True, "memory": False},
    "codex": {"files": True, "web": "config", "code": True, "parallel_agents": True,
              "skills_install": "host", "tools": True, "streaming": True, "memory": False},
    "chatgpt": {"files": "upload", "web": "toggle", "code": "toggle", "parallel_agents": False,
                "skills_install": "user", "tools": "toggle", "streaming": True, "memory": False},
    "claude-ai": {"files": "upload", "web": "toggle", "code": "toggle", "parallel_agents": False,
                  "skills_install": "user", "tools": "toggle", "streaming": True, "memory": False},
    # Gemini CLI: reads the V2 skill from ~/.gemini/skills/ (Bubs can copy it there on your yes). It
    # documents subagents with their own context; Bubs hasn't verified them, or parallel runs, here.
    "gemini-cli": {"files": True, "web": True, "code": True, "parallel_agents": "unverified",
                   "skills_install": "host", "tools": True, "streaming": True, "memory": False},
    "bubs-app": {"files": True, "web": "provider", "code": False, "parallel_agents": True,
                 "skills_install": False, "tools": True, "streaming": "provider", "memory": True},
    "plain-chat": {"files": False, "web": False, "code": False, "parallel_agents": False,
                   "skills_install": False, "tools": False, "streaming": False, "memory": False},
}

EXECUTION_MODES = ("independent", "parallel", "simulated", "user-assisted", "unavailable")


def available(host, cap):
    """True only for a capability the host provides without the user toggling anything."""
    return HOSTS.get(host, {}).get(cap) is True


def execution_mode(host, needs_parallel=False):
    caps = HOSTS.get(host)
    if caps is None:
        return "unavailable"
    if caps.get("parallel_agents") is True:
        return "parallel" if needs_parallel else "independent"
    if caps.get("files") or caps.get("web"):
        return "simulated"
    return "simulated"


def can_line(host):
    """The Captain's CAN: line, e.g. 'CAN: files yes · web toggle · parallel no'."""
    caps = HOSTS.get(host, {})
    parts = []
    for c in ("files", "web", "code", "parallel_agents"):
        v = caps.get(c, False)
        parts.append(f"{c.replace('_agents', '')} {'yes' if v is True else ('no' if not v else v)}")
    return "CAN: " + " · ".join(parts)
