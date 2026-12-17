"""`q audit`: consistency and data-boundary checks. A report, not a commit gate.

Each check returns pass, fail, or could-not-check, with evidence lines.
A check that finds nothing to look at says could-not-check; it never passes
on an empty input.
"""

import os
import re
import subprocess

from . import index as indexmod
from . import retros as retromod
from .result import COULD_NOT_CHECK, FAIL, PASS, UsageError
from .tickets import ticket_dirs

SKIP_DIRS = {".git", "site", "out", "__pycache__"}
TEXT_EXT = {".md", ".json", ".py", ".txt", ".html", ".svg", ".yml", ".yaml", ".cfg", ".toml", ".ini", ".sh", ""}

# Shapes of real credentials. Each is specific enough that prose rarely trips it.
# This is a shape list, not a secret detector: a pass means none of these shapes, not no secrets.
SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("cloud access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("code-host token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|glpat-[A-Za-z0-9_-]{20,})")),
    ("chat bot token", re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}")),
    ("api secret key", re.compile(r"\b(?:sk-[A-Za-z0-9]{20,}|[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{35})")),
    ("bearer or basic credential", re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/-]{20,}=*")),
    ("signed web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("password in a URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]{6,}@")),
    ("assigned secret", re.compile(
        r"(?i)(?<![A-Za-z0-9])[A-Za-z0-9_-]*(?:api[_-]?key|secret|token|passw(?:or)?d)[A-Za-z0-9_-]*"
        r"[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_./+=~-]{16,}")),
]
DIAGRAM_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
IN_WORDS_RE = re.compile(r"^(\*\*)?In words:(\*\*)?")


def _read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as fh:
        return fh.read()


def _index_rows(root):
    try:
        text = _read(root, "tickets/INDEX.md")
    except FileNotFoundError:
        return None
    return indexmod.parse_index(text)


def check_index_rows(root):
    rows = _index_rows(root)
    if rows is None:
        return COULD_NOT_CHECK, ["tickets/INDEX.md is missing. Restore it, then run `q index`."]
    folders = ticket_dirs(root)
    if not folders:
        return COULD_NOT_CHECK, ["tickets/ has no ticket folders."]
    listed = {r["id"] for r in rows}
    ev = [f"tickets/{f}/ has no row in tickets/INDEX.md. Run `q index`." for f in folders if f not in listed]
    ev += [f"tickets/INDEX.md has a row for {i}, but tickets/{i}/ does not exist." for i in sorted(listed - set(folders))]
    return (FAIL if ev else PASS), ev or [f"{len(folders)} ticket folders, {len(rows)} index rows."]


def check_pattern_anchors(root):
    rows = _index_rows(root)
    if rows is None:
        return COULD_NOT_CHECK, ["tickets/INDEX.md is missing."]
    try:
        text = _read(root, "retros/PATTERNS.md")
    except FileNotFoundError:
        return COULD_NOT_CHECK, ["retros/PATTERNS.md is missing."]
    tags = {t for r in rows for t in r["tags"]}
    anchors = set(re.findall(r"^##\s+([a-z0-9]+(?:-[a-z0-9]+)*)\s*$", text, re.M))
    if not tags and not anchors:
        return COULD_NOT_CHECK, ["no pattern tags in the index and no pattern sections in PATTERNS.md."]
    ev = [f"index tag '{t}' has no '## {t}' section in retros/PATTERNS.md." for t in sorted(tags - anchors)]
    ev += [f"retros/PATTERNS.md section '{a}' is not a tag on any index row." for a in sorted(anchors - tags)]
    return (FAIL if ev else PASS), ev or [f"{len(tags)} tags, each with a section, and no extra sections."]


def _walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            yield os.path.relpath(os.path.join(dirpath, name), root)


def tracked_files(root):
    """Files git tracks under root, or every file outside build folders when root is not a git repo."""
    try:
        res = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, check=True)
        files = [f for f in res.stdout.decode().split("\0") if f]
        if files and os.path.abspath(
                subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True,
                               text=True, check=True).stdout.strip()) == os.path.abspath(root):
            return files, "git ls-files"
    except (OSError, subprocess.CalledProcessError):
        pass
    return list(_walk(root)), "every file outside .git, site, out"


