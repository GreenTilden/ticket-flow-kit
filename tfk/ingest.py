"""Read every ticket and artifact into one flat list of facts.

Each fact is (subject, predicate, object, mode, source):

  declared  a file says so: an artifact's step settings, a ticket's own frontmatter
  observed  a ticket records it happening (its `observed:` lines)
  derived   computed here from other facts (step counts, shapes, back-links)

Predicates come from the closed table PREDICATES. Each one declares its
cardinality: "one" means a subject holds a single value, so a declared value
and an observed value that differ are a conflict worth reading.
"""

import json
import os
import re

from . import flows as flowmod
from . import shapes as shapemod
from .result import UsageError
from .tickets import load_all, section_has_content

FORMAT = "tfk-ingest/1"

# name: (cardinality, modes it may appear in, short name a ticket may observe or None)
PREDICATES = {
    "flow.title": ("one", ("declared",), None),
    "flow.step": ("many", ("declared",), None),
    "flow.step_count": ("one", ("derived",), None),
    "flow.shape": ("many", ("derived",), None),
    "flow.ticket": ("many", ("derived",), None),
    "step.action": ("one", ("declared",), None),
    "step.on_error": ("one", ("declared", "observed"), "on_error"),
    "step.retries": ("one", ("declared", "observed"), "retries"),
    "step.next": ("many", ("declared",), None),
    "ticket.title": ("one", ("declared",), None),
    "ticket.status": ("one", ("declared",), None),
    "ticket.opened": ("one", ("declared",), None),
    "ticket.closed": ("one", ("declared",), None),
    "ticket.integration": ("one", ("declared",), None),
    "ticket.verified": ("one", ("derived",), None),
}
OBSERVABLE = {short: name for name, (_, _, short) in PREDICATES.items() if short}
OBSERVED_RE = re.compile(r"^([a-z0-9][a-z0-9-]*)/([A-Za-z0-9_]+)\s+([a-z_]+)\s+(\S+)$")


def _fact(facts, s, p, o, mode, source):
    card, modes, _ = PREDICATES[p]  # KeyError here is a bug in this file, not bad input
    assert mode in modes, (p, mode)
    facts.append({"s": s, "p": p, "o": str(o), "mode": mode, "source": source})


def collect(root):
    """Return (facts, conflicts, sources). Raise UsageError on unreadable input."""
    flows, errors = flowmod.load_dir(root)
    if errors:
        raise UsageError(errors[0] + (f" ({len(errors) - 1} more)" if len(errors) > 1 else ""))
    tickets = load_all(root)
    facts, conflicts = [], []
    by_name = {f.name: f for f in flows}
    for f in flows:
        fs = f"flow:{f.name}"
        _fact(facts, fs, "flow.title", f.title, "declared", f.path)
        _fact(facts, fs, "flow.step_count", len(f.steps), "derived", f.path)
        for s in f.steps:
            ss = f"step:{f.name}/{s.id}"
            _fact(facts, fs, "flow.step", ss, "declared", f.path)
            _fact(facts, ss, "step.action", s.action, "declared", f.path)
            _fact(facts, ss, "step.on_error", s.policy, "declared", f.path)
            _fact(facts, ss, "step.retries", s.retries, "declared", f.path)
            for to, _ in s.next:
                _fact(facts, ss, "step.next", f"step:{f.name}/{to}", "declared", f.path)
    shapes, _ = shapemod.detect(flows)
    for shape in shapes:
        for name in shape.artifacts:
            _fact(facts, f"flow:{name}", "flow.shape", shape.label(), "derived", "q shapes")

    for t in tickets:
        src = t.src
        ts = f"ticket:{t.id}"
        _fact(facts, ts, "ticket.title", t.title, "declared", src)
        _fact(facts, ts, "ticket.status", t.status, "declared", src)
        _fact(facts, ts, "ticket.opened", t.opened, "declared", src)
        if t.closed:
            _fact(facts, ts, "ticket.closed", t.closed, "declared", src)
        verified = section_has_content(t.sections().get("How I verified", ""))
        _fact(facts, ts, "ticket.verified", "yes" if verified else "no", "derived", src)
        if t.integration:
            name = os.path.splitext(os.path.basename(t.integration))[0]
            if name not in by_name:
                raise UsageError(f"{src}: integration '{t.integration}' is not a readable artifact. Fix the path.")
            _fact(facts, ts, "ticket.integration", f"flow:{name}", "declared", src)
            _fact(facts, f"flow:{name}", "flow.ticket", ts, "derived", src)
        for line in t.observed:
            m = OBSERVED_RE.match(line.strip())
            if not m:
                raise UsageError(
                    f"{src}: observed line {line!r} is not '<flow>/<step> <what> <value>'. "
                    "Example: order-sync/write_order retries 3"
                )
            flow_name, step_id, short, value = m.groups()
            if short not in OBSERVABLE:
                raise UsageError(
                    f"{src}: '{short}' is not observable. Use one of: {', '.join(sorted(OBSERVABLE))}."
                )
            subject = f"step:{flow_name}/{step_id}"
            if flow_name not in by_name or not any(s.id == step_id for s in by_name[flow_name].steps):
                conflicts.append({
                    "kind": "no-declared-subject", "s": subject, "p": OBSERVABLE[short],
                    "observed": value, "observed_source": src, "declared": None, "declared_source": None,
                })
            _fact(facts, subject, OBSERVABLE[short], value, "observed", src)

    facts.sort(key=lambda f: (f["s"], f["p"], f["mode"], f["o"], f["source"]))
    conflicts.extend(_disagreements(facts))
    conflicts.sort(key=lambda c: (c["s"], c["p"], c["observed_source"] or ""))
    sources = sorted({f.path for f in flows} | {t.src for t in tickets})
    return facts, conflicts, sources


def _disagreements(facts):
    out = []
    declared = {}
    for f in facts:
        if f["mode"] == "declared" and PREDICATES[f["p"]][0] == "one":
            declared[(f["s"], f["p"])] = f
    for f in facts:
        if f["mode"] != "observed":
            continue
        d = declared.get((f["s"], f["p"]))
        if d is not None and d["o"] != f["o"]:
            out.append({
                "kind": "declared-vs-observed", "s": f["s"], "p": f["p"],
                "declared": d["o"], "declared_source": d["source"],
                "observed": f["o"], "observed_source": f["source"],
            })
    return out


def document(root):
    facts, conflicts, sources = collect(root)
    return {
        "format": FORMAT,
        "predicates": {
            name: {"cardinality": card, "modes": list(modes)}
            for name, (card, modes, _) in sorted(PREDICATES.items())
        },
        "sources": sources,
        "facts": facts,
        "conflicts": conflicts,
    }


def serialize(doc):
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def describe_conflict(c):
    if c["kind"] == "no-declared-subject":
        return (f"{c['s']} {c['p']}: {c['observed_source']} observed {c['observed']}, "
                "but no artifact declares that step")
    return (f"{c['s']} {c['p']}: {c['declared_source']} declares {c['declared']}, "
            f"{c['observed_source']} observed {c['observed']}")
