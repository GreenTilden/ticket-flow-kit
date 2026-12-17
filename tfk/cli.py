"""The `q` command. Run `q --help` or `q <command> --help`."""

import argparse
import datetime as dt
import os
import sys

from . import flows as flowmod
from . import ingest as ingestmod
from . import lab as labmod
from . import audit as auditmod
from . import index as indexmod
from . import kb as kbmod
from . import lint as lintmod
from . import render, shapes, tickets
from . import retros as retromod
from .result import EXIT_FAIL, EXIT_FOR, EXIT_OK, EXIT_UNCHECKED, EXIT_USAGE, UsageError

EPILOG = """exit codes:
  0  done; any check passed
  1  a check failed, or q refused (for example, close with no verification)
  2  bad arguments or a bad input file; the message says which
  3  could not check: the input a check needs is missing"""


def _default_root():
    env = os.environ.get("TFK_ROOT")
    if env:
        return env
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _date(value):
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a YYYY-MM-DD date") from None


def cmd_list(args, out):
    items = tickets.load_all(args.root)
    if args.open:
        items = [t for t in items if t.is_open]
    if args.done:
        items = [t for t in items if not t.is_open]
    if not items:
        print("No tickets match. Run `q new <id> \"<title>\"` to start one.", file=out)
        return EXIT_OK
    idw = max(2, max(len(t.id) for t in items))
    print(f"{'ID':<{idw}}  {'STATUS':<11}  {'OPENED':<10}  {'FLOW':<19}  TITLE", file=out)
    for t in items:
        flow = os.path.splitext(os.path.basename(t.integration))[0] if t.integration else "-"
        print(f"{t.id:<{idw}}  {t.status:<11}  {t.opened:<10}  {flow:<19}  {t.title}", file=out)
    n_open = sum(1 for t in items if t.is_open)
    print(f"\n{n_open} open, {len(items) - n_open} done", file=out)
    return EXIT_OK


def cmd_show(args, out):
    t = tickets.find(args.root, args.id)
    line = f"{t.id}: {t.title}\n{t.status} · opened {t.opened}"
    if t.closed:
        line += f" · closed {t.closed}"
    print(line, file=out)
    if t.integration:
        print(f"flow: {t.integration}  (draw it with `q flow {t.id}`)", file=out)
    for obs in t.observed:
        print(f"observed: {obs}", file=out)
    secs = t.sections()
    for name in tickets.SECTIONS:
        text = tickets.COMMENT_RE.sub("", secs.get(name, "")).strip()
        print(f"\n## {name}\n{text or '(empty)'}", file=out)
    return EXIT_OK


def cmd_new(args, out):
    path = tickets.new(args.root, args.id, args.title, client=args.client or "")
    print(f"Created {os.path.relpath(os.path.dirname(path), args.root)}/ with ticket.md, analysis.md, sources/.", file=out)
    print("Fill in Problem first.", file=out)
    return EXIT_OK


def cmd_close(args, out):
    try:
        dest = tickets.close(args.root, args.id, today=args.date)
    except tickets.CloseRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_FAIL
    print(f"Closed {args.id}. Status is done in {os.path.relpath(dest, args.root)}.", file=out)
    print(f"Next: write the retro with `q retro {args.id}`.", file=out)
    return EXIT_OK


def cmd_flow(args, out):
    t = tickets.find(args.root, args.id)
    if not t.integration:
        raise UsageError(
            f"{t.id} has no 'integration:' line. Add 'integration: integrations/<name>.json' to its frontmatter."
        )
    flow = flowmod.load(os.path.join(args.root, t.integration), display=t.integration)
    print(render.text(flow), end="", file=out)
    dest = args.out or os.path.join("out", f"{t.id}-{flow.name}.svg")
    path = dest if os.path.isabs(dest) else os.path.join(args.root, dest)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render.svg(flow))
    print(f"\nWrote {dest}", file=out)
    return EXIT_OK


def cmd_lab(args, out):
    actions = labmod.publish(args.root, dry_run=args.dry_run)
    for action, rel in actions:
        verb = {"create": "would create", "update": "would update", "delete": "would delete"}[action] \
            if args.dry_run else {"create": "created", "update": "updated", "delete": "deleted"}[action]
        print(f"{verb} {rel}", file=out)
    if args.dry_run:
        if actions:
            print(f"drift: {len(actions)} file(s) differ. Run `q lab` to write them.", file=out)
            return EXIT_FAIL
        print("no drift: lab/ matches the tickets.", file=out)
        return EXIT_OK
    if not actions:
        print("lab/ is up to date. Nothing written.", file=out)
    print("Open lab/index.html in a browser.", file=out)
    return EXIT_OK


