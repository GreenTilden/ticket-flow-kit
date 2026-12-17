"""Tests for the second verification pass: timeline order, the backlog check, lint's
overall verdict, contained shapes, the kb copy allowlist, renderer edge cases, and
cycle time for odd state histories. Each class names the finding it covers."""

import io
import os
import shutil
import unittest

from helpers import ROOT, TempQueue, chain

from tfk import audit, index, kb, markdown, shapes
from tfk.cli import main
from tfk.flows import load_dir
from tfk.result import COULD_NOT_CHECK, FAIL, PASS
from tfk.tickets import find

INDEX_MD = "# Index\n\n<!-- q:begin index -->\n<!-- q:end index -->\n"
HEAD = "# Action items\n\n"


def run(root, *argv):
    out = io.StringIO()
    return main(["--root", root, *argv], out=out), out.getvalue()


def retro(tid, date, body=""):
    return f"---\nticket: {tid}\ndate: {date}\nlesson: A lesson.\npatterns:\n---\n# Retro\n\n{body}\n"


class QueueCase(unittest.TestCase):
    """TKT-1 opens 10-01 and closes 10-05. TKT-2 opens 10-10."""

    def setUp(self):
        self.q = TempQueue()
        self.q.write("tickets/INDEX.md", INDEX_MD)
        self.q.ticket("TKT-1", status="done", verified="Checked.", opened="2026-10-01", closed="2026-10-05")
        self.q.ticket("TKT-2", status="open", opened="2026-10-10")
        self.q.write("retros/TKT-1.md", retro("TKT-1", "2026-10-05"))

    def tearDown(self):
        self.q.cleanup()


class Timeline(QueueCase):
    """F-135L-254: nothing may cite a ticket that had not opened, or an item not yet raised."""

    def state(self):
        return audit.check_timeline(self.q.root)

    def test_clean_queue_passes(self):
        self.q.write("retros/ACTION-ITEMS.md", HEAD + "- [ ] **AI-01** · for: any · raised by: [r](TKT-1.md) · Do it.\n")
        self.assertEqual(self.state()[0], PASS)

    def test_retro_citing_a_later_ticket_fails(self):
        self.q.write("retros/TKT-1.md", retro("TKT-1", "2026-10-05", "- TKT-2 looks related."))
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("cites TKT-2, which opened on 2026-10-10", ev[0])

    def test_action_item_for_a_later_ticket_fails(self):
        self.q.write("retros/ACTION-ITEMS.md", HEAD + "- [ ] **AI-01** · for: TKT-2 · raised by: [r](TKT-1.md) · Do it.\n")
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("AI-01", ev[0])

    def test_analysis_citing_an_item_not_yet_raised_fails(self):
        self.q.write("retros/ACTION-ITEMS.md", HEAD + "- [ ] **AI-01** · for: any · raised by: [r](TKT-1.md) · Do it.\n")
        self.q.write("tickets/TKT-1/analysis.md", "# a\n\n## 2026-10-03\n\n- AI-01 told me to look.\n")
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("cites AI-01, which was raised on 2026-10-05", ev[0])

    def test_retro_dated_before_its_close_fails(self):
        self.q.write("retros/TKT-1.md", retro("TKT-1", "2026-10-04"))
        self.assertEqual(self.state()[0], FAIL)

    def test_item_closed_before_it_was_raised_fails(self):
        self.q.ticket("TKT-0", status="done", verified="Checked.", opened="2026-09-01", closed="2026-09-02")
        self.q.write("retros/TKT-0.md", retro("TKT-0", "2026-09-02"))
        self.q.write("retros/ACTION-ITEMS.md", HEAD +
                     "- [x] **AI-01** · for: any · raised by: [r](TKT-1.md) · closed by: [r](TKT-0.md) · Done.\n")
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("before it was raised", ev[0])

    def test_nothing_dated_could_not_check(self):
        os.remove(self.q.path("retros", "TKT-1.md"))
        self.assertEqual(self.state()[0], COULD_NOT_CHECK)

    def test_sample_queue_timeline_passes(self):
        state, ev = audit.check_timeline(ROOT)
        self.assertEqual(state, PASS, ev)


