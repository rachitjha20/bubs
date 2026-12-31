"""Keys for the services an app Bubs built uses (2.0.0b53): payments, email, WhatsApp.

The person types them in the Services panel (Desktop, or the web app's project settings). They are kept
here, outside every workspace, so no AI role, log, chat, plan or uploaded file can hold them:

- in the OS keyring when one is installed (service "bubs-app-secrets", one entry per project), else
- in BUBS_HOME/app-secrets/<project>.json, readable by the owner only (chmod 600).

Each service has a test set and a live set of keys and a mode. A project starts in test mode, and only the
person's own "Go live" press (``go_live``, with its confirmation words) turns a service live; nothing a run,
an approval or a publish does can. Values are never returned to a client: ``view`` shows names, whether each
is set and its last 4 characters. ``values`` is for Bubs' own code that hands them to the host when publishing
("Put it online"), and it gives live values only for services already switched to live.
"""
import json
import os
import re
import threading

from . import BubsError
from .db import home
from .memory import now

SERVICE = "bubs-app-secrets"
PART_OF = {"stripe": "payments", "razorpay": "payments", "resend": "email", "smtp": "email",
           "link": "whatsapp", "cloud": "whatsapp"}
NAMES = {
    "stripe": ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"],
    "razorpay": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"],
    "resend": ["RESEND_API_KEY", "EMAIL_FROM"],
    "smtp": ["SMTP_URL", "EMAIL_FROM"],
    "link": ["WHATSAPP_NUMBER"],
    "cloud": ["WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN",
              "WHATSAPP_NUMBER"],
}
# Names that are plain settings, not secrets: shown in full.
PLAIN = {"EMAIL_FROM", "WHATSAPP_NUMBER", "WHATSAPP_PHONE_NUMBER_ID"}
# Key shapes per mode. A live key can't be saved as a test key, and the reverse.
PREFIX = {
    "STRIPE_SECRET_KEY": {"test": ("sk_test_", "rk_test_"), "live": ("sk_live_", "rk_live_")},
    "STRIPE_WEBHOOK_SECRET": {"test": ("whsec_",), "live": ("whsec_",)},
    "RAZORPAY_KEY_ID": {"test": ("rzp_test_",), "live": ("rzp_live_",)},
    "RESEND_API_KEY": {"test": ("re_",), "live": ("re_",)},
    "SMTP_URL": {"test": ("smtp://", "smtps://"), "live": ("smtp://", "smtps://")},
}
MODES = ("test", "live")
CONFIRM = "I understand"
MAX_VALUE = 600
_PID = re.compile(r"^[0-9a-zA-Z_-]{1,64}$")
_EMAIL = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,190}\.[A-Za-z]{2,}$|^[^<>]{0,80}<[^@\s<>]{1,64}@[^@\s<>]{1,190}\.[A-Za-z]{2,}>$")
_PHONE = re.compile(r"^\+?[0-9][0-9 -]{6,18}[0-9]$")
_URL = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{2,5})?(/[^\s]*)?$")
_lock = threading.Lock()


def _keyring():
    if os.environ.get("BUBS_APP_SECRETS_FILE") == "1":      # tests, and computers whose keyring misbehaves
        return None
    try:
        import keyring  # optional
        return keyring
    except Exception:
        return None


def _path(pid):
    return os.path.join(home(), "app-secrets", f"{pid}.json")


def _check_pid(pid):
    if not isinstance(pid, str) or not _PID.match(pid):
        raise BubsError("no such project")
    return pid


def _load(pid):
    _check_pid(pid)
    kr = _keyring()
    raw = None
    if kr is not None:
        try:
            raw = kr.get_password(SERVICE, pid)
        except Exception:
            raw = None
    if raw is None:
        try:
            with open(_path(pid), encoding="utf-8") as f:
                raw = f.read()
        except OSError:
            raw = None
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    data.setdefault("services", {})
    return data


