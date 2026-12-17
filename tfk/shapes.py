"""The two-instance test: find step sequences that recur across artifacts.

A shape is a run of consecutive steps, written as action[policy] tokens,
for example fetch[retry] -> transform[halt] -> write[retry]. It counts only
when it appears in two or more DISTINCT artifacts. One artifact repeating a
run of steps is still one instance.

This module detects and reports. It never writes a template: a template cut
from one example copies that example's accidents along with its pattern.
"""

from dataclasses import dataclass, field

from .flows import paths

MIN_LEN = 3


def token(step):
    return f"{step.action}[{step.policy}]"


@dataclass
class Shape:
    tokens: tuple
    evidence: dict = field(default_factory=dict)  # artifact name -> tuple of step ids (first seen)

    @property
    def artifacts(self):
        return sorted(self.evidence)

    def label(self):
        return " -> ".join(self.tokens)


def _windows(flow, min_len):
    """Yield (tokens, step_ids) for every consecutive run of min_len+ steps on any route."""
    seen = set()
    for route in paths(flow):
        toks = [token(s) for s in route]
        for i in range(len(route)):
            for j in range(i + min_len, len(route) + 1):
                key = tuple(toks[i:j])
                if key in seen:
                    continue
                seen.add(key)
                yield key, tuple(s.id for s in route[i:j])


def _contains(longer, shorter):
    n = len(shorter)
    return any(longer[i:i + n] == shorter for i in range(len(longer) - n + 1))


def detect(flows, min_len=MIN_LEN):
    """Return (shapes, single_count).

    shapes: maximal sequences found in 2+ distinct artifacts, longest first.
    single_count: how many sequences appeared in only one artifact (reported, never promoted).
    """
    table = {}
    for flow in flows:
        for key, ids in _windows(flow, min_len):
            table.setdefault(key, {}).setdefault(flow.name, ids)
    recurring = {k: v for k, v in table.items() if len(v) >= 2}
    singles = sum(1 for v in table.values() if len(v) < 2)
    # Keep a shape only if no longer recurring shape contains it with the same artifacts.
    # A shorter run inside a longer one is kept only when MORE artifacts show it: that is new evidence.
    keep = []
    for key, ev in recurring.items():
        swallowed = any(
            len(other) > len(key) and set(oev) == set(ev) and _contains(other, key)
            for other, oev in recurring.items()
        )
        if not swallowed:
            keep.append(Shape(tokens=key, evidence=ev))
    keep.sort(key=lambda s: (-len(s.evidence), -len(s.tokens), s.tokens))
    return keep, singles


def report(flows, errors, min_len=MIN_LEN):
    """Return (state, lines) for `q shapes`."""
    from .result import COULD_NOT_CHECK, PASS

    lines = [f"error: {e}" for e in errors]
    if len(flows) < 2:
        lines.append(
            f"could not check: {len(flows)} readable artifact(s) in integrations/. "
            "The two-instance test needs at least 2. Add or fix artifacts, then re-run."
        )
        return COULD_NOT_CHECK, lines
    shapes, singles = detect(flows, min_len)
    lines.append(
        f"Scanned {len(flows)} artifacts for runs of {min_len}+ steps (action[error policy])."
    )
    lines.append("")
    if not shapes:
        lines.append("No run of steps appears in 2 or more artifacts. Nothing is a shape yet.")
    for n, shape in enumerate(shapes, 1):
        lines.append(f"Shape {n}: {shape.label()}")
        inner = [str(k) for k, other in enumerate(shapes, 1)
                 if len(other.tokens) < len(shape.tokens) and _contains(shape.tokens, other.tokens)]
        if inner:
            which = inner[0] if len(inner) == 1 else ", ".join(inner[:-1]) + " and " + inner[-1]
            lines.append(f"  contains shape{'s' if len(inner) > 1 else ''} {which}, "
                         f"listed on {'their' if len(inner) > 1 else 'its'} own because more artifacts show "
                         f"{'them' if len(inner) > 1 else 'it'}.")
        lines.append(f"  found in {len(shape.evidence)} artifacts:")
        width = max(len(a) for a in shape.artifacts)
        for name in shape.artifacts:
            lines.append(f"    {name:<{width}}  {' -> '.join(shape.evidence[name])}")
        lines.append("")
    lines.append(f"{singles} other runs appear in only one artifact. One instance is not a shape.")
    lines.append("Verdict only: no template was written.")
    return PASS, lines