class TimelineGaps(QueueCase):
    """F-135L-263: a citation the check cannot date is could-not-check, never a silent pass."""

    def state(self):
        return audit.check_timeline(self.q.root)

    def test_analysis_entry_with_an_impossible_date_fails(self):
        self.q.write("tickets/TKT-1/analysis.md", "# a\n\n## 2026-10-02\n\n- ok\n\n## 2026-02-30\n\n- TKT-2 again.\n")
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("'## 2026-02-30' is not a real date", ev[0])

    def test_analysis_text_before_the_first_entry_could_not_check(self):
        self.q.write("tickets/TKT-1/analysis.md", "# a\n\nSee TKT-2.\n\n## 2026-10-02\n\n- ok\n")
        state, ev = self.state()
        self.assertEqual(state, COULD_NOT_CHECK)
        self.assertIn("before the first dated entry cites TKT-2", ev[0])

    def test_ticket_with_no_dated_row_could_not_check(self):
        self.q.ticket("TKT-3", status="open", opened="2026-10-01", extra_body="")
        path = self.q.path("tickets", "TKT-3", "ticket.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read().replace("| 2026-10-01 | open | |\n", "").replace("A cause.", "Like TKT-2.")
        self.q.write("tickets/TKT-3/ticket.md", text)
        state, ev = self.state()
        self.assertEqual(state, COULD_NOT_CHECK)
        self.assertIn("tickets/TKT-3/ticket.md (no dated state history row", ev[0])

    def test_state_history_note_is_judged_by_its_own_row_date(self):
        self.q.write("retros/ACTION-ITEMS.md", HEAD + "- [ ] **AI-01** · for: any · raised by: [r](TKT-1.md) · Do it.\n")
        self.q.ticket("TKT-2", status="in-progress", opened="2026-10-10",
                      extra_body="| 2026-10-11 | in-progress | picked up AI-01 |\n")
        self.assertEqual(self.state()[0], PASS)
        self.q.ticket("TKT-0", status="done", verified="Checked.", opened="2026-09-01", closed="2026-10-20",
                      extra_body="| 2026-09-02 | in-progress | picked up AI-01 |\n")
        state, ev = self.state()
        self.assertEqual(state, FAIL)
        self.assertIn("state history row (2026-09-02) cites AI-01", ev[0])


class Backlog(QueueCase):
    """F-135L-256: ACTION-ITEMS ids are unique and every citation is a retro that exists."""

    def state(self, text):
        self.q.write("retros/ACTION-ITEMS.md", HEAD + text)
        return audit.check_backlog(self.q.root)

    def test_clean_backlog_passes(self):
        st, ev = self.state("- [x] **AI-01** · for: any · raised by: [r](TKT-1.md) · closed by: [r](TKT-1.md) · Done.\n")
        self.assertEqual(st, PASS, ev)

    def test_duplicate_id_fails(self):
        st, ev = self.state("- [ ] **AI-01** · for: any · raised by: [r](TKT-1.md) · One.\n"
                            "- [ ] **AI-01** · for: any · raised by: [r](TKT-1.md) · Two.\n")
        self.assertEqual(st, FAIL)
        self.assertIn("AI-01 appears on lines", ev[0])

    def test_closed_by_a_missing_retro_fails(self):
        st, ev = self.state("- [x] **AI-01** · for: any · raised by: [r](TKT-1.md) · closed by: [r](TKT-9.md) · Done.\n")
        self.assertEqual(st, FAIL)
        self.assertIn("TKT-9.md", ev[0])

    def test_checked_without_closed_by_is_a_fail_not_could_not_check(self):
        st, _ = self.state("- [x] **AI-01** · for: any · raised by: [r](TKT-1.md) · Done, no citation.\n")
        self.assertEqual(st, FAIL)

    def test_for_an_unknown_ticket_fails(self):
        st, _ = self.state("- [ ] **AI-01** · for: TKT-7 · raised by: [r](TKT-1.md) · Do it.\n")
        self.assertEqual(st, FAIL)

    def test_missing_or_empty_backlog_could_not_check(self):
        self.assertEqual(audit.check_backlog(self.q.root)[0], COULD_NOT_CHECK)
        self.assertEqual(self.state("No items yet.\n")[0], COULD_NOT_CHECK)


class LintOverall(unittest.TestCase):
    """F-135L-257: one artifact with no references does not sink a run where others passed."""

    def setUp(self):
        self.q = TempQueue()
        self.ref = chain("withref", ("trigger", "halt"), ("fetch", "retry", 3))
        self.ref["steps"][1]["params"] = {"q": "{{s0.id}}"}
        self.plain = chain("plain", ("trigger", "halt"), ("fetch", "retry", 3))

    def tearDown(self):
        self.q.cleanup()

    def test_pass_when_one_file_had_references_and_none_failed(self):
        self.q.flow(self.ref)
        self.q.flow(self.plain)
        code, text = run(self.q.root, "lint")
        self.assertEqual(code, 0, text)
        self.assertIn("could-not-check: integrations/plain.json", text)  # per-file state unchanged
        self.assertIn("overall: pass", text)

    def test_could_not_check_when_no_file_had_references(self):
        self.q.flow(self.plain)
        self.assertEqual(run(self.q.root, "lint")[0], 3)

    def test_unreadable_file_is_still_could_not_check(self):
        good = self.q.flow(self.ref)
        self.assertEqual(run(self.q.root, "lint", good, self.q.path("nope.json"))[0], 3)

    def test_broken_artifact_in_integrations_is_not_left_out(self):
        """F-135L-265: a bare `q lint` must read every *.json, not only the ones that load as flows."""
        self.q.flow(self.ref)
        self.q.write("integrations/broken.json", '{"steps": [')
        code, text = run(self.q.root, "lint")
        self.assertEqual(code, 3, text)
        self.assertIn("could-not-check: integrations/broken.json (not read)", text)

    def test_non_utf8_artifact_is_could_not_check_and_a_fail_still_shows(self):
        bad = chain("bad", ("trigger", "halt"), ("fetch", "retry", 3))
        bad["steps"][1]["params"] = {"q": "{{s0.id}} "}
        path = self.q.flow(bad)
        with open(self.q.path("integrations", "bin.json"), "wb") as fh:
            fh.write(b"\xff\xfe")
        code, text = run(self.q.root, "lint", path, self.q.path("integrations", "bin.json"))
        self.assertEqual(code, 1, text)
        self.assertIn("is not UTF-8 text", text)
        self.assertIn("overall: fail", text)

    def test_file_with_no_steps_is_not_read(self):
        self.q.flow(self.ref)
        self.q.write("integrations/notes.json", '{"name": "x"}')
        self.assertEqual(run(self.q.root, "lint")[0], 3)


class ContainedShapes(unittest.TestCase):
    """F-135L-258: a run inside a longer one with the same artifacts is dropped; one with more
    artifacts stays and the longer shape says it contains it."""

    def setUp(self):
        self.q = TempQueue()

    def tearDown(self):
        self.q.cleanup()

    def test_same_artifacts_dropped_more_artifacts_kept_and_named(self):
        long = (("trigger", "halt"), ("fetch", "retry", 3), ("transform", "halt"), ("write", "retry", 3))
        self.q.flow(chain("a", *long))
        self.q.flow(chain("b", *long))
        self.q.flow(chain("c", *long[:3]))
        flows, errors = load_dir(self.q.root)
        found, _ = shapes.detect(flows)
        labels = [s.label() for s in found]
        self.assertIn("trigger[halt] -> fetch[retry] -> transform[halt]", labels)  # in a, b and c
        self.assertNotIn("fetch[retry] -> transform[halt] -> write[retry]", labels)  # only a and b: inside the long one
        _, lines = shapes.report(flows, errors)
        self.assertIn("  contains shape 1, listed on its own because more artifacts show it.", lines)


class KbCopyAllowlist(unittest.TestCase):
    """F-135L-259: a ticket's SVG never reaches site/; the repo's own drawings and raster images do."""

    def test_svg_in_sources_is_skipped(self):
        q = TempQueue()
        try:
            q.write("tickets/INDEX.md", INDEX_MD)
            q.ticket("TKT-1")
            q.write("tickets/TKT-1/sources/evil.svg", "<svg><script>alert(1)</script></svg>")
            q.write("docs/img/loop.svg", "<svg></svg>")
            q.write("docs/img/shot.png", "png")
            dest = q.path("site")
            skipped = []
            kb.build(q.root, dest, skipped=skipped)
            self.assertFalse(os.path.exists(os.path.join(dest, "tickets", "TKT-1", "sources", "evil.svg")))
            self.assertTrue(os.path.exists(os.path.join(dest, "docs", "img", "loop.svg")))
            self.assertTrue(os.path.exists(os.path.join(dest, "docs", "img", "shot.png")))
            self.assertEqual(skipped, [os.path.join("tickets", "TKT-1", "sources", "evil.svg")])
            shutil.rmtree(dest)
            code, text = run(q.root, "kb")
            self.assertIn("skipped tickets/TKT-1/sources/evil.svg", text)
        finally:
            q.cleanup()

    def test_symlink_is_never_followed(self):
        """F-135L-264: a sources/ link named .png or .md must not pull an outside file into site/."""
        q = TempQueue()
        outside = TempQueue()
        try:
            q.write("tickets/INDEX.md", INDEX_MD)
            q.ticket("TKT-1")
            outside.write("secret.txt", "canary")
            q.write("tickets/TKT-1/sources/.keep", "kept\n")
            os.symlink(outside.path("secret.txt"), q.path("tickets", "TKT-1", "sources", "shot.png"))
            os.symlink(outside.path("secret.txt"), q.path("tickets", "TKT-1", "sources", "notes.md"))
            dest = q.path("site")
            skipped = []
            kb.build(q.root, dest, skipped=skipped)
            for name in ("shot.png", "notes.html"):
                self.assertFalse(os.path.exists(os.path.join(dest, "tickets", "TKT-1", "sources", name)), name)
            self.assertEqual(len(skipped), 2)
            shutil.rmtree(dest)
            code, text = run(q.root, "kb")
            self.assertIn("shot.png: a symbolic link can point outside the repo", text)
        finally:
            q.cleanup()
            outside.cleanup()


class RendererEdges(unittest.TestCase):
    """F-135L-260."""

    def test_comment_inside_fenced_code_is_shown(self):
        html, _ = markdown.render("a <!-- gone --> b\n\n```\n<!-- keep me -->\n```\n")
        self.assertIn("&lt;!-- keep me --&gt;", html)
        self.assertNotIn("gone", html)

    def test_parenthesis_inside_a_url(self):
        html = markdown.inline("see [w](https://example.com/Widget_(tool)) now")
        self.assertIn('href="https://example.com/Widget_(tool)"', html)
        self.assertIn("</a> now", html)

    def test_one_lesson_is_singular(self):
        q = TempQueue()
        try:
            q.write("tickets/INDEX.md", INDEX_MD)
            q.ticket("TKT-1", status="done", verified="Checked.", closed="2026-10-02")
            q.write("retros/TKT-1.md", retro("TKT-1", "2026-10-02"))
            q.write("retros/PATTERNS.md", "# P\n\n<!-- q:begin frequency -->\n<!-- q:end frequency -->\n")
            index.write(q.root)
            _, ev = audit.check_lessons_have_retros(q.root)
            self.assertEqual(ev, ["1 lesson, each backed by a retro file."])
        finally:
            q.cleanup()


class CycleTimeEdges(unittest.TestCase):
    """F-135L-261."""

    def setUp(self):
        self.q = TempQueue()

    def tearDown(self):
        self.q.cleanup()

    def timing(self, tid):
        return index.ticket_timing(find(self.q.root, tid))

    def test_done_ticket_without_a_done_row_uses_closed(self):
        self.q.ticket("TKT-1", status="done", verified="Checked.", opened="2026-10-01", due="2026-10-10")
        path = self.q.path("tickets", "TKT-1", "ticket.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read().replace("status: done", "status: done\nclosed: 2026-10-04")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.assertEqual(self.timing("TKT-1"), (3, "on time"))

    def test_reopened_ticket_uses_its_last_done_row(self):
        self.q.ticket("TKT-1", status="done", verified="Checked.", opened="2026-10-01", closed="2026-10-03",
                      due="2026-10-05", extra_body="| 2026-10-04 | in-progress | reopened |\n| 2026-10-08 | done | |\n")
        self.assertEqual(self.timing("TKT-1"), (7, "late by 3 days"))

    def test_reopened_and_still_open_has_no_cycle_time(self):
        self.q.ticket("TKT-1", status="in-progress", opened="2026-10-01", due="2026-10-05",
                      extra_body="| 2026-10-03 | done | |\n| 2026-10-04 | in-progress | reopened |\n")
        self.assertEqual(self.timing("TKT-1"), (None, "due 2026-10-05"))

    def test_done_with_no_date_anywhere_says_so(self):
        self.q.ticket("TKT-1", status="done", verified="Checked.", opened="2026-10-01", due="2026-10-05")
        self.assertEqual(self.timing("TKT-1"), (None, "no close date"))


if __name__ == "__main__":
    unittest.main()