def _save(pid, data):
    blob = json.dumps(data, sort_keys=True)
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(SERVICE, pid, blob)
            try:
                os.remove(_path(pid))
            except OSError:
                pass
            return "keyring"
        except Exception:
            pass
    folder = os.path.dirname(_path(pid))
    os.makedirs(folder, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    tmp = _path(pid) + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(blob)
    os.replace(tmp, _path(pid))
    try:
        os.chmod(_path(pid), 0o600)
    except OSError:
        pass
    return "file"


def where():
    return "the system keyring" if _keyring() is not None else "a file only you can read in Bubs' own folder"


def mask(name, value):
    if not value:
        return ""
    if name in PLAIN:
        return value
    for pre in sorted({p for m in PREFIX.get(name, {}).values() for p in m}, key=len, reverse=True):
        if value.startswith(pre) and not pre.startswith("smtp"):
            return pre + "\u2022\u2022\u2022\u2022" + value[-4:]
    if name == "SMTP_URL":
        m = re.match(r"^(smtps?://)([^:@/]*)(:[^@/]*)?@([^/]+)", value)
        return (m.group(1) + m.group(2) + ":\u2022\u2022\u2022\u2022@" + m.group(4)) if m else "smtp://\u2022\u2022\u2022\u2022"
    return "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022" + value[-4:]


def check_value(name, value, mode):
    """A typed value: one line, a sane length, and the right shape for its mode."""
    if not isinstance(value, str):
        raise BubsError(f"{name} must be text")
    v = value.strip()
    if not v or len(v) > MAX_VALUE or any(c in v for c in "\r\n\0"):
        raise BubsError(f"{name} must be one line of up to {MAX_VALUE} characters")
    want = PREFIX.get(name, {}).get(mode)
    if want and not v.startswith(want):
        other = "live" if mode == "test" else "test"
        if any(v.startswith(p) for p in PREFIX[name].get(other, ())) and PREFIX[name][other] != want:
            raise BubsError(f"that is a {other} key; save it as a {other} key, not a {mode} key")
        raise BubsError(f"{name} should start with {' or '.join(want)}")
    if name == "EMAIL_FROM" and not _EMAIL.match(v):
        raise BubsError("EMAIL_FROM must be an address like orders@yourshop.in or Shop <orders@yourshop.in>")
    if name == "WHATSAPP_NUMBER" and not _PHONE.match(v):
        raise BubsError("WHATSAPP_NUMBER must be a phone number with its country code, like +91 98765 43210")
    return v


def _svc(data, provider):
    if provider not in NAMES:
        raise BubsError(f"unknown service {provider!r}")
    s = data["services"].setdefault(provider, {})
    s.setdefault("mode", "test")
    s.setdefault("test", {})
    s.setdefault("live", {})
    return s


def set_keys(pid, provider, mode, values):
    """Save (or, with "", remove) keys for one provider and mode. Returns the view."""
    if mode not in MODES:
        raise BubsError("mode must be test or live")
    if provider == "link":
        mode = "test"            # the chat link has nothing to charge or send: one set, always on
    if not isinstance(values, dict) or not values:
        raise BubsError("values must be an object of NAME: value")
    for name in values:
        if name not in NAMES.get(provider, []):
            raise BubsError(f"{name} is not a key for {provider}; its keys are {', '.join(NAMES.get(provider, []))}")
    with _lock:
        data = _load(pid)
        s = _svc(data, provider)
        for name, value in values.items():
            if value in ("", None):
                s[mode].pop(name, None)
            else:
                s[mode][name] = check_value(name, value, mode)
        if mode == "live" and s["mode"] == "live" and missing(provider, s["live"]):
            s["mode"] = "test"   # a live set with a key taken away can't stay live
        s["updated_at"] = now()
        _save(pid, data)
    return view(pid)


def set_public_url(pid, url):
    """The app's public address (Put it online sets it on publish). None forgets it."""
    if url is not None and (not isinstance(url, str) or not _URL.match(url.strip()) or len(url) > 300):
        raise BubsError("the public address must be an https:// address")
    with _lock:
        data = _load(pid)
        if url is None:
            data.pop("public_url", None)
        else:
            data["public_url"] = url.strip().rstrip("/")
        _save(pid, data)


def missing(provider, keys):
    need = [n for n in NAMES[provider] if n != "WHATSAPP_VERIFY_TOKEN" or provider == "cloud"]
    return [n for n in need if not keys.get(n)]


def live_blockers(pid, provider, data=None):
    """What stops a provider going live, in plain words; [] when it can."""
    data = data or _load(pid)
    s = data["services"].get(provider) or {"live": {}}
    out = []
    if provider == "link":
        return ["the chat link sends nothing, so it has no live mode"]
    lack = missing(provider, s.get("live") or {})
    if lack:
        out.append("live keys missing: " + ", ".join(lack))
    if not data.get("public_url"):
        out.append("the app has no public address yet (Put it online gives it one)")
    return out


def go_live(pid, provider, confirm, tested):
    """The person's own press. confirm must be the confirmation words; tested says they made a test payment
    or sent a test message on the public address. Never called by a run, an approval or a publish."""
    if confirm != CONFIRM:
        raise BubsError(f'type "{CONFIRM}" to go live')
    if tested is not True:
        raise BubsError("try it in test mode on the public address first, then tick that you did")
    with _lock:
        data = _load(pid)
        block = live_blockers(pid, provider, data)
        if block:
            raise BubsError("can't go live yet: " + "; ".join(block))
        s = _svc(data, provider)
        s["mode"] = "live"
        s["live_at"] = now()
        _save(pid, data)
    return view(pid)


def back_to_test(pid, provider):
    with _lock:
        data = _load(pid)
        s = _svc(data, provider)
        s["mode"] = "test"
        s["test_at"] = now()
        _save(pid, data)
    return view(pid)


def forget(pid):
    """Delete a project's keys (the project was deleted)."""
    _check_pid(pid)
    kr = _keyring()
    if kr is not None:
        try:
            kr.delete_password(SERVICE, pid)
        except Exception:
            pass
    try:
        os.remove(_path(pid))
    except OSError:
        pass


def _providers_for(services):
    from . import appservices
    return appservices.providers(services)


def view(pid, services=None):
    """What a client may see: names, set or not, masked values, modes, what blocks going live, webhooks.
    services: the project's chosen services (tech["services"]), so chosen providers show even with no keys."""
    data = _load(pid)
    shown = list(_providers_for(services)) if services else []
    shown += [p for p in data["services"] if p not in shown]
    base = data.get("public_url")
    out = {"where": where(), "public_url": base, "providers": []}
    for p in shown:
        if p not in NAMES:
            continue
        s = data["services"].get(p) or {"mode": "test", "test": {}, "live": {}}
        hooks = {"stripe": "/webhooks/stripe", "razorpay": "/webhooks/razorpay", "cloud": "/webhooks/whatsapp"}
        out["providers"].append({
            "id": p, "part": PART_OF[p], "mode": "on" if p == "link" else s.get("mode", "test"),
            "keys": {m: [{"name": n, "set": bool((s.get(m) or {}).get(n)), "shown": mask(n, (s.get(m) or {}).get(n, ""))}
                         for n in NAMES[p]] for m in (("test",) if p == "link" else MODES)},
            "missing_test": missing(p, s.get("test") or {}),
            "live_blockers": live_blockers(pid, p, data),
            "webhook": (base + hooks[p]) if base and p in hooks else (hooks.get(p)),
            "live_at": s.get("live_at"),
        })
    return out


def modes(pid):
    """{payments|email|whatsapp: "test"|"live"} for Put it online's card. A part with several providers is
    live if any of them is."""
    data = _load(pid)
    out = {}
    for p, s in data["services"].items():
        if p not in PART_OF or p == "link":
            continue
        part = PART_OF[p]
        if s.get("mode") == "live" or part not in out:
            out[part] = s.get("mode", "test")
    return out


def values(pid):
    """{NAME: (value, mode)} for Bubs' own publishing code. Live values only for services the person already
    switched to live; otherwise the test values. Never for a client or a model."""
    data = _load(pid)
    out = {}
    pay = [p for p in ("razorpay", "stripe") if p in data["services"]]
    for p, s in data["services"].items():
        if p not in NAMES:
            continue
        mode = "test" if p == "link" else (s.get("mode") or "test")
        for n, v in (s.get(mode) or {}).items():
            out[n] = (v, mode)
    if pay:
        live = [p for p in pay if (data["services"][p].get("mode") == "live")]
        out["PAYMENTS_PROVIDER"] = (",".join(pay), "live" if live else "test")
    for p in ("resend", "smtp"):
        if p in data["services"]:
            out["EMAIL_PROVIDER"] = (p, data["services"][p].get("mode", "test"))
    if data.get("public_url"):
        out["APP_PUBLIC_URL"] = (data["public_url"], "live" if any(m == "live" for _, m in out.values()) else "test")
    return out


def secret_values(pid):
    """Every stored secret value of a project (not plain settings), so logs and errors can be scrubbed."""
    data = _load(pid)
    return [v for s in data["services"].values() for m in MODES for n, v in (s.get(m) or {}).items()
            if n not in PLAIN and v]
