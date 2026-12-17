"""Tickets as folders: tickets/<ID>/ holds one ticket.

    tickets/TKT-104/ticket.md     what was asked, the work, and a state history table
    tickets/TKT-104/analysis.md   the reasoning trail, dated entries
    tickets/TKT-104/sources/      artifacts and scripts for this ticket

ticket.md has frontmatter and these sections: Problem, What I found,
What I changed, How I verified, State history. A ticket is open until its
status is `done`.
"""

import datetime as dt
import os
import re
from dataclasses import dataclass, field

from . import frontmatter
from .result import UsageError

ID_RE = re.compile(r"^[A-Z][A-Z0-9]*-[0-9]+$")
SECTIONS = ("Problem", "What I found", "What I changed", "How I verified")
STATUSES = ("open", "in-progress", "waiting", "done")
KEY_ORDER = ("id", "title", "client", "opened", "due", "status", "closed", "integration", "link", "observed")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
HISTORY_ROW_RE = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$")


@dataclass
class Ticket:
    id: str
    title: str
    opened: str
    status: str
    path: str
    meta: dict
    body: str
    closed: str = ""
    due: str = ""
    client: str = ""
    integration: str = ""
    observed: list = field(default_factory=list)

    @property
    def is_open(self):
        return self.status != "done"

    @property
    def src(self):
        return f"tickets/{self.id}/ticket.md"

    @property
    def dir(self):
        return os.path.dirname(self.path)

    def sections(self):
        return split_sections(self.body)

    def history(self):
        """Rows of the State history table as (date, state, note)."""
        rows = []
        for line in self.sections().get("State history", "").splitlines():
            m = HISTORY_ROW_RE.match(line.strip())
            if m:
                rows.append(m.groups())
        return rows


def split_sections(body):
    """Return {heading: text} for every '## heading' in the body."""
    out, current, buf = {}, None, []
    for line in body.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                out[current] = "\n".join(buf).strip()
            current, buf = m.group(1), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        out[current] = "\n".join(buf).strip()
    return out


UNCLOSED_COMMENT_RE = re.compile(r"<!--.*\Z", re.S)


def section_has_content(text):
    """A section counts as written when something is left after removing comments.
    An unclosed '<!--' hides the rest of the section in a rendered page, so it counts as a comment."""
    return bool(UNCLOSED_COMMENT_RE.sub("", COMMENT_RE.sub("", text or "")).strip())


def _check_date(value, key, source):
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        raise UsageError(f"{source}: '{key}: {value}' is not a YYYY-MM-DD date. Fix the date.") from None


def load(path):
    src = "/".join(path.replace(os.sep, "/").split("/")[-3:])
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except UnicodeDecodeError:
        raise UsageError(f"{src} is not UTF-8 text. Save it as UTF-8.") from None
    try:
        meta, body = frontmatter.parse(text, source=src)
    except frontmatter.FrontmatterError as exc:
        raise UsageError(str(exc)) from None
    for key in ("id", "title", "opened", "status"):
        if not isinstance(meta.get(key), str) or not meta.get(key):
            raise UsageError(f"{src}: the frontmatter has no '{key}:' value. Add one.")
    if meta["status"] not in STATUSES:
        raise UsageError(f"{src}: status '{meta['status']}' is not one of {', '.join(STATUSES)}. Pick one.")
    for key in ("opened", "due", "closed"):
        if meta.get(key):
            _check_date(meta[key], key, src)
    folder = os.path.basename(os.path.dirname(path))
    if folder != meta["id"]:
        raise UsageError(f"{src}: the folder says {folder} but the id says {meta['id']}. Make them match.")
    observed = meta.get("observed", [])
    if isinstance(observed, str):
        observed = [observed]
    return Ticket(
        id=meta["id"], title=meta["title"], opened=meta["opened"], status=meta["status"],
        path=path, meta=meta, body=body, closed=meta.get("closed", "") or "", due=meta.get("due", "") or "",
        client=meta.get("client", "") or "", integration=meta.get("integration", "") or "",
        observed=list(observed),
    )


def id_key(ticket_id):
    prefix, _, num = ticket_id.rpartition("-")
    return (prefix, int(num) if num.isdigit() else 0)


