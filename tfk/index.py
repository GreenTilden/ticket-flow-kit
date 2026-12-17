"""Generate the read views: tickets/INDEX.md, the pattern table in
retros/PATTERNS.md, and the ticket table on each clients/<slug>.md page.

Each view keeps its hand-written prose. Only the part between
`<!-- q:begin NAME -->` and `<!-- q:end NAME -->` is generated.

Guardrails, enforced here rather than by discipline:
  * The lesson column holds a lesson only when retros/<id>.md exists.
    Otherwise it holds the literal text "no retro yet".
  * A pattern tag appears only when that ticket's retro names it.
  * PATTERNS.md counts are read back from the index's tag column, so the
    index is the single source of truth for which ticket has which pattern.
"""

import datetime as dt
import os
import re
import statistics

from . import retros as retromod
from .result import UsageError
from .tickets import load_all

NO_RETRO = "no retro yet"
BLOCK_RE = "<!-- q:begin {name} -->\n(.*?)<!-- q:end {name} -->"


def _cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def _replace_block(text, name, content, rel):
    pattern = re.compile(BLOCK_RE.format(name=re.escape(name)), re.S)
    if not pattern.search(text):
        raise UsageError(
            f"{rel} has no '<!-- q:begin {name} -->' ... '<!-- q:end {name} -->' markers. Add them where the table goes."
        )
    return pattern.sub(lambda _: f"<!-- q:begin {name} -->\n{content}<!-- q:end {name} -->", text, count=1)


def read_block(text, name):
    m = re.search(BLOCK_RE.format(name=re.escape(name)), text, re.S)
    return m.group(1) if m else None


# ---- tickets/INDEX.md ----------------------------------------------------

def index_table(root):
    rows = [
        "| Ticket | Title | Client | Status | Opened | Closed | What it taught us | Pattern(s) |",
        "|--------|-------|--------|--------|--------|--------|-------------------|------------|",
    ]
    for t in load_all(root):
        retro = retromod.load(root, t.id)
        if retro:
            lesson = f"[{_cell(retro.lesson)}](../retros/{t.id}.md)"
            tags = ", ".join(f"[{p}](../retros/PATTERNS.md#{p})" for p in retro.patterns)
        else:
            lesson, tags = NO_RETRO, ""
        rows.append(
            f"| [{t.id}]({t.id}/ticket.md) | {_cell(t.title)} | {_cell(t.client) or '-'} | {t.status} | {t.opened} "
            f"| {t.closed or '-'} | {lesson} | {tags} |"
        )
    return "\n".join(rows) + "\n"


INDEX_ROW_RE = re.compile(r"^\|\s*\[([A-Z][A-Z0-9]*-\d+)\]\([^)]*\)\s*\|")


def parse_index(text):
    """Return [{id, lesson, tags}] from the generated block of INDEX.md (or the whole text)."""
    block = read_block(text, "index")
    rows = []
    for line in (block if block is not None else text).splitlines():
        m = INDEX_ROW_RE.match(line)
        if not m:
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if len(cells) != 8:
            raise UsageError(f"tickets/INDEX.md row for {m.group(1)} has {len(cells)} columns, not 8. Run `q index`.")
        tags = re.findall(r"\[([a-z0-9-]+)\]\([^)]*PATTERNS\.md#[^)]*\)", cells[7])
        rows.append({"id": m.group(1), "lesson": cells[6], "tags": tags})
    return rows


# ---- retros/PATTERNS.md --------------------------------------------------

def patterns_table(index_rows):
    freq = {}
    for row in index_rows:
        for tag in row["tags"]:
            freq.setdefault(tag, []).append(row["id"])
    if not freq:
        return "No ticket's retro names a pattern yet.\n"
    out = ["| Pattern | Count | Tickets |", "|---------|-------|---------|"]
    for tag, ids in sorted(freq.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        links = ", ".join(f"[{i}](../tickets/{i}/ticket.md)" for i in ids)
        out.append(f"| [{tag}](#{tag}) | {len(ids)} | {links} |")
    return "\n".join(out) + "\n"


# ---- clients/<slug>.md ---------------------------------------------------

def _days(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def ticket_timing(t):
    """Return (cycle_days or None, due_text) from the ticket's state history and due date."""
    history = t.history()
    start = history[0][0] if history else t.opened
    done = None
    if t.status == "done":
        # The LAST done row counts: a reopened ticket is done when it closed for good.
        # A done ticket with no done row falls back to its closed: date.
        done = next((d for d, state, _ in reversed(history) if state == "done"), None) or t.closed or None
    cycle = _days(start, done) if done else None
    if t.status == "done" and done is None:
        due = "no close date"
    elif not t.due:
        due = "no due date"
    elif done is None:
        due = f"due {t.due}"
    else:
        late = _days(t.due, done)
        due = "on time" if late <= 0 else f"late by {late} day{'s' if late != 1 else ''}"
    return cycle, due


def client_tickets(root, slug):
    return [t for t in load_all(root) if t.client == slug]


def client_table(root, slug):
    items = client_tickets(root, slug)
    if not items:
        return "No tickets for this client yet.\n"
    out = ["| Ticket | Title | Status | Opened | Due | Closed | Cycle time | Due date |",
           "|--------|-------|--------|--------|-----|--------|------------|----------|"]
    cycles, on_time, closed = [], 0, 0
    for t in items:
        cycle, due = ticket_timing(t)
        if cycle is not None:
            cycles.append(cycle)
            closed += 1
            on_time += due == "on time"
        out.append(
            f"| [{t.id}](../tickets/{t.id}/ticket.md) | {_cell(t.title)} | {t.status} | {t.opened} "
            f"| {t.due or '-'} | {t.closed or '-'} | {f'{cycle} days' if cycle is not None else 'open'} | {due} |"
        )
    summary = f"\n{closed} closed, {len(items) - closed} open."
    if cycles:
        summary += (f" Median cycle time {statistics.median(cycles):g} days."
                    f" {on_time} of {closed} closed tickets met their due date.")
    return "\n".join(out) + "\n" + summary + "\n"


def client_slugs(root):
    d = os.path.join(root, "clients")
    if not os.path.isdir(d):
        return []
    return sorted(n[:-3] for n in os.listdir(d) if n.endswith(".md"))


# ---- write-if-changed ----------------------------------------------------

def plan(root):
    """Return {rel: (old_text, new_text)} for every generated view."""
    out = {}

    def update(rel, name, content):
        path = os.path.join(root, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                old = fh.read()
        except FileNotFoundError:
            raise UsageError(f"{rel} is missing. Restore it from git; q index fills only its marked table.") from None
        out[rel] = (old, _replace_block(old, name, content, rel))

    update("tickets/INDEX.md", "index", index_table(root))
    index_rows = parse_index(out["tickets/INDEX.md"][1])
    update("retros/PATTERNS.md", "frequency", patterns_table(index_rows))
    for slug in client_slugs(root):
        update(f"clients/{slug}.md", "tickets", client_table(root, slug))
    return out


def write(root, dry_run=False):
    changed = []
    for rel, (old, new) in sorted(plan(root).items()):
        if old != new:
            changed.append(rel)
            if not dry_run:
                with open(os.path.join(root, rel), "w", encoding="utf-8") as fh:
                    fh.write(new)
    return changed
