"""Draw a flow: a terminal text view and a self-contained SVG.

The SVG uses a hand-rolled layered layout: each step sits on the row of its
longest distance from the start, rows are centred, and links are curves.
No scripts, no fonts or images fetched from anywhere.
"""

from html import escape

from .flows import layers

ACTION_COLOR = {
    "trigger": "#3b6ea5", "fetch": "#2f7d6d", "transform": "#6b5ca5",
    "branch": "#a5713b", "write": "#a53b5c", "notify": "#5c6b7a",
}
POLICY_STYLE = {
    # fill of the policy band, border dash pattern
    "retry": ("#f3d27a", ""),
    "skip": ("#d9dde2", "6 4"),
    "halt": ("#e8a0a0", ""),
}
NODE_W, NODE_H, H_GAP, V_GAP, MARGIN, TOP = 220, 70, 36, 54, 24, 64


def _clip(text, n):
    return text if len(text) <= n else text[: n - 1] + "…"


def text(flow):
    """A readable terminal rendering, one row per step, grouped by layer."""
    rows = [f"{flow.title}  ({flow.path}, {len(flow.steps)} steps)", ""]
    width_id = max(len(s.id) for s in flow.steps)
    for n, layer in enumerate(layers(flow), 1):
        for sid in layer:
            s = flow.step(sid)
            rows.append(f"{n:>2}  {s.action:<9}  {s.id:<{width_id}}  {_clip(s.label, 34):<34}  on error: {s.policy_text}")
            for to, when in s.next:
                rows.append(f"{'':>4}{'':<9}   -> {to}" + (f"  [{when}]" if when else ""))
    return "\n".join(rows) + "\n"


def svg(flow, id_prefix=""):
    """Return the flow as a standalone SVG document (a string).

    id_prefix keeps the arrow marker id unique when several SVGs share one page.
    """
    marker = escape(f"{id_prefix}arrow", quote=True)
    grid = layers(flow)
    row_of = {sid: r for r, row in enumerate(grid) for sid in row}
    # A link that skips a row goes around the right side, so it never crosses a box.
    long_links = [(s.id, to) for s in flow.steps for to, _ in s.next if row_of[to] - row_of[s.id] > 1]
    widest = max(len(row) for row in grid)
    content_w = widest * NODE_W + (widest - 1) * H_GAP
    side = 70 if long_links else 0
    width = max(content_w + 2 * MARGIN + 2 * side, 520)
    legend_y = TOP + len(grid) * NODE_H + (len(grid) - 1) * V_GAP + 30
    height = legend_y + 40
    pos = {}
    for r, row in enumerate(grid):
        row_w = len(row) * NODE_W + (len(row) - 1) * H_GAP
        x0 = (width - row_w) / 2
        for c, sid in enumerate(row):
            pos[sid] = (x0 + c * (NODE_W + H_GAP), TOP + r * (NODE_H + V_GAP))
    lane_x = (width + content_w) / 2 + side / 2

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="Helvetica, Arial, sans-serif" role="img" '
        f'aria-label="{escape(flow.title)} flow">',
        f"<defs><marker id=\"{marker}\" viewBox=\"0 0 10 10\" refX=\"9\" refY=\"5\" markerWidth=\"7\" "
        "markerHeight=\"7\" orient=\"auto-start-reverse\"><path d=\"M0,0 L10,5 L0,10 z\" fill=\"#55606b\"/></marker></defs>",
        f'<rect width="100%" height="100%" fill="#fbfaf7"/>',
        f'<text x="{MARGIN}" y="30" font-size="18" font-weight="bold" fill="#222">{escape(flow.title)}</text>',
        f'<text x="{MARGIN}" y="48" font-size="12" fill="#666">{escape(flow.path)} · '
        f'{len(flow.steps)} steps</text>',
    ]
    # links first, so boxes sit on top of them
    for s in flow.steps:
        x1, y1 = pos[s.id]
        for to, when in s.next:
            x2, y2 = pos[to]
            sx, sy = x1 + NODE_W / 2, y1 + NODE_H
            ex, ey = x2 + NODE_W / 2, y2
            mid = (sy + ey) / 2
            if row_of[to] - row_of[s.id] > 1:
                d = (f"M{sx:.0f},{sy:.0f} C{sx:.0f},{sy + 24:.0f} {lane_x:.0f},{sy + 4:.0f} {lane_x:.0f},{sy + 40:.0f} "
                     f"L{lane_x:.0f},{ey - 40:.0f} C{lane_x:.0f},{ey - 4:.0f} {ex:.0f},{ey - 24:.0f} {ex:.0f},{ey - 2:.0f}")
                lx, ly, anchor = lane_x + 6, mid, "start"
            else:
                d = f"M{sx:.0f},{sy:.0f} C{sx:.0f},{mid:.0f} {ex:.0f},{mid:.0f} {ex:.0f},{ey - 2:.0f}"
                lx, ly, anchor = (sx + ex) / 2, mid, "middle"
            out.append(
                f'<path d="{d}" fill="none" stroke="#55606b" stroke-width="1.5" marker-end="url(#{marker})"/>'
            )
            if when:
                out.append(
                    f'<text x="{lx:.0f}" y="{ly:.0f}" font-size="11" fill="#7a4a12" text-anchor="{anchor}" '
                    f'paint-order="stroke" stroke="#fbfaf7" stroke-width="4">{escape(_clip(when, 30))}</text>'
                )
    for s in flow.steps:
        x, y = pos[s.id]
        band, dash = POLICY_STYLE[s.policy]
        color = ACTION_COLOR[s.action]
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<g><title>{escape(s.id)}: {escape(s.label)} (on error: {escape(s.policy_text)})</title>')
        out.append(
            f'<rect x="{x:.0f}" y="{y:.0f}" width="{NODE_W}" height="{NODE_H}" rx="6" fill="#ffffff" '
            f'stroke="{color}" stroke-width="2"{dash_attr}/>'
        )
        out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="6" height="{NODE_H}" rx="2" fill="{color}"/>')
        out.append(
            f'<text x="{x + 14:.0f}" y="{y + 17:.0f}" font-size="10" font-weight="bold" fill="{color}" '
            f'letter-spacing="1">{escape(s.action.upper())}</text>'
        )
        out.append(
            f'<text x="{x + NODE_W - 8:.0f}" y="{y + 17:.0f}" font-size="10" fill="#888" '
            f'text-anchor="end">{escape(_clip(s.id, 22))}</text>'
        )
        out.append(
            f'<text x="{x + 14:.0f}" y="{y + 37:.0f}" font-size="13" fill="#222">{escape(_clip(s.label, 28))}</text>'
        )
        out.append(
            f'<rect x="{x + 14:.0f}" y="{y + 46:.0f}" width="{NODE_W - 28}" height="16" rx="3" fill="{band}"/>'
        )
        out.append(
            f'<text x="{x + 20:.0f}" y="{y + 58:.0f}" font-size="11" fill="#333">on error: '
            f'{escape(s.policy_text)}</text>'
        )
        out.append("</g>")
    lx = MARGIN
    out.append(f'<text x="{lx}" y="{legend_y:.0f}" font-size="11" fill="#666">error policy:</text>')
    lx += 82
    for name, (band, _) in POLICY_STYLE.items():
        out.append(f'<rect x="{lx}" y="{legend_y - 11:.0f}" width="14" height="14" rx="3" fill="{band}"/>')
        out.append(f'<text x="{lx + 19}" y="{legend_y:.0f}" font-size="11" fill="#444">{name}</text>')
        lx += 70
    out.append("</svg>")
    return "\n".join(out) + "\n"


