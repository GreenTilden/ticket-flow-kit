"""Build small throwaway queues for tests."""

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def step(id, action, policy="halt", retries=None, next=(), label=None, params=None):
    oe = {"policy": policy}
    if retries is not None:
        oe["retries"] = retries
    d = {"id": id, "action": action, "label": label or id, "next": list(next), "on_error": oe}
    if params is not None:
        d["params"] = params
    return d


def chain(name, *specs):
    """chain("a", ("trigger","halt"), ("fetch","retry",3), ...) -> a straight-line flow dict."""
    steps = []
    for i, spec in enumerate(specs):
        action, policy = spec[0], spec[1]
        retries = spec[2] if len(spec) > 2 else None
        nxt = [f"s{i + 1}"] if i + 1 < len(specs) else []
        steps.append(step(f"s{i}", action, policy, retries, nxt))
    return {"format": "tfk-flow/1", "name": name, "title": name.title(), "steps": steps}


class TempQueue:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="tfk-test-")
        os.makedirs(os.path.join(self.root, "integrations"))
        os.makedirs(os.path.join(self.root, "tickets"))

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def write(self, rel, text):
        p = self.path(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def read(self, rel):
        with open(self.path(rel), encoding="utf-8") as fh:
            return fh.read()

    def flow(self, data):
        return self.write(f"integrations/{data['name']}.json", json.dumps(data, indent=2))

    def ticket(self, id, title="A ticket", status="open", integration="", verified="", observed=(),
               link="", extra_body="", opened="2026-10-01", closed="", due="", client=""):
        fm = ["---", f"id: {id}", f"title: {title}", f"opened: {opened}", f"status: {status}"]
        for key, value in (("closed", closed), ("due", due), ("client", client),
                           ("integration", integration), ("link", link)):
            if value:
                fm.append(f"{key}: {value}")
        if observed:
            fm.append("observed:")
            fm += [f"  - {o}" for o in observed]
        fm.append("---")
        body = (
            "\n## Problem\n\nSomething broke.\n\n## What I found\n\nA cause.\n\n## What I changed\n\nA fix.\n\n"
            f"## How I verified\n\n{verified}\n\n## State history\n\n| Date | State | Note |\n|------|-------|------|\n"
            f"| {opened} | open | |\n" + (f"| {closed} | done | |\n" if closed else "") + extra_body
        )
        return self.write(f"tickets/{id}/ticket.md", "\n".join(fm) + "\n" + body)
