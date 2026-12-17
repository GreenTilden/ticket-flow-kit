"""`q audit`: consistency and data-boundary checks. A report, not a commit gate.

Each check returns pass, fail, or could-not-check, with evidence lines.
A check that finds nothing to look at says could-not-check; it never passes
on an empty input.
"""

import datetime as dt
import os
import re
import subprocess

from . import index as indexmod
from . import retros as retromod
from .result import COULD_NOT_CHECK, FAIL, PASS, UsageError
from .tickets import load_all, ticket_dirs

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
ID_RE = re.compile(r"\b([A-Z][A-Z0-9]*-\d+)\b")
ENTRY_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*$")
DIAGRAM_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
IN_WORDS_RE = re.compile(r"^(\*\*)?In words:(\*\*)?")


def _n(count, word, plural=None):
    """'1 lesson', '2 lessons'."""
    return f"{count} {word if count == 1 else (plural or word + 's')}"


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
    return (FAIL if ev else PASS), ev or [f"{_n(len(folders), 'ticket folder')}, {_n(len(rows), 'index row')}."]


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
    return (FAIL if ev else PASS), ev or [f"{_n(len(tags), 'tag')}, each with a section, and no extra sections."]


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
    return (FAIL if ev else PASS), ev or [f"{_n(found, 'drawing')}, each followed by 'In words:'."]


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
    return (FAIL if ev else PASS), ev or [f"{_n(scanned, 'text file')} scanned ({how}) for {len(SECRET_PATTERNS)} shapes; none found. "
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
    return (FAIL if ev else PASS), ev or [f"{_n(with_lessons, 'lesson')}, each backed by a retro file."]


def _retro_ticket(link):
    """'TKT-102.md' -> 'TKT-102', or None when the link is not a retro file in retros/."""
    m = re.fullmatch(r"(?:\./)?([A-Z][A-Z0-9]*-\d+)\.md", link)
    return m.group(1) if m else None


def check_backlog(root):
    items, problems = retromod.parse_action_items(root)
    if items is None:
        return COULD_NOT_CHECK, ["retros/ACTION-ITEMS.md is missing. Restore it from git."]
    if not items and not problems:
        return COULD_NOT_CHECK, ["retros/ACTION-ITEMS.md has no items, so there is nothing to check."]
    ev = [msg for _, msg in problems]
    tickets = set(ticket_dirs(root))
    seen = {}
    for a in items:
        if a.id in seen:
            ev.append(f"{a.id} appears on lines {seen[a.id]} and {a.line}. Each id is used once; give the new item the next number.")
        seen.setdefault(a.id, a.line)
        for label, link in (("raised by", a.raised_by), ("closed by", a.closed_by)):
            if not link:
                continue
            tid = _retro_ticket(link)
            if tid is None or not os.path.exists(os.path.join(root, "retros", f"{tid}.md")):
                ev.append(f"{a.id} line {a.line}: '{label}' cites {link}, which is not a retro in retros/. Cite the retro file.")
        if a.closed_by and not a.done:
            ev.append(f"{a.id} line {a.line}: open item with 'closed by:'. Check the box, or remove the citation.")
        for target in a.applies_to:
            if target != "any" and target not in tickets:
                ev.append(f"{a.id} line {a.line}: 'for: {target}' is not a ticket folder. Use a ticket id or 'any'.")
    done = sum(a.done for a in items)
    return (FAIL if ev else PASS), ev or [
        f"{_n(len(items), 'item')}, {done} checked; ids unique, every citation is a retro that exists."]


def _date(value):
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def check_timeline(root):
    """Nothing cites a ticket that had not opened yet, or an action item not yet raised."""
    tickets = {t.id: t for t in load_all(root)}
    opened = {tid: _date(t.opened) for tid, t in tickets.items()}
    ev, checked, unjudged = [], 0, []
    retro_dates = {}
    for tid in tickets:
        retro = retromod.load(root, tid)
        if retro is None:
            continue
        d = _date(retro.date)
        if d is None:
            ev.append(f"retros/{tid}.md: 'date:' is {retro.date!r}, not a YYYY-MM-DD date. Write the day you wrote it.")
            continue
        retro_dates[tid] = d
        closed = _date(tickets[tid].closed)
        if closed and d < closed:
            ev.append(f"retros/{tid}.md is dated {d}, before {tid} closed on {closed}. A retro comes after the close.")
    items, _ = retromod.parse_action_items(root)
    raised = {}
    for a in items or []:
        src = _retro_ticket(a.raised_by)
        if src in retro_dates:
            raised.setdefault(a.id, retro_dates[src])

    def cites(text, when, where, self_id=None):
        nonlocal checked
        for ref in sorted(set(ID_RE.findall(text))):
            if ref == self_id:
                continue
            if ref in opened and opened[ref]:
                checked += 1
                if opened[ref] > when:
                    ev.append(f"{where} ({when}) cites {ref}, which opened on {opened[ref]}. "
                              "Move the date, or drop the citation.")
            elif ref in raised:
                checked += 1
                if raised[ref] > when:
                    ev.append(f"{where} ({when}) cites {ref}, which was raised on {raised[ref]}. "
                              "Move the date, or drop the citation.")

    def undated(text, where, self_id=None):
        refs = sorted(r for r in set(ID_RE.findall(text)) if r != self_id and (opened.get(r) or r in raised))
        if refs:
            unjudged.append(f"{where} cites {', '.join(refs)} with no date to compare. "
                            "Move the citation under a dated entry or row.")

    for tid, d in retro_dates.items():
        _, body = retromod.frontmatter.parse(_read(root, f"retros/{tid}.md"))
        cites(body, d, f"retros/{tid}.md", self_id=tid)
    for a in items or []:
        src = _retro_ticket(a.raised_by)
        when = retro_dates.get(src)
        if when is None:
            continue  # check 6 reports a missing retro
        cites(" ".join(a.applies_to) + " " + a.text, when, f"{a.id} (raised by the {src} retro)")
        end = retro_dates.get(_retro_ticket(a.closed_by)) if a.closed_by else None
        if end is not None:
            checked += 1
            if end < when:
                ev.append(f"{a.id} is closed by a retro dated {end}, before it was raised on {when}. Fix one of the dates.")
    entries = 0
    for tid, t in tickets.items():
        path = os.path.join(t.dir, "analysis.md")
        if os.path.exists(path):
            current, buf, seen = None, [], False
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines() + ["## 9999-12-31"]
            for line in lines:
                m = ENTRY_RE.match(line.strip())
                if not m:
                    buf.append(line)
                    continue
                if not seen:
                    undated("\n".join(buf), f"tickets/{tid}/analysis.md, text before the first dated entry", tid)
                seen = True
                if _date(m.group(1)) is None:
                    ev.append(f"tickets/{tid}/analysis.md: entry heading '## {m.group(1)}' is not a real date. Fix the date.")
                if current:
                    entries += 1
                    if opened[tid] and current < opened[tid]:
                        ev.append(f"tickets/{tid}/analysis.md entry {current} is before {tid} opened on {opened[tid]}.")
                    cites("\n".join(buf), current, f"tickets/{tid}/analysis.md entry", self_id=tid)
                current, buf = _date(m.group(1)), []
        rows = t.history()
        for d, _, note in rows:
            if _date(d):
                cites(note, _date(d), f"tickets/{tid}/ticket.md state history row", self_id=tid)
        dates = [d for d in (_date(r[0]) for r in rows) if d] + [d for d in (_date(t.closed),) if d]
        text = t.body.split("## State history")[0]
        if dates:
            cites(text, max(dates), f"tickets/{tid}/ticket.md, last dated", self_id=tid)
        else:
            undated(text, f"tickets/{tid}/ticket.md (no dated state history row or closed: date)", tid)
    if not retro_dates and not checked and not entries:
        return COULD_NOT_CHECK, ["no dated retros, action items, or analysis entries to compare."]
    if not ev and unjudged:
        return COULD_NOT_CHECK, unjudged
    return (FAIL if ev else PASS), ev or [
        f"{_n(checked, 'dated citation')} across {_n(len(retro_dates), 'retro')}, {_n(len(items or []), 'action item')} "
        f"and {_n(entries, 'analysis entry', 'analysis entries')}; none cites anything dated after it."]


CHECKS = (
    ("every ticket folder has an index row", check_index_rows),
    ("pattern tags and PATTERNS.md sections match", check_pattern_anchors),
    ("every drawing has an 'In words:' block", check_in_words),
    ("none of nine common credential shapes in tracked files", check_secrets),
    ("every index lesson and tag comes from a retro", check_lessons_have_retros),
    ("every action item is well formed and cites retros that exist", check_backlog),
    ("nothing cites a ticket or action item dated after it", check_timeline),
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
