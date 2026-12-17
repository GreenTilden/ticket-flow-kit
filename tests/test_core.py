import io
import json
import os
import unittest

from helpers import TempQueue, chain, step

from tfk import frontmatter, ingest, lab, render, shapes, tickets
from tfk import flows as flowmod
from tfk.cli import main
from tfk.result import COULD_NOT_CHECK, PASS, UsageError


def run(root, *argv):
    out = io.StringIO()
    code = main(["--root", root, *argv], out=out)
    return code, out.getvalue()


class FrontmatterTests(unittest.TestCase):
    def test_scalars_lists_quotes_and_body(self):
        meta, body = frontmatter.parse(
            "---\nid: TKT-1\ntitle: \"  padded  \"\n# a comment\nobserved:\n  - a/b retries 2\n  - 'c/d on_error skip'\n---\n## Problem\n"
        )
        self.assertEqual(meta["id"], "TKT-1")
        self.assertEqual(meta["title"], "  padded  ")
        self.assertEqual(meta["observed"], ["a/b retries 2", "c/d on_error skip"])
        self.assertEqual(body, "## Problem\n")

    def test_value_with_colon_stays_whole(self):
        meta, _ = frontmatter.parse("---\nlink: https://x.example.com/a:b\n---\n")
        self.assertEqual(meta["link"], "https://x.example.com/a:b")

    def test_errors_name_the_line(self):
        cases = {
            "id: x\n---\n": "line 1",
            "---\nid: x\n": "no closing",
            "---\nnot a key\n---\n": "line 2",
            "---\n  - orphan\n---\n": "line 2",
            "---\nid: a\nid: b\n---\n": "repeats",
        }
        for text, needle in cases.items():
            with self.subTest(text=text):
                with self.assertRaises(frontmatter.FrontmatterError) as cm:
                    frontmatter.parse(text)
                self.assertIn(needle, str(cm.exception))

    def test_round_trip(self):
        meta = {"id": "TKT-2", "title": "-starts with a dash", "status": "open", "observed": ["x/y retries 1"]}
        again, _ = frontmatter.parse(frontmatter.dump(meta, tickets.KEY_ORDER))
        self.assertEqual(again, meta)


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.q = TempQueue()

    def tearDown(self):
        self.q.cleanup()

    def test_refuses_empty_verification(self):
        self.q.ticket("TKT-1", verified="<!-- hint only -->")
        code, _ = run(self.q.root, "close", "TKT-1")
        self.assertEqual(code, 1)
        self.assertIn("status: open", self.q.read("tickets/TKT-1/ticket.md"))

    def test_refuses_missing_section(self):
        self.q.write("tickets/TKT-2/ticket.md", "---\nid: TKT-2\ntitle: t\nopened: 2026-10-01\nstatus: open\n---\n## Problem\n\nx\n")
        with self.assertRaises(tickets.CloseRefused) as cm:
            tickets.close(self.q.root, "TKT-2")
        self.assertIn("no '## How I verified'", str(cm.exception))

    def test_closes_and_appends_history(self):
        import datetime as dt
        self.q.ticket("TKT-3", verified="Replayed 10 orders; 0 duplicates.")
        tickets.close(self.q.root, "TKT-3", today=dt.date(2026, 10, 5))
        t = tickets.find(self.q.root, "TKT-3")
        self.assertEqual((t.status, t.closed), ("done", "2026-10-05"))
        self.assertEqual(t.history()[-1], ("2026-10-05", "done", "closed with q close"))
        with self.assertRaises(tickets.CloseRefused):
            tickets.close(self.q.root, "TKT-3")

    def test_new_scaffolds_folder_and_refuses_duplicates(self):
        code, _ = run(self.q.root, "new", "TKT-9", "Something new", "--client", "acme")
        self.assertEqual(code, 0)
        for rel in ("ticket.md", "analysis.md", "sources"):
            self.assertTrue(os.path.exists(self.q.path("tickets", "TKT-9", rel)))
        self.assertEqual(tickets.find(self.q.root, "TKT-9").client, "acme")
        self.assertEqual(run(self.q.root, "new", "TKT-9", "again")[0], 2)
        self.assertEqual(run(self.q.root, "new", "bad id", "x")[0], 2)