def cmd_shapes(args, out):
    flows, errors = flowmod.load_dir(args.root)
    state, lines = shapes.report(flows, errors)
    print("\n".join(lines), file=out)
    return EXIT_FOR[state]


def cmd_ingest(args, out):
    target = os.path.join(args.root, "docs", "ingested.json")
    rel = "docs/ingested.json"
    doc = ingestmod.document(args.root)
    if not doc["sources"]:
        print("could not check: no tickets or artifacts to read.", file=out)
        return EXIT_UNCHECKED
    text = ingestmod.serialize(doc)
    if args.check:
        try:
            with open(target, encoding="utf-8") as fh:
                current = fh.read()
        except FileNotFoundError:
            print(f"could not check: {rel} does not exist. Run `q ingest --write` to create it.", file=out)
            return EXIT_UNCHECKED
        if current == text:
            print(f"pass: {rel} matches the sources ({len(doc['facts'])} facts).", file=out)
            return EXIT_OK
        print(f"fail: {rel} is out of date. Run `q ingest --write`, then commit it.", file=out)
        return EXIT_FAIL
    modes = {}
    for f in doc["facts"]:
        modes[f["mode"]] = modes.get(f["mode"], 0) + 1
    print(
        f"Read {len(doc['sources'])} files into {len(doc['facts'])} facts: "
        + ", ".join(f"{modes.get(m, 0)} {m}" for m in ("declared", "observed", "derived")),
        file=out,
    )
    if args.write:
        try:
            with open(target, encoding="utf-8") as fh:
                same = fh.read() == text
        except FileNotFoundError:
            same = False
        if same:
            print(f"{rel} is up to date. Nothing written.", file=out)
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"Wrote {rel}.", file=out)
    if doc["conflicts"]:
        print(f"\nfail: {len(doc['conflicts'])} conflict(s) between what a file declares and what a ticket observed:",
              file=out)
        for c in doc["conflicts"]:
            print(f"  {ingestmod.describe_conflict(c)}", file=out)
        return EXIT_OK if args.write else EXIT_FAIL
    print("\npass: no observed fact contradicts a declared one.", file=out)
    return EXIT_OK


def cmd_retro(args, out):
    path = retromod.scaffold(args.root, args.id)
    rel = os.path.relpath(path, args.root)
    print(f"Created {rel} from retros/TEMPLATE.md.", file=out)
    print("Fill in 'lesson:' and 'patterns:' at the top, then run `q index`.", file=out)
    return EXIT_OK


def cmd_index(args, out):
    changed = indexmod.write(args.root, dry_run=args.check)
    if args.check:
        if changed:
            for rel in changed:
                print(f"out of date: {rel}", file=out)
            print("fail: run `q index`, then commit.", file=out)
            return EXIT_FAIL
        print("pass: INDEX, PATTERNS and client tables match the tickets and retros.", file=out)
        return EXIT_OK
    for rel in changed:
        print(f"updated {rel}", file=out)
    if not changed:
        print("All generated tables are up to date. Nothing written.", file=out)
    return EXIT_OK


def cmd_client(args, out):
    if args.slug not in indexmod.client_slugs(args.root):
        known = ", ".join(indexmod.client_slugs(args.root)) or "none"
        raise UsageError(f"no clients/{args.slug}.md. Known clients: {known}.")
    print(f"Client: {args.slug}\n", file=out)
    print(indexmod.client_table(args.root, args.slug), end="", file=out)
    return EXIT_OK


def cmd_lint(args, out):
    d = os.path.join(args.root, "integrations")
    paths = args.artifact or (sorted(os.path.join("integrations", n) for n in os.listdir(d) if n.endswith(".json"))
                              if os.path.isdir(d) else [])
    if not paths:
        print("could not check: no artifacts given and none in integrations/.", file=out)
        return EXIT_UNCHECKED
    worst = []
    for rel in paths:
        path = rel if os.path.isabs(rel) or os.path.exists(rel) else os.path.join(args.root, rel)
        state, findings, refs = lintmod.check_file(path)
        worst.append((state, refs))
        count = "not read" if refs is None else f"{refs} reference{'s' if refs != 1 else ''} checked"
        print(f"{state}: {rel} ({count})", file=out)
        for f in findings:
            print(f"  {f}", file=out)
    state = lintmod.overall(worst)
    if len(paths) > 1:
        print(f"overall: {state}", file=out)
    return EXIT_FOR[state]


def cmd_audit(args, out):
    results = auditmod.run_all(args.root)
    for n, (name, state, evidence) in enumerate(results, 1):
        print(f"{n}. {state:<15} {name}", file=out)
        for line in evidence:
            print(f"   {line}", file=out)
    state = auditmod.overall(results)
    print(f"\noverall: {state}. This is a report; it blocks nothing.", file=out)
    return EXIT_FOR[state]


