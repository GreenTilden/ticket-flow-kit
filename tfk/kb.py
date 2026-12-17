"""`q kb`: build a static site from every Markdown file in the repo.

Output goes to site/ (git ignores it). The folder layout mirrors the source,
so relative links between documents still resolve. The front page is a
session-resume dashboard, not a list of pages:

  * the ticket touched most recently, from git history, with a freshness badge
  * every ticket's status, lesson, and pattern tags
  * a pattern reverse-index: pattern -> tickets
  * the open action items
  * one line per client

Every page carries a Content-Security-Policy that forbids scripts and any
request to another host. Writes only files whose content changed.

Files other than Markdown are copied only from an allowlist. Raster images
(.png, .jpg, .jpeg, .gif) are inert and copy from anywhere. An SVG can carry
script, so only the repo's own drawings in docs/img/ are copied; an SVG
anywhere else, such as a client file in a ticket's sources/, is skipped.
A symbolic link is never followed, so nothing outside the repo reaches site/.
"""

import datetime as dt
import os
import shutil
import subprocess
import time
from html import escape

from . import index as indexmod
from . import markdown
from . import retros as retromod
from .result import UsageError
from .tickets import load_all

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:"
SKIP = {".git", "site", "out", "__pycache__", "lab"}
RASTER = (".png", ".jpg", ".jpeg", ".gif")
SVG_DIRS = ("docs" + os.sep + "img",)
CSS = """
body{font:15px/1.5 Helvetica,Arial,sans-serif;margin:0;background:#fbfaf7;color:#222}
nav{padding:10px 28px;background:#fff;border-bottom:1px solid #ddd;font-size:13px}
main{padding:12px 28px 40px;max-width:1100px}
table{border-collapse:collapse;margin:8px 0;background:#fff}
th,td{text-align:left;padding:5px 9px;border-bottom:1px solid #eee;vertical-align:top}
th{font-size:12px;color:#555}
table.meta{font-size:13px;color:#555}
pre{background:#f1efe9;padding:10px;overflow-x:auto}code{background:#f1efe9;padding:0 3px}
img{max-width:100%}blockquote{border-left:3px solid #ccc;margin:0;padding-left:12px;color:#555}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px}
.fresh{background:#d8f0dc}.recent{background:#f6ecc8}.stale{background:#e4e4e4}.unknown{background:#f3d6d6}
.card{background:#fff;border:1px solid #ddd;border-radius:6px;padding:12px 16px;margin:14px 0}
.box{font-size:16px}
"""


def _page(title, body, depth):
    up = "../" * depth
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body>\n"
        f'<nav><a href="{up}index.html">Dashboard</a> · <a href="{up}tickets/INDEX.html">Index</a> · '
        f'<a href="{up}retros/PATTERNS.html">Patterns</a> · <a href="{up}retros/ACTION-ITEMS.html">Backlog</a> · '
        f'<a href="{up}GLOSSARY.html">Glossary</a> · <a href="{up}README.html">README</a></nav>\n'
        f"<main>\n{body}\n</main></body></html>\n"
    )


def _sources(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP)
        for name in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            if name.lower().endswith((".md", ".svg") + RASTER):
                yield rel


def copy_allowed(rel):
    """True for a file `q kb` may copy into site/ unchanged. See the module docstring."""
    low = rel.lower()
    if low.endswith(RASTER):
        return True
    return low.endswith(".svg") and os.path.dirname(rel) in SVG_DIRS


