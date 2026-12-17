"""A small, strict parser for the frontmatter at the top of a ticket file.

It reads a YAML-like subset, not YAML:

    ---
    id: T-104
    title: Order sync writes some orders twice
    observed:
      - order-sync/write_order retries 3
    ---

Supported: `key: value` scalars, optional matching quotes around a value,
`key:` followed by `  - item` list lines, blank lines, and `#` comment lines.
Anything else is an error with a line number, so a typo never parses into
a silently wrong value.
"""

import re

KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:\s+(.*))?$")
ITEM_RE = re.compile(r"^\s+-\s+(.*)$")


class FrontmatterError(ValueError):
    pass


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse(text, source="<text>"):
    """Split a ticket file into (meta, body). Raise FrontmatterError on bad input."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise FrontmatterError(
            f"{source}: line 1 is not '---'. Start the file with a '---' line, then the frontmatter."
        )
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise FrontmatterError(
            f"{source}: the frontmatter has no closing '---'. Add a '---' line after the last key."
        ) from None

    meta = {}
    current_list = None
    for n in range(1, end):
        raw = lines[n]
        lineno = n + 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        item = ITEM_RE.match(raw)
        if item:
            if current_list is None:
                raise FrontmatterError(
                    f"{source}: line {lineno} is a list item with no 'key:' line above it. "
                    "Put the items under a 'key:' line with no value."
                )
            meta[current_list].append(_unquote(item.group(1)))
            continue
        m = KEY_RE.match(raw)
        if not m:
            raise FrontmatterError(
                f"{source}: line {lineno} is not 'key: value' or '  - item': {raw.strip()!r}"
            )
        key, value = m.group(1), m.group(2)
        if key in meta:
            raise FrontmatterError(f"{source}: line {lineno} repeats the key '{key}'. Keep one.")
        if value is None or value.strip() == "":
            meta[key] = []
            current_list = key
        else:
            meta[key] = _unquote(value)
            current_list = None

    body = "\n".join(lines[end + 1:])
    if text.endswith("\n"):
        body += "\n"
    return meta, body


def _needs_quotes(value):
    return value != value.strip() or value.startswith(("'", '"', "-", "#")) or value == ""


def dump(meta, order=()):
    """Write meta back as frontmatter. Keys in `order` come first, the rest sorted."""
    keys = [k for k in order if k in meta] + sorted(k for k in meta if k not in order)
    out = ["---"]
    for key in keys:
        value = meta[key]
        if isinstance(value, list):
            out.append(f"{key}:")
            out.extend(f"  - {item}" for item in value)
        else:
            value = str(value)
            if "\n" in value:
                raise FrontmatterError(f"the value of '{key}' has a line break. Keep it on one line.")
            out.append(f'{key}: "{value}"' if _needs_quotes(value) else f"{key}: {value}")
    out.append("---")
    return "\n".join(out) + "\n"
