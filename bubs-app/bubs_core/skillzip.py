"""The standalone skill zip (bubs-v2-skill.zip) for upload-only hosts such as ChatGPT and Claude.ai.

build() writes it deterministically from the vendored skill folder: one top folder ``bubs/`` holding
SKILL.md, sorted entries, fixed timestamps, normalised permissions, no caches. The bytes match the
repository's ``dist/bubs-v2-skill.zip`` for the same skill files.

check() validates a zip without extracting it: exactly one top folder, SKILL.md directly inside it, a
frontmatter block with ``name`` and ``description``, no absolute or ``..`` paths, no caches.
"""
import os
import re
import tempfile
import zipfile

from . import BubsError
from .catalog import skill_dir

NAME = "bubs-v2-skill.zip"
TOP = "bubs"
FIXED = (1980, 1, 1, 0, 0, 0)
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIX = (".pyc", ".tmp")
MAX_DESCRIPTION = 1024


def _entries(src):
    out = []
    for d, dirs, names in os.walk(src):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for n in sorted(names):
            if not n.endswith(SKIP_SUFFIX):
                p = os.path.join(d, n)
                out.append((TOP + "/" + os.path.relpath(p, src).replace(os.sep, "/"), p))
    return sorted(out)


def build(out_path, src=None, overwrite=True):
    """Write the skill zip to out_path and return {"path", "files"} after checking it.

    Staging goes to a new, exclusively created file beside out_path (never a predictable name). With
    overwrite=False an existing out_path is refused instead of replaced."""
    src = src or skill_dir()
    if not os.path.isfile(os.path.join(src, "SKILL.md")):
        raise BubsError(f"no SKILL.md in {src}")
    out_path = os.path.abspath(out_path)
    if not overwrite and os.path.lexists(out_path):
        raise BubsError(f"{out_path} already exists; pass another --out or move it away")
    directory = os.path.dirname(out_path)
    os.makedirs(directory, exist_ok=True)
    entries = _entries(src)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(out_path) + ".", suffix=".part", dir=directory)
    try:
        with os.fdopen(fd, "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
            for arc, p in entries:
                info = zipfile.ZipInfo(arc, FIXED)
                info.external_attr = ((0o100755 if os.access(p, os.X_OK) else 0o100644) & 0xFFFF) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(p, "rb") as f:
                    z.writestr(info, f.read())
        check(tmp)
        try:
            os.chmod(tmp, 0o644)        # mkstemp makes 0600; an upload file is meant to be readable
        except OSError:
            pass
        if overwrite:
            os.replace(tmp, out_path)
        else:
            try:
                os.link(tmp, out_path)
                os.remove(tmp)
            except FileExistsError:
                raise BubsError(f"{out_path} already exists; pass another --out or move it away") from None
            except OSError:
                if os.path.lexists(out_path):
                    raise BubsError(f"{out_path} already exists; pass another --out or move it away") from None
                os.rename(tmp, out_path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return {"path": os.path.abspath(out_path), "files": len(entries)}


def _frontmatter(text):
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return None
    fields = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and k.strip() and not line.startswith((" ", "\t")):
            fields[k.strip()] = v.strip().strip('"').strip("'")
    return fields


def check(path):
    """Return {"top", "files", "name", "description_chars"} or raise BubsError listing every problem."""
    problems = []
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as e:
        raise BubsError(f"{path}: not a readable zip ({e})")
    with z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        for n in names:
            if n.startswith("/") or "\\" in n or ".." in n.split("/"):
                problems.append(f"unsafe path {n!r}")
            if "__pycache__" in n.split("/") or n.endswith(".pyc"):
                problems.append(f"cache file {n!r}")
        tops = sorted({n.split("/", 1)[0] for n in names})
        if len(tops) != 1 or any("/" not in n for n in names):
            problems.append(f"expected one top folder, found {tops}")
        top = tops[0] if tops else ""
        skill = f"{top}/SKILL.md"
        fields = None
        if skill not in names:
            problems.append(f"no {skill}")
        else:
            fields = _frontmatter(z.read(skill).decode("utf-8", "replace"))
            if fields is None:
                problems.append("SKILL.md has no frontmatter block")
            else:
                if not fields.get("name"):
                    problems.append("frontmatter has no name")
                elif fields["name"] != top:
                    problems.append(f"frontmatter name {fields['name']!r} differs from folder {top!r}")
                if not fields.get("description"):
                    problems.append("frontmatter has no description")
                elif len(fields["description"]) > MAX_DESCRIPTION:
                    problems.append(f"description is {len(fields['description'])} characters (max {MAX_DESCRIPTION})")
    if problems:
        raise BubsError(f"{path}: " + "; ".join(problems))
    return {"top": top, "files": len(names), "name": fields["name"], "description_chars": len(fields["description"])}


def find_shipped():
    """The prebuilt zip next to this install (release zip: bubs-app/dist/), or None."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for c in (os.path.join(here, "dist", NAME), os.path.join(os.path.dirname(here), "dist", NAME)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None