class FlowTests(unittest.TestCase):
    def test_rejects_loops_unknown_links_and_actions(self):
        loop = chain("a", ("trigger", "halt"), ("fetch", "retry", 2))
        loop["steps"][1]["next"] = ["s0"]
        bad_link = chain("b", ("trigger", "halt"))
        bad_link["steps"][0]["next"] = ["nope"]
        bad_action = chain("c", ("trigger", "halt"), ("teleport", "halt"))
        no_count = chain("d", ("trigger", "halt"), ("fetch", "retry"))
        for data, needle in ((loop, "loop"), (bad_link, "not a step"), (bad_action, "teleport"), (no_count, "retries")):
            with self.subTest(needle=needle):
                with self.assertRaises(UsageError) as cm:
                    flowmod.from_dict(data, "x.json")
                self.assertIn(needle, str(cm.exception))

    def test_svg_escapes_labels(self):
        data = chain("e", ("trigger", "halt"), ("notify", "skip"))
        data["title"] = "<script>alert(1)</script>"
        data["steps"][1]["label"] = "a <!-- b & \"c\""
        doc = render.svg(flowmod.from_dict(data))
        self.assertNotIn("<script>", doc)
        self.assertNotIn("<!--", doc)
        self.assertIn("&lt;script&gt;", doc)
        import xml.dom.minidom
        xml.dom.minidom.parseString(doc)  # well-formed


class ShapeTests(unittest.TestCase):
    A = (("trigger", "halt"), ("fetch", "retry", 3), ("transform", "halt"), ("write", "retry", 3))

    def flows(self, *datas):
        return [flowmod.from_dict(d) for d in datas]

    def test_one_instance_is_not_a_shape(self):
        # The run fetch[retry] -> transform[halt] -> write[retry] appears on BOTH routes of one
        # artifact and in no other artifact. Two copies in one file are still one instance.
        one = {"format": "tfk-flow/1", "name": "one", "steps": [
            step("t", "trigger", next=["b"]),
            step("b", "branch", next=["f1", "f2"]),
            step("f1", "fetch", "retry", 3, ["x1"]), step("x1", "transform", next=["w1"]), step("w1", "write", "retry", 3),
            step("f2", "fetch", "retry", 3, ["x2"]), step("x2", "transform", next=["w2"]), step("w2", "write", "retry", 3),
        ]}
        other = chain("other", ("trigger", "halt"), ("notify", "skip"))
        found, singles = shapes.detect(self.flows(one, other))
        self.assertEqual(found, [])
        self.assertGreater(singles, 0)

    def test_two_artifacts_make_a_shape_with_evidence(self):
        found, _ = shapes.detect(self.flows(chain("one", *self.A), chain("two", *self.A)))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].artifacts, ["one", "two"])
        self.assertEqual(found[0].tokens[1], "fetch[retry]")

    def test_policy_is_part_of_the_shape(self):
        b = list(self.A)
        b[3] = ("write", "halt")
        found, _ = shapes.detect(self.flows(chain("one", *self.A), chain("two", *b)))
        self.assertTrue(all("write[retry]" not in s.tokens for s in found))

    def test_fewer_than_two_artifacts_could_not_check(self):
        state, lines = shapes.report(self.flows(chain("one", *self.A)), [])
        self.assertEqual(state, COULD_NOT_CHECK)
        state, _ = shapes.report(self.flows(chain("one", *self.A), chain("two", *self.A)), [])
        self.assertEqual(state, PASS)


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.q = TempQueue()
        self.q.flow(chain("sync", ("trigger", "halt"), ("fetch", "retry", 3), ("write", "skip")))

    def tearDown(self):
        self.q.cleanup()

    def test_declared_vs_observed_conflict(self):
        self.q.ticket("TKT-1", integration="integrations/sync.json", observed=["sync/s1 retries 5"])
        self.q.ticket("TKT-2", integration="integrations/sync.json", observed=["sync/s2 on_error skip"])
        facts, conflicts, _ = ingest.collect(self.q.root)
        self.assertEqual(len(conflicts), 1)
        c = conflicts[0]
        self.assertEqual((c["s"], c["p"], c["declared"], c["observed"]), ("step:sync/s1", "step.retries", "3", "5"))
        modes = {f["mode"] for f in facts}
        self.assertEqual(modes, {"declared", "observed", "derived"})
        self.assertTrue(all(f["p"] in ingest.PREDICATES for f in facts))
        self.assertEqual(run(self.q.root, "ingest")[0], 1)

    def test_observed_step_that_no_artifact_declares(self):
        self.q.ticket("TKT-1", observed=["sync/ghost retries 1"])
        _, conflicts, _ = ingest.collect(self.q.root)
        self.assertEqual(conflicts[0]["kind"], "no-declared-subject")

    def test_unknown_observable_is_rejected(self):
        self.q.ticket("TKT-1", observed=["sync/s1 colour blue"])
        with self.assertRaises(UsageError):
            ingest.collect(self.q.root)

    def test_write_then_check_then_drift(self):
        self.q.ticket("TKT-1", integration="integrations/sync.json")
        self.assertEqual(run(self.q.root, "ingest", "--check")[0], 3)  # file missing: could not check
        self.assertEqual(run(self.q.root, "ingest", "--write")[0], 0)
        self.assertEqual(run(self.q.root, "ingest", "--check")[0], 0)
        self.q.ticket("TKT-1", title="Renamed", integration="integrations/sync.json")
        self.assertEqual(run(self.q.root, "ingest", "--check")[0], 1)

    def test_nothing_to_read_could_not_check(self):
        empty = TempQueue()
        try:
            self.assertEqual(run(empty.root, "ingest")[0], 3)
        finally:
            empty.cleanup()


