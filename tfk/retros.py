"""Retros and the action-item backlog.

A retro is retros/<ticket id>.md. Its frontmatter carries the two facts the
index reads: `lesson` (one line) and `patterns` (the pattern names this
retro claims). The body follows retros/TEMPLATE.md.

retros/ACTION-ITEMS.md is append-only. One line per item:

  - [ ] **AI-03** · for: TKT-108 · raised by: [TKT-104 retro](TKT-104.md) · text
  - [x] **AI-01** · for: any · raised by: [TKT-101 retro](TKT-101.md) · closed by: [TKT-102 retro](TKT-102.md) · text

A checked item must cite the retro that closed it. Nothing is deleted.
"""

import datetime as dt
import os
import re
from dataclasses import dataclass

from . import frontmatter
from .result import UsageError
from .tickets import find

PATTERN_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ITEM_RE = re.compile(
    r"^- \[( |x)\] \*\*(AI-\d+)\*\* · for: ([^·]+?) · raised by: \[[^\]]*\]\(([^)\s]+)\)"
    r"(?: · closed by: \[[^\]]*\]\(([^)\s]+)\))? · (.+)$"
)


@dataclass
class Retro:
    ticket: str
    date: str
    lesson: str
    patterns: list
    path: str


def retro_path(root, ticket_id):
    return os.path.join(root, "retros", f"{ticket_id}.md")


def load(root, ticket_id):
    """Return the ticket's Retro, or None when retros/<id>.md does not exist."""
    path = retro_path(root, ticket_id)
    if not os.path.exists(path):
        return None
    src = f"retros/{ticket_id}.md"
    with open(path, encoding="utf-8") as fh:
        try:
            meta, _ = frontmatter.parse(fh.read(), source=src)
        except frontmatter.FrontmatterError as exc:
            raise UsageError(str(exc)) from None
    if meta.get("ticket") != ticket_id:
        raise UsageError(f"{src}: 'ticket:' says {meta.get('ticket')!r}, not {ticket_id}. Make them match.")
    lesson = meta.get("lesson")
    if not isinstance(lesson, str) or not lesson.strip() or "|" in lesson:
        raise UsageError(f"{src}: 'lesson:' must be one line of text with no '|'. Write the lesson.")
    patterns = meta.get("patterns", [])
    if isinstance(patterns, str):
        patterns = [patterns]
    for p in patterns:
        if not PATTERN_RE.match(p):
            raise UsageError(f"{src}: pattern {p!r} is not a lowercase-dash name like retry-without-idempotency.")
    return Retro(ticket=ticket_id, date=str(meta.get("date", "")), lesson=lesson.strip(),
                 patterns=list(patterns), path=path)


def scaffold(root, ticket_id, today=None):
    """Create retros/<id>.md from retros/TEMPLATE.md. Return the path."""
    ticket = find(root, ticket_id)
    if ticket.is_open:
        raise UsageError(f"{ticket_id} is still {ticket.status}. Close it with `q close {ticket_id}` first.")
    dest = retro_path(root, ticket_id)
    if os.path.exists(dest):
        raise UsageError(f"retros/{ticket_id}.md already exists. Edit it instead.")
    template = os.path.join(root, "retros", "TEMPLATE.md")
    try:
        with open(template, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        raise UsageError("retros/TEMPLATE.md is missing. Restore it from git.") from None
    text = (text.replace("{{ticket}}", ticket_id)
                .replace("{{title}}", ticket.title)
                .replace("{{date}}", (today or dt.date.today()).isoformat()))
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write(text)
    return dest


@dataclass
class ActionItem:
    id: str
    done: bool
    applies_to: list
    raised_by: str
    closed_by: str
    text: str
    line: int


def parse_action_items(root):
    """Return (items, problems) without raising on a bad line. None when the file is missing.

    problems is a list of (line number, message). `q audit` reports them; action_items() raises on the first.
    """
    path = os.path.join(root, "retros", "ACTION-ITEMS.md")
    if not os.path.exists(path):
        return None, []
    items, problems = [], []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line.startswith("- ["):
                continue
            m = ITEM_RE.match(line)
            if not m:
                problems.append((n, f"retros/ACTION-ITEMS.md line {n} does not match the item format shown at the "
                                    "top of the file. Fix the line."))
                continue
            box, aid, applies, raised, closed, text = m.groups()
            if box == "x" and not closed:
                problems.append((n, f"retros/ACTION-ITEMS.md line {n}: {aid} is checked off without 'closed by:'. "
                                    "Cite the retro that closed it."))
            items.append(ActionItem(id=aid, done=box == "x", applies_to=[a.strip() for a in applies.split(",")],
                                    raised_by=raised, closed_by=closed or "", text=text.strip(), line=n))
    return items, problems


def action_items(root):
    items, problems = parse_action_items(root)
    if problems:
        raise UsageError(problems[0][1])
    return items or []
