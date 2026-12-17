"""Integration flow artifacts: a small invented JSON format.

    {
      "format": "tfk-flow/1",
      "name": "order-sync",
      "title": "Order sync",
      "steps": [
        {"id": "new_order", "action": "trigger", "label": "New order arrives",
         "outputs": ["order_id"], "next": ["fetch_order"], "on_error": {"policy": "halt"}},
        ...
      ]
    }

Every step has an id, an action from ACTIONS, optional inputs and outputs,
`next` links, and an error policy. `next` items are a step id, or
{"to": "<id>", "when": "<condition text>"} on a branch.
"""

import json
import os
from dataclasses import dataclass, field

from .result import UsageError

FORMAT = "tfk-flow/1"
ACTIONS = ("trigger", "fetch", "transform", "branch", "write", "notify")
POLICIES = ("retry", "skip", "halt")


@dataclass
class Step:
    id: str
    action: str
    label: str
    policy: str
    retries: int
    inputs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)
    next: list = field(default_factory=list)  # list of (to, when)
    params: dict = field(default_factory=dict)  # text fields; may hold {{step_id.field}} references

    @property
    def policy_text(self):
        return f"retry {self.retries}" if self.policy == "retry" else self.policy


@dataclass
class Flow:
    name: str
    title: str
    path: str
    steps: list

    def step(self, step_id):
        return next(s for s in self.steps if s.id == step_id)


def _bad(path, msg):
    raise UsageError(f"{path}: {msg}")


def load(path, display=None):
    display = display or path
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise UsageError(f"{display} does not exist. Check the ticket's 'integration:' path.") from None
    except json.JSONDecodeError as exc:
        raise UsageError(f"{display}: not valid JSON (line {exc.lineno}). Fix the syntax.") from None
    return from_dict(data, display)


def from_dict(data, path="<flow>"):
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        _bad(path, f"'format' is not \"{FORMAT}\". Set it, or this is not a flow file.")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        _bad(path, "no 'name'. Add a short name like \"order-sync\".")
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        _bad(path, "no 'steps' list. Add at least a trigger step.")
    steps, seen = [], set()
    for i, raw in enumerate(raw_steps):
        where = f"step {i + 1}"
        if not isinstance(raw, dict):
            _bad(path, f"{where} is not an object.")
        sid = raw.get("id")
        if not isinstance(sid, str) or not sid:
            _bad(path, f"{where} has no 'id'.")
        if sid in seen:
            _bad(path, f"step id '{sid}' appears twice. Rename one.")
        seen.add(sid)
        action = raw.get("action")
        if action not in ACTIONS:
            _bad(path, f"step '{sid}' has action {action!r}. Use one of: {', '.join(ACTIONS)}.")
        on_error = raw.get("on_error", {"policy": "halt"})
        policy = on_error.get("policy") if isinstance(on_error, dict) else None
        if policy not in POLICIES:
            _bad(path, f"step '{sid}' has error policy {policy!r}. Use one of: {', '.join(POLICIES)}.")
        retries = 0
        if policy == "retry":
            retries = on_error.get("retries")
            if not isinstance(retries, int) or isinstance(retries, bool) or retries < 1:
                _bad(path, f"step '{sid}' retries without a 'retries' count of 1 or more. Add one.")
        links = []
        for item in raw.get("next", []):
            if isinstance(item, str):
                links.append((item, ""))
            elif isinstance(item, dict) and isinstance(item.get("to"), str):
                links.append((item["to"], str(item.get("when", ""))))
            else:
                _bad(path, f"step '{sid}' has a 'next' item that is not an id or {{\"to\": id}}.")
        steps.append(Step(
            id=sid, action=action, label=str(raw.get("label", sid)), policy=policy, retries=retries,
            inputs=[str(x) for x in raw.get("inputs", [])], outputs=[str(x) for x in raw.get("outputs", [])],
            next=links, params=_params(path, sid, raw.get("params", {})),
        ))
    ids = {s.id for s in steps}
    for s in steps:
        for to, _ in s.next:
            if to not in ids:
                _bad(path, f"step '{s.id}' links to '{to}', which is not a step. Fix the id.")
    if not any(s.action == "trigger" for s in steps):
        _bad(path, "no trigger step. Every flow starts with one.")
    flow = Flow(name=name, title=str(data.get("title", name)), path=path, steps=steps)
    layers(flow)  # raises on a cycle
    return flow


def _params(path, sid, raw):
    if not isinstance(raw, dict) or not all(isinstance(v, str) for v in raw.values()):
        _bad(path, f"step '{sid}' has 'params' that is not an object of text values.")
    return dict(raw)


def layers(flow):
    """Assign each step a layer: its longest distance from a step nothing links to.

    Returns a list of lists of step ids, top to bottom, in file order within a layer.
    Raises UsageError if the links form a loop.
    """
    order = {s.id: i for i, s in enumerate(flow.steps)}
    parents = {s.id: [] for s in flow.steps}
    for s in flow.steps:
        for to, _ in s.next:
            parents[to].append(s.id)
    depth, state = {}, {}

    def visit(sid):
        if state.get(sid) == "active":
            raise UsageError(f"{flow.path}: the links loop back through step '{sid}'. Flows must not loop.")
        if sid in depth:
            return depth[sid]
        state[sid] = "active"
        d = 0 if not parents[sid] else 1 + max(visit(p) for p in parents[sid])
        state[sid] = "done"
        depth[sid] = d
        return d

    for s in flow.steps:
        visit(s.id)
    out = [[] for _ in range(max(depth.values()) + 1)]
    for sid in sorted(depth, key=lambda k: order[k]):
        out[depth[sid]].append(sid)
    return out


def paths(flow):
    """Every route from a start step to an end step, as lists of steps."""
    by_id = {s.id: s for s in flow.steps}
    has_parent = {to for s in flow.steps for to, _ in s.next}
    starts = [s for s in flow.steps if s.id not in has_parent]
    out = []

    def walk(step, acc):
        acc = acc + [step]
        if not step.next:
            out.append(acc)
        for to, _ in step.next:
            walk(by_id[to], acc)

    for s in starts:
        walk(s, [])
    return out


def load_dir(root):
    """Load every *.json under integrations/. Returns (flows, errors)."""
    d = os.path.join(root, "integrations")
    flows, errors = [], []
    if not os.path.isdir(d):
        return flows, errors
    for name in sorted(os.listdir(d)):
        if name.endswith(".json"):
            try:
                flows.append(load(os.path.join(d, name), display=f"integrations/{name}"))
            except UsageError as exc:
                errors.append(str(exc))
    return flows, errors