LOOP = (
    ("Ticket", "tickets/<ID>/"),
    ("Retro", "retros/<ID>.md"),
    ("Patterns + backlog", "PATTERNS · ACTION-ITEMS"),
    ("Index", "tickets/INDEX.md"),
    ("Knowledge base", "q kb"),
    ("Audit", "q audit"),
)


def loop_svg(stages=LOOP):
    """Draw the working loop: stages left to right, and a return path to the start."""
    w, h, gap, m = 148, 62, 30, 24
    width = len(stages) * w + (len(stages) - 1) * gap + 2 * m
    top, height = 20, 170
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'font-family="Helvetica, Arial, sans-serif" role="img" aria-label="The working loop">',
        '<defs><marker id="loop-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#55606b"/></marker></defs>',
        '<rect width="100%" height="100%" fill="#fbfaf7"/>',
    ]
    colors = ("#3b6ea5", "#a53b5c", "#6b5ca5", "#2f7d6d", "#a5713b", "#5c6b7a")
    for n, (name, sub) in enumerate(stages):
        x = m + n * (w + gap)
        c = colors[n % len(colors)]
        out.append(f'<rect x="{x}" y="{top}" width="{w}" height="{h}" rx="6" fill="#fff" stroke="{c}" stroke-width="2"/>')
        out.append(f'<text x="{x + w / 2:.0f}" y="{top + 27}" font-size="14" font-weight="bold" fill="{c}" '
                   f'text-anchor="middle">{escape(name)}</text>')
        out.append(f'<text x="{x + w / 2:.0f}" y="{top + 46}" font-size="10.5" fill="#666" '
                   f'text-anchor="middle">{escape(sub)}</text>')
        if n + 1 < len(stages):
            out.append(f'<path d="M{x + w},{top + h / 2:.0f} L{x + w + gap - 2},{top + h / 2:.0f}" stroke="#55606b" '
                       'stroke-width="1.5" marker-end="url(#loop-arrow)"/>')
    last_x = m + (len(stages) - 1) * (w + gap) + w / 2
    first_x = m + w / 2
    low = top + h + 50
    out.append(f'<path d="M{last_x:.0f},{top + h} L{last_x:.0f},{low} L{first_x:.0f},{low} L{first_x:.0f},{top + h + 2}" '
               'fill="none" stroke="#55606b" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#loop-arrow)"/>')
    out.append(f'<text x="{width / 2:.0f}" y="{low - 8}" font-size="12" fill="#444" text-anchor="middle">'
               'the next ticket starts with the patterns and the open backlog in view</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"