def check_in_words(root):
    docs = [f for f in _walk(root) if f.endswith(".md")]
    found, ev = 0, []
    for rel in docs:
        lines = _read(root, rel).splitlines()
        fence = False
        for n, line in enumerate(lines):
            s = line.strip()
            if s.startswith("```"):
                fence = not fence
                continue
            if fence or not DIAGRAM_RE.search(s):
                continue
            found += 1
            nxt = next((l.strip() for l in lines[n + 1:] if l.strip()), "")
            if not IN_WORDS_RE.match(nxt):
                ev.append(f"{rel} line {n + 1}: a drawing with no 'In words:' block after it. Add one.")
    if not found:
        return COULD_NOT_CHECK, ["no document embeds a drawing, so there is nothing to check."]
    return (FAIL if ev else PASS), ev or [f"{found} drawings, each followed by 'In words:'."]


def check_secrets(root):
    files, how = tracked_files(root)
    scanned, ev = 0, []
    for rel in files:
        if os.path.splitext(rel)[1].lower() not in TEXT_EXT:
            continue
        try:
            text = _read(root, rel)
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        scanned += 1
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in SECRET_PATTERNS:
                if rx.search(line):
                    ev.append(f"{rel} line {n}: looks like a {name}. Remove it and rotate it if it was real.")
    if not scanned:
        return COULD_NOT_CHECK, [f"no text files to scan ({how})."]
    return (FAIL if ev else PASS), ev or [f"{scanned} text files scanned ({how}) for {len(SECRET_PATTERNS)} shapes; none found. "
                                          "A pass is not proof that no secret is present."]


def check_lessons_have_retros(root):
    rows = _index_rows(root)
    if rows is None:
        return COULD_NOT_CHECK, ["tickets/INDEX.md is missing."]
    if not rows:
        return COULD_NOT_CHECK, ["tickets/INDEX.md has no rows."]
    ev = []
    for r in rows:
        has_retro = os.path.exists(os.path.join(root, "retros", f"{r['id']}.md"))
        if r["lesson"] != indexmod.NO_RETRO and not has_retro:
            ev.append(f"{r['id']}: the index shows a lesson, but retros/{r['id']}.md does not exist.")
        if r["lesson"] == indexmod.NO_RETRO and r["tags"]:
            ev.append(f"{r['id']}: pattern tags with no retro. Tags come only from a retro.")
        if r["lesson"] == indexmod.NO_RETRO and has_retro:
            ev.append(f"{r['id']}: retros/{r['id']}.md exists, but the index says no retro yet. Run `q index`.")
        if r["lesson"] != indexmod.NO_RETRO and has_retro:
            retro = retromod.load(root, r["id"])
            if r["lesson"] != f"[{indexmod._cell(retro.lesson)}](../retros/{r['id']}.md)":
                ev.append(f"{r['id']}: the index lesson differs from the lesson in retros/{r['id']}.md. Run `q index`.")
            extra = [t for t in r["tags"] if t not in retro.patterns]
            if extra:
                ev.append(f"{r['id']}: tag(s) {', '.join(extra)} in the index, but the retro does not name them. "
                          "Tags come only from a retro. Run `q index`.")
    with_lessons = sum(1 for r in rows if r["lesson"] != indexmod.NO_RETRO)
    return (FAIL if ev else PASS), ev or [f"{with_lessons} lessons, each backed by a retro file."]


CHECKS = (
    ("every ticket folder has an index row", check_index_rows),
    ("pattern tags and PATTERNS.md sections match", check_pattern_anchors),
    ("every drawing has an 'In words:' block", check_in_words),
    ("none of nine common credential shapes in tracked files", check_secrets),
    ("every index lesson and tag comes from a retro", check_lessons_have_retros),
)


def run_all(root):
    results = []
    for name, fn in CHECKS:
        try:
            state, ev = fn(root)
        except UsageError as exc:
            state, ev = COULD_NOT_CHECK, [str(exc)]
        results.append((name, state, ev))
    return results


def overall(results):
    states = {s for _, s, _ in results}
    return FAIL if FAIL in states else COULD_NOT_CHECK if COULD_NOT_CHECK in states else PASS