def _git(root, *args):
    try:
        res = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, check=True)
        return res.stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def last_touched(root, ids, now=None):
    """Return (ticket id, badge class, badge text), or (None, 'unknown', reason)."""
    if _git(root, "rev-parse", "--git-dir") is None:
        return None, "unknown", "could not tell: this folder is not a git repo"
    now = now or time.time()
    best, dirty = None, []
    for tid in ids:
        if _git(root, "status", "--porcelain", "--", f"tickets/{tid}"):
            tdir = os.path.join(root, "tickets", tid)
            newest = max(os.path.getmtime(os.path.join(d, f)) for d, _, fs in os.walk(tdir) for f in fs)
            dirty.append((newest, tid))
    if dirty:
        return max(dirty)[1], "fresh", "uncommitted changes right now"
    for tid in ids:
        out = _git(root, "log", "-1", "--format=%ct", "--", f"tickets/{tid}")
        if out and out.strip():
            ts = int(out.strip())
            if best is None or ts > best[1]:
                best = (tid, ts)
    if best is None:
        return None, "unknown", "could not tell: no ticket has a commit yet"
    days = int((now - best[1]) // 86400)
    when = dt.datetime.fromtimestamp(best[1]).strftime("%Y-%m-%d")
    if days < 1:
        return best[0], "fresh", f"committed today ({when})"
    cls = "recent" if days <= 7 else "stale"
    return best[0], cls, f"last commit {days} day{'s' if days != 1 else ''} ago ({when})"


def dashboard(root, now=None):
    items = load_all(root)
    by_id = {t.id: t for t in items}
    try:
        with open(os.path.join(root, "tickets", "INDEX.md"), encoding="utf-8") as fh:
            rows = indexmod.parse_index(fh.read())
    except FileNotFoundError:
        raise UsageError("tickets/INDEX.md is missing. Restore it from git, then run `q index`.") from None
    out = ["<h1>Where you left off</h1>"]
    tid, cls, text = last_touched(root, [t.id for t in items], now)
    out.append('<div class="card">')
    if tid:
        t = by_id[tid]
        out.append(f'<strong><a href="tickets/{escape(tid)}/ticket.html">{escape(tid)}</a>: {escape(t.title)}</strong> '
                   f'<span class="badge {cls}">{escape(text)}</span><br>status {escape(t.status)} · '
                   f'<a href="tickets/{escape(tid)}/analysis.html">analysis</a>')
    else:
        out.append(f'<span class="badge {cls}">{escape(text)}</span>')
    out.append("</div>")

    out.append("<h2>Tickets</h2><table><tr><th>Ticket</th><th>Title</th><th>Status</th>"
               "<th>What it taught us</th><th>Patterns</th></tr>")
    for r in rows:
        t = by_id.get(r["id"])
        title = t.title if t else "(no folder)"
        status = t.status if t else "?"
        lesson = markdown.inline(r["lesson"].replace("../retros/", "retros/"))
        tags = ", ".join(f'<a href="retros/PATTERNS.html#{escape(p)}">{escape(p)}</a>' for p in r["tags"])
        out.append(f'<tr><td><a href="tickets/{escape(r["id"])}/ticket.html">{escape(r["id"])}</a></td>'
                   f"<td>{escape(title)}</td><td>{escape(status)}</td><td>{lesson}</td><td>{tags}</td></tr>")
    out.append("</table>")

    rev = {}
    for r in rows:
        for p in r["tags"]:
            rev.setdefault(p, []).append(r["id"])
    out.append("<h2>Patterns</h2>")
    if rev:
        out.append("<ul>")
        for p, ids in sorted(rev.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            links = ", ".join(f'<a href="tickets/{escape(i)}/ticket.html">{escape(i)}</a>' for i in ids)
            out.append(f'<li><a href="retros/PATTERNS.html#{escape(p)}">{escape(p)}</a> ({len(ids)}): {links}</li>')
        out.append("</ul>")
    else:
        out.append("<p>No retro names a pattern yet.</p>")

    open_items = [a for a in retromod.action_items(root) if not a.done]
    out.append(f"<h2>Open backlog ({len(open_items)})</h2>")
    if open_items:
        out.append("<ul>")
        for a in open_items:
            out.append(f"<li><strong>{escape(a.id)}</strong> for {escape(', '.join(a.applies_to))}: "
                       f"{markdown.inline(a.text)}</li>")
        out.append("</ul>")
    else:
        out.append("<p>Nothing open.</p>")

    out.append("<h2>Clients</h2><ul>")
    for slug in indexmod.client_slugs(root):
        n_open = sum(1 for t in items if t.client == slug and t.is_open)
        n_all = sum(1 for t in items if t.client == slug)
        out.append(f'<li><a href="clients/{escape(slug)}.html">{escape(slug)}</a>: {n_all} tickets, {n_open} open</li>')
    out.append("</ul>")
    return _page("Dashboard", "\n".join(out), 0)


def build(root, dest=None, skipped=None):
    """Write the site. Return (written, unchanged) counts. Append skipped files to `skipped` if given."""
    dest = dest or os.path.join(root, "site")
    want = {}
    copies = []
    for rel in _sources(root):
        if os.path.islink(os.path.join(root, rel)):
            if skipped is not None:
                skipped.append(rel)
            continue
        if not rel.endswith(".md"):
            if copy_allowed(rel):
                copies.append(rel)
            elif skipped is not None:
                skipped.append(rel)
            continue
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            body, title = markdown.render(fh.read())
        depth = rel.count(os.sep)
        want[rel[:-3] + ".html"] = _page(title or rel, body, depth)
    want["index.html"] = dashboard(root)
    written = unchanged = 0
    for rel, content in sorted(want.items()):
        path = os.path.join(dest, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                if fh.read() == content:
                    unchanged += 1
                    continue
        except FileNotFoundError:
            pass
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        written += 1
    for rel in copies:
        os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
        shutil.copyfile(os.path.join(root, rel), os.path.join(dest, rel))
    return written, unchanged
