"""Publish a static, self-contained viewer of every ticket that has an integration.

Output:
  lab/index.html         one page: a list, plus a section per ticket at #<id>
  lab/data/<id>.json     the ticket's fields and its flow, for anyone who wants raw data

The page has no scripts and fetches nothing: a Content-Security-Policy meta
tag forbids it, and deep links work through the CSS :target selector.
Every string from a ticket or artifact is HTML-escaped. A link becomes an
anchor only when its scheme is http or https.

Writes only files whose content changed, so a second run is a no-op.
"""

import json
import os
from html import escape
from urllib.parse import urlsplit

from . import flows as flowmod
from .render import svg
from .tickets import COMMENT_RE, SECTIONS, load_all

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"

CSS = """
body{font:15px/1.45 Helvetica,Arial,sans-serif;margin:0;background:#fbfaf7;color:#222}
header{padding:18px 28px;border-bottom:1px solid #ddd;background:#fff}
header h1{margin:0;font-size:20px}header p{margin:4px 0 0;color:#666}
main{padding:18px 28px;max-width:1100px}
table{border-collapse:collapse;width:100%;background:#fff}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #eee;vertical-align:top}
th{font-size:12px;text-transform:uppercase;color:#666;letter-spacing:.5px}
.ticket{display:none;margin-top:24px;padding:16px 20px;background:#fff;border:1px solid #ddd;border-radius:6px}
.ticket:target{display:block}
.ticket h2{margin:0 0 4px;font-size:18px}.meta{color:#666;font-size:13px;margin-bottom:10px}
.sec h3{font-size:14px;margin:14px 0 4px}.sec div{white-space:pre-wrap}
.empty{color:#a33;font-style:italic}
.flow{overflow-x:auto;margin-top:12px;border-top:1px solid #eee;padding-top:12px}
.status{font-size:12px;padding:1px 6px;border-radius:3px;background:#e8eef5}
.status.done{background:#e3f1e6}
"""


def safe_href(url):
    """Return url if it is an absolute http(s) URL, else None."""
    if "\\" in (url or "").strip():
        return None
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return None
    if parts.scheme.lower() in ("http", "https") and parts.netloc:
        return url.strip()
    return None


def _link_html(url):
    href = safe_href(url)
    if href:
        return f'<a href="{escape(href, quote=True)}" rel="noopener noreferrer">{escape(href)}</a>'
    return f"{escape(url)} <em>(not linked: only http and https links are allowed)</em>"


def build(root):
    """Return {relative path: content} for every file the lab should contain."""
    tickets = [t for t in load_all(root) if t.integration]
    files, rows, sections = {}, [], []
    for t in tickets:
        flow = flowmod.load(os.path.join(root, t.integration), display=t.integration)
        tid = escape(t.id, quote=True)
        rows.append(
            f'<tr><td><a href="#{tid}">{escape(t.id)}</a></td><td>{escape(t.title)}</td>'
            f'<td><span class="status {escape(t.status, quote=True)}">{escape(t.status)}</span></td>'
            f"<td>{escape(flow.title)}</td><td>{len(flow.steps)}</td></tr>"
        )
        secs = t.sections()
        parts = [
            f'<section class="ticket" id="{tid}">',
            f"<h2>{escape(t.id)}: {escape(t.title)}</h2>",
            f'<div class="meta">opened {escape(t.opened)}'
            + (f" · closed {escape(t.closed)}" if t.closed else "")
            + f" · {escape(t.status)} · flow {escape(t.integration)}"
            + f' · <a href="data/{tid}.json">raw data</a></div>',
        ]
        if t.meta.get("link"):
            parts.append(f'<div class="meta">client tracker: {_link_html(t.meta["link"])}</div>')
        for name in SECTIONS:
            text = COMMENT_RE.sub("", secs.get(name, "")).strip()
            body = escape(text) if text else '<span class="empty">(empty)</span>'
            parts.append(f'<div class="sec"><h3>{escape(name)}</h3><div>{body}</div></div>')
        parts.append(f'<div class="flow">{_strip_xml_decl(svg(flow, id_prefix=f"{t.id}-"))}</div>')
        parts.append('<p><a href="#">back to the list</a></p></section>')
        sections.append("\n".join(parts))
        files[f"lab/data/{t.id}.json"] = json.dumps({
            "id": t.id, "title": t.title, "status": t.status, "opened": t.opened, "closed": t.closed,
            "integration": t.integration,
            "sections": {name: COMMENT_RE.sub("", secs.get(name, "")).strip() for name in SECTIONS},
            "flow": {
                "name": flow.name, "title": flow.title,
                "steps": [{"id": s.id, "action": s.action, "label": s.label, "on_error": s.policy_text,
                           "next": [to for to, _ in s.next]} for s in flow.steps],
            },
        }, indent=1, sort_keys=True) + "\n"

    table = (
        "<table><thead><tr><th>Ticket</th><th>Title</th><th>Status</th><th>Flow</th><th>Steps</th>"
        "</tr></thead><tbody>\n" + "\n".join(rows) + "\n</tbody></table>"
        if rows else "<p>No ticket has an integration yet.</p>"
    )
    files["lab/index.html"] = (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Ticket flow lab</title>\n<style>" + CSS + "</style></head><body>\n"
        "<header><h1>Ticket flow lab</h1><p>Every ticket that touches an integration flow. "
        "Pick one to see its notes and its flow. Each ticket has its own link.</p></header>\n<main>\n"
        + table + "\n" + "\n".join(sections) + "\n</main></body></html>\n"
    )
    return files


def _strip_xml_decl(doc):
    return doc if not doc.startswith("<?xml") else doc.split("?>", 1)[1]


def plan(root):
    """Compare what build() wants with what is on disk. Return a list of (action, path)."""
    want = build(root)
    actions = []
    for rel, content in sorted(want.items()):
        path = os.path.join(root, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                current = fh.read()
        except FileNotFoundError:
            actions.append(("create", rel))
            continue
        if current != content:
            actions.append(("update", rel))
    data_dir = os.path.join(root, "lab", "data")
    if os.path.isdir(data_dir):
        for name in sorted(os.listdir(data_dir)):
            rel = f"lab/data/{name}"
            if name.endswith(".json") and rel not in want:
                actions.append(("delete", rel))
    return want, actions


def publish(root, dry_run=False):
    want, actions = plan(root)
    if dry_run:
        return actions
    for action, rel in actions:
        path = os.path.join(root, rel)
        if action == "delete":
            os.remove(path)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(want[rel])
    return actions