def cmd_kb(args, out):
    skipped = []
    written, unchanged = kbmod.build(args.root, skipped=skipped)
    print(f"site/: {written} pages written, {unchanged} unchanged.", file=out)
    for rel in skipped:
        if os.path.islink(os.path.join(args.root, rel)):
            print(f"skipped {rel}: a symbolic link can point outside the repo, so it is not followed.", file=out)
        else:
            print(f"skipped {rel}: an SVG outside docs/img/ can carry script, so it is not copied.", file=out)
    print("Open site/index.html in a browser.", file=out)
    return EXIT_OK


def cmd_loop(args, out):
    path = args.out if os.path.isabs(args.out) else os.path.join(args.root, args.out)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render.loop_svg())
    print(f"Wrote {args.out}", file=out)
    return EXIT_OK


def build_parser():
    p = argparse.ArgumentParser(
        prog="q", description="Work a ticket queue kept as plain files.",
        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--root", default=_default_root(), help="Use this folder as the queue root.")
    sub = p.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    s = sub.add_parser("list", help="List tickets, open and done.")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--open", action="store_true", help="Show only tickets that are not done.")
    g.add_argument("--done", action="store_true", help="Show only done tickets.")
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("show", help="Print one ticket.")
    s.add_argument("id", help="Ticket id, like TKT-104.")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("new", help="Start a ticket folder in tickets/.")
    s.add_argument("id", help="New ticket id, like TKT-109.")
    s.add_argument("title", help="Short title, in quotes.")
    s.add_argument("--client", help="Client slug, like fernhollow.")
    s.set_defaults(fn=cmd_new)

    s = sub.add_parser("close", help="Close a ticket. Refuses until 'How I verified' is written.")
    s.add_argument("id", help="Ticket id, like TKT-106.")
    s.add_argument("--date", type=_date, help="Record this close date instead of today.")
    s.set_defaults(fn=cmd_close)

    s = sub.add_parser("flow", help="Draw a ticket's integration flow as text and SVG.")
    s.add_argument("id", help="Ticket id, like TKT-104.")
    s.add_argument("--out", help="Write the SVG here. Default: out/<id>-<flow>.svg.")
    s.set_defaults(fn=cmd_flow)

    s = sub.add_parser("lab", help="Publish the static viewer to lab/.")
    s.add_argument("--dry-run", action="store_true", help="Report drift. Write nothing.")
    s.set_defaults(fn=cmd_lab)

    s = sub.add_parser("shapes", help="Find step runs that recur in 2+ artifacts.")
    s.set_defaults(fn=cmd_shapes)

    s = sub.add_parser("ingest", help="Read all files into facts and report conflicts.")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="Refresh docs/ingested.json.")
    g.add_argument("--check", action="store_true", help="Fail if docs/ingested.json is out of date.")
    s.set_defaults(fn=cmd_ingest)

    s = sub.add_parser("retro", help="Start a retro for a done ticket from retros/TEMPLATE.md.")
    s.add_argument("id", help="Ticket id, like TKT-104.")
    s.set_defaults(fn=cmd_retro)

    s = sub.add_parser("index", help="Refresh tickets/INDEX.md, the PATTERNS.md table and client tables.")
    s.add_argument("--check", action="store_true", help="Fail if any generated table is out of date.")
    s.set_defaults(fn=cmd_index)

    s = sub.add_parser("client", help="Print one client's tickets with cycle time and due dates.")
    s.add_argument("slug", help="Client slug, like fernhollow.")
    s.set_defaults(fn=cmd_client)

    s = sub.add_parser("lint", help="Find {{step.field}} references with stray spaces around them.")
    s.add_argument("artifact", nargs="*", help="Artifact files. Default: everything in integrations/.")
    s.set_defaults(fn=cmd_lint)

    s = sub.add_parser("audit", help="Run the consistency and data-boundary checks.")
    s.set_defaults(fn=cmd_audit)

    s = sub.add_parser("kb", help="Build the static knowledge-base site into site/.")
    s.set_defaults(fn=cmd_kb)

    s = sub.add_parser("loop", help="Draw the working loop as SVG.")
    s.add_argument("--out", default="docs/img/loop.svg", help="Write the SVG here.")
    s.set_defaults(fn=cmd_loop)
    return p


def main(argv=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    args.root = os.path.abspath(args.root)
    try:
        return args.fn(args, out)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except UnicodeDecodeError as exc:
        print(f"error: a file in the repo is not UTF-8 text ({exc.reason}). Find it with "
              "`file -i` and save it as UTF-8.", file=sys.stderr)
        return EXIT_USAGE