class LabTests(unittest.TestCase):
    def setUp(self):
        self.q = TempQueue()
        self.q.flow(chain("sync", ("trigger", "halt"), ("fetch", "retry", 3)))

    def tearDown(self):
        self.q.cleanup()

    def test_second_run_is_a_no_op_and_dry_run_reports_drift(self):
        self.q.ticket("TKT-1", integration="integrations/sync.json")
        self.assertEqual(run(self.q.root, "lab", "--dry-run")[0], 1)
        self.assertFalse(os.path.exists(self.q.path("lab", "index.html")))  # dry run wrote nothing
        first = lab.publish(self.q.root)
        self.assertTrue(first)
        mtime = os.stat(self.q.path("lab", "index.html")).st_mtime_ns
        self.assertEqual(lab.publish(self.q.root), [])
        self.assertEqual(os.stat(self.q.path("lab", "index.html")).st_mtime_ns, mtime)
        self.assertEqual(run(self.q.root, "lab", "--dry-run")[0], 0)
        # A stale per-ticket file is reported and removed.
        self.q.write("lab/data/TKT-99.json", "{}")
        self.assertIn(("delete", "lab/data/TKT-99.json"), lab.publish(self.q.root, dry_run=True))

    def test_hostile_text_is_escaped_and_bad_links_are_not_linked(self):
        self.q.ticket("TKT-1", title="<script>alert(1)</script> <!-- x", integration="integrations/sync.json",
                      link="javascript:alert(1)", verified="</div><img src=x onerror=alert(1)>")
        self.q.ticket("TKT-2", title="ok", integration="integrations/sync.json", link="https://tracker.example.com/A-1")
        page = lab.build(self.q.root)["lab/index.html"]
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<!-- x", page)
        self.assertNotIn("<img", page)
        self.assertNotIn('href="javascript:', page)
        self.assertIn('href="https://tracker.example.com/A-1"', page)
        self.assertIn('id="TKT-1"', page)  # deep link target
        self.assertNotIn("<script", page.lower())
        for needle in ("http://", "https://"):
            # The only absolute URLs are the SVG namespace and the ticket's own tracker link.
            for line in page.splitlines():
                if needle in line and "xmlns" not in line:
                    self.assertIn("tracker.example.com", line)
        data = json.loads(lab.build(self.q.root)["lab/data/TKT-1.json"])
        self.assertEqual(data["title"], "<script>alert(1)</script> <!-- x")

    def test_safe_href(self):
        self.assertEqual(lab.safe_href("https://a.example.com/x"), "https://a.example.com/x")
        for bad in ("javascript:alert(1)", "data:text/html,x", "//a.example.com", "ftp://a.example.com", "", "http:///x"):
            self.assertIsNone(lab.safe_href(bad), bad)


class SampleDataTests(unittest.TestCase):
    """The committed sample queue stays readable and keeps its seeded conflict."""

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_sample_queue_loads(self):
        items = tickets.load_all(self.ROOT)
        self.assertEqual(len(items), 8)
        self.assertEqual(sum(1 for t in items if not t.is_open), 5)
        fl, errors = flowmod.load_dir(self.ROOT)
        self.assertEqual(errors, [])
        self.assertEqual(len(fl), 6)

    def test_committed_ingest_is_current(self):
        self.assertEqual(run(self.ROOT, "ingest", "--check")[0], 0)

    def test_committed_lab_is_current(self):
        self.assertEqual(lab.publish(self.ROOT, dry_run=True), [])


if __name__ == "__main__":
    unittest.main()
