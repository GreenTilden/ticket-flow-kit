"""A small Markdown-subset renderer. Stdlib only.

Handles: frontmatter (shown as a small table), headings with ids, paragraphs,
flat bullet and numbered lists (with [ ] and [x] boxes), tables, fenced code,
block quotes, inline code, **bold**, *emphasis*, links, and images.

Safety rules:
  * Every piece of source text is HTML-escaped. Raw HTML in the source is
    shown as text, never passed through. HTML comments are dropped.
  * A link becomes an anchor only for http, https, or a relative path.
    Relative links to .md files are rewritten to .html.
  * An image renders only from a relative path, so a page never fetches
    anything from another host.
"""

import re
from html import escape
from urllib.parse import urlsplit

from . import frontmatter

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
# A URL may hold one level of balanced parentheses, as in .../Widget_(tool).
URL = r"(?:[^()\s]|\([^()\s]*\))+"
INLINE_RE = re.compile(
    r"(?P<code>`[^`]+`)"
    rf"|(?P<img>!\[(?P<alt>[^\]]*)\]\((?P<src>{URL})\))"
    rf"|(?P<link>\[(?P<text>[^\]]+)\]\((?P<href>{URL})\))"
    r"|(?P<bold>\*\*(?P<btext>[^*]+)\*\*)"
    r"|(?P<em>(?<![\w*])\*(?P<etext>[^*\s][^*]*)\*(?![\w*]))"
)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _unsafe_chars(url):
    """Browsers read a backslash as a slash, so '/\\host' and '\\\\host' reach another host.
    Control characters and spaces can hide a scheme. Refuse all of them."""
    return "\\" in url or any(ord(c) < 33 or ord(c) == 127 for c in url)


def _rewrite(url):
    """Return a safe href, or None. Relative .md links become .html."""
    if _unsafe_chars(url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme:
        return url if parts.scheme.lower() in ("http", "https") and parts.netloc else None
    if url.startswith("//") or parts.netloc:
        return None
    path = parts.path
    if path.endswith(".md"):
        path = path[:-3] + ".html"
    return path + (f"#{parts.fragment}" if parts.fragment else "")


def _is_relative(url):
    if _unsafe_chars(url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return not parts.scheme and not parts.netloc and not url.startswith("//")


def inline(text):
    out, pos = [], 0
    for m in INLINE_RE.finditer(text):
        out.append(escape(text[pos:m.start()]))
        pos = m.end()
        if m.group("code"):
            out.append(f"<code>{escape(m.group('code')[1:-1])}</code>")
        elif m.group("img"):
            src = m.group("src")
            if _is_relative(src):
                out.append(f'<img src="{escape(src, quote=True)}" alt="{escape(m.group("alt"), quote=True)}">')
            else:
                out.append(f"[image not loaded: {escape(m.group('alt'))}]")
        elif m.group("link"):
            href = _rewrite(m.group("href"))
            label = escape(m.group("text"))
            out.append(f'<a href="{escape(href, quote=True)}">{label}</a>' if href else label)
        elif m.group("bold"):
            out.append(f"<strong>{escape(m.group('btext'))}</strong>")
        else:
            out.append(f"<em>{escape(m.group('etext'))}</em>")
    out.append(escape(text[pos:]))
    return "".join(out)


def _row_cells(line):
    cells = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip().replace("\\|", "|") for c in cells[1:-1]]


def _strip_comments(text):
    """Drop HTML comments outside fenced code. Inside a fence, a comment is content and is shown."""
    out, prose, fence = [], [], False
    for line in text.splitlines(keepends=True):
        if line.strip().startswith("```"):
            if not fence:
                out.append(COMMENT_RE.sub("", "".join(prose)))
                prose = []
            fence = not fence
            out.append(line)
        elif fence:
            out.append(line)
        else:
            prose.append(line)
    out.append(COMMENT_RE.sub("", "".join(prose)))
    return "".join(out)


def render(text):
    """Return (html_body, title). Title is the first heading, if any."""
    meta = None
    if text.startswith("---\n"):
        try:
            meta, text = frontmatter.parse(text)
        except frontmatter.FrontmatterError:
            meta = None
    text = _strip_comments(text)
    lines = text.splitlines()
    out, title, i = [], None, 0
    if meta:
        out.append('<table class="meta">')
        for k, v in meta.items():
            v = ", ".join(v) if isinstance(v, list) else v
            out.append(f"<tr><th>{escape(k)}</th><td>{inline(v)}</td></tr>")
        out.append("</table>")
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            buf, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            out.append(f"<pre><code>{escape(chr(10).join(buf))}</code></pre>")
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            level, htext = len(m.group(1)), m.group(2).strip()
            title = title or htext
            out.append(f'<h{level} id="{slug(htext)}">{inline(htext)}</h{level}>')
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            head = _row_cells(stripped)
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in _row_cells(lines[i])) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue
        if re.match(r"^([-*]|\d+\.)\s+", stripped):
            ordered = bool(re.match(r"^\d+\.", stripped))
            tag = "ol" if ordered else "ul"
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                item = re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i])
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip() \
                        and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                    item += " " + lines[i].strip()
                    i += 1
                box = re.match(r"^\[( |x)\]\s+", item)
                if box:
                    mark = "☑" if box.group(1) == "x" else "☐"
                    item = f'<span class="box">{mark}</span> ' + inline(item[box.end():])
                else:
                    item = inline(item)
                items.append(f"<li>{item}</li>")
            out.append(f"<{tag}>" + "".join(items) + f"</{tag}>")
            continue
        if stripped.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(f"<blockquote>{inline(' '.join(buf))}</blockquote>")
            continue
        # The first line always joins the paragraph. Without this, a line that only
        # looks like a block start (a '|' row with no separator under it) is taken by
        # no branch, and the loop never advances.
        buf = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
                r"^(#{1,6}\s|```|\||>|([-*]|\d+\.)\s)", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(buf))}</p>")
    return "\n".join(out), title