def ticket_dirs(root):
    d = os.path.join(root, "tickets")
    if not os.path.isdir(d):
        return []
    return sorted((n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))), key=id_key)


def load_all(root):
    out = []
    for name in ticket_dirs(root):
        path = os.path.join(root, "tickets", name, "ticket.md")
        if not os.path.exists(path):
            raise UsageError(f"tickets/{name}/ has no ticket.md. Add one or remove the folder.")
        out.append(load(path))
    return out


def find(root, ticket_id):
    path = os.path.join(root, "tickets", ticket_id, "ticket.md")
    if not os.path.exists(path):
        raise UsageError(f"no ticket {ticket_id} in tickets/. Run `q list` to see the ids.")
    return load(path)


TEMPLATE_BODY = """
## Problem

<!-- What the client asked for, in their words. -->

## What I found

<!-- Root cause, with the evidence that points to it. The full trail goes in analysis.md. -->

## What I changed

<!-- The change, and where it lives. -->

## How I verified

<!-- The check you ran and what it showed. `q close` refuses while this is empty. -->

## State history

| Date | State | Note |
|------|-------|------|
| {opened} | open | created with q new |
"""

ANALYSIS_TEMPLATE = """# {id} analysis

Dated entries, newest last. Write what you tried, what it showed, and what you ruled out.

## {opened}

- Opened. Nothing tried yet.
"""


def new(root, ticket_id, title, today=None, client=""):
    if not ID_RE.match(ticket_id):
        raise UsageError(f"'{ticket_id}' is not an id like TKT-109. Use capital letters, a dash, then digits.")
    if not title.strip():
        raise UsageError("the title is empty. Give a short title in quotes.")
    tdir = os.path.join(root, "tickets", ticket_id)
    if os.path.exists(tdir):
        raise UsageError(f"tickets/{ticket_id}/ already exists. Pick a new id.")
    opened = (today or dt.date.today()).isoformat()
    meta = {"id": ticket_id, "title": title.strip(), "opened": opened, "status": "open"}
    if client:
        meta["client"] = client
    os.makedirs(os.path.join(tdir, "sources"))
    with open(os.path.join(tdir, "sources", ".keep"), "w", encoding="utf-8") as fh:
        fh.write("Artifacts and scripts for this ticket go here.\n")
    path = os.path.join(tdir, "ticket.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(frontmatter.dump(meta, KEY_ORDER) + TEMPLATE_BODY.format(opened=opened))
    with open(os.path.join(tdir, "analysis.md"), "w", encoding="utf-8") as fh:
        fh.write(ANALYSIS_TEMPLATE.format(id=ticket_id, opened=opened))
    return path


class CloseRefused(Exception):
    """`q close` would not close the ticket. The message says why and what to do."""


def close(root, ticket_id, today=None):
    ticket = find(root, ticket_id)
    if not ticket.is_open:
        raise CloseRefused(f"{ticket_id} is already done. Nothing to close.")
    verified = ticket.sections().get("How I verified")
    if verified is None:
        raise CloseRefused(
            f"{ticket_id} has no '## How I verified' section. Add it, write the check you ran, then close."
        )
    if not section_has_content(verified):
        raise CloseRefused(
            f"{ticket_id}: 'How I verified' is empty. Write the check you ran and what it showed, then close."
        )
    day = (today or dt.date.today()).isoformat()
    meta = dict(ticket.meta)
    meta["status"] = "done"
    meta["closed"] = day
    body = _append_history(ticket.body, f"| {day} | done | closed with q close |")
    with open(ticket.path, "w", encoding="utf-8") as fh:
        fh.write(frontmatter.dump(meta, KEY_ORDER) + body)
    return ticket.path


def _append_history(body, row):
    lines = body.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if re.match(r"^##\s+State history\s*$", l))
    except StopIteration:
        return body.rstrip("\n") + "\n\n## State history\n\n| Date | State | Note |\n|------|-------|------|\n" + row + "\n"
    last = start
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            break
        if lines[i].lstrip().startswith("|"):
            last = i
    if last == start:
        lines[start + 1:start + 1] = ["", "| Date | State | Note |", "|------|-------|------|", row]
    else:
        lines.insert(last + 1, row)
    return "\n".join(lines) + "\n"
