"""Attack tests from an independent verification pass.

Each test pins one defect that the first test suite missed. They fail on the
code before the fix and pass after it.
"""

import io
import os
import shutil
import unittest

from helpers import ROOT, TempQueue

from tfk import audit, kb, lab, markdown, tickets
from tfk.cli import main
from tfk.result import FAIL, PASS, UsageError

INDEX_MD = "# Index\n\n<!-- q:begin index -->\n<!-- q:end index -->\n"
PATTERNS_MD = ("# Patterns\n\n<!-- q:begin frequency -->\n<!-- q:end frequency -->\n\n"
               "## alpha\n\nA write-up.\n\n## beta\n\nAnother.\n")


def run(root, *argv):
    out = io.StringIO()
    return main(["--root", root, *argv], out=out), out.getvalue()


class BackslashUrls(unittest.TestCase):
    """Browsers read '\\' as '/', so '/\\host/x' is a link to another host."""

    def test_markdown_link_with_backslash_is_not_a_link(self):
        for url in ("/\\evil.example/p", "\\\\evil.example\\p", "a\\b.md"):
            html = markdown.inline(f"[x]({url})")
            self.assertNotIn("<a ", html, url)

    def test_markdown_image_with_backslash_is_not_loaded(self):
        for url in ("/\\evil.example/p.png", "\\\\evil.example\\p.png"):
            html = markdown.inline(f"![i]({url})")
            self.assertNotIn("<img", html, url)
            self.assertIn("image not loaded", html)

    def test_plain_relative_links_still_work(self):
        self.assertIn('<a href="a.html">', markdown.inline("[x](a.md)"))
        self.assertIn('<img src="img/p.png"', markdown.inline("![i](img/p.png)"))

    def test_lab_tracker_link_with_backslash_is_not_linked(self):
        self.assertIsNone(lab.safe_href("https://good.example\\@evil.example/"))
        self.assertEqual(lab.safe_href("https://tracker.example.com/A-1"), "https://tracker.example.com/A-1")


class RendererAlwaysAdvances(unittest.TestCase):
    """A '|' line with no separator under it used to hang `q kb` forever."""

    @staticmethod
    def render_or_fail(text):
        """Render with a 2-second alarm, so a regression fails the test instead of hanging the suite."""
        import signal

        def boom(*_):
            raise TimeoutError(f"render did not finish: {text!r}")

        old = signal.signal(signal.SIGALRM, boom)
        signal.alarm(2)
        try:
            return markdown.render(text)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)

    def test_every_line_start_terminates(self):
        starts = ["|", "| a |", "|x", ">", "#", "####### x", "-", "*", "1.", "```", "<!--", "  |", "-->"]
        for a in starts:
            for b in starts:
                self.render_or_fail(f"{a}\n{b}\ntext\n")

    def test_lone_pipe_row_is_a_paragraph(self):
        html, _ = self.render_or_fail("| a | b |\n| bad | row |\n")
        self.assertIn("<p>| a | b |</p>", html)


class GuardrailCase(unittest.TestCase):
    def setUp(self):
        self.q = TempQueue()
        self.q.write("tickets/INDEX.md", INDEX_MD)
        self.q.write("retros/PATTERNS.md", PATTERNS_MD)
        shutil.copyfile(os.path.join(ROOT, "retros", "TEMPLATE.md"), self.q.path("retros", "TEMPLATE.md"))
        self.q.ticket("TKT-1", status="done", verified="Checked.", closed="2026-10-03")
        self.q.ticket("TKT-2", status="done", verified="Checked.", closed="2026-10-04")
        self.q.write("retros/TKT-1.md", "---\nticket: TKT-1\ndate: 2026-10-03\nlesson: L1\npatterns:\n  - alpha\n---\n# R\n")
        self.q.write("retros/TKT-2.md", "---\nticket: TKT-2\ndate: 2026-10-04\nlesson: L2\npatterns:\n  - beta\n---\n# R\n")
        self.assertEqual(run(self.q.root, "index")[0], 0)
        self.index = self.q.read("tickets/INDEX.md")

    def tearDown(self):
        self.q.cleanup()

    def check5(self):
        return audit.check_lessons_have_retros(self.q.root)

    def test_clean_index_passes(self):
        self.assertEqual(self.check5()[0], PASS)

    def test_tag_the_retro_does_not_name_fails(self):
        # PATTERNS.md has a 'beta' section, so check 2 cannot see this. Check 5 must.
        self.q.write("tickets/INDEX.md", self.index.replace(
            "[alpha](../retros/PATTERNS.md#alpha)",
            "[alpha](../retros/PATTERNS.md#alpha), [beta](../retros/PATTERNS.md#beta)"))
        state, ev = self.check5()
        self.assertEqual(state, FAIL)
        self.assertIn("beta", " ".join(ev))
        self.assertEqual(audit.check_pattern_anchors(self.q.root)[0], PASS)

    def test_hand_edited_lesson_fails(self):
        self.q.write("tickets/INDEX.md", self.index.replace("[L1]", "[A lesson nobody wrote]"))
        self.assertEqual(self.check5()[0], FAIL)


class PipeInClient(unittest.TestCase):
    def test_client_with_a_pipe_keeps_the_index_readable(self):
        q = TempQueue()
        try:
            q.write("tickets/INDEX.md", INDEX_MD)
            q.write("retros/PATTERNS.md", PATTERNS_MD)
            q.ticket("TKT-1", client="a|b")
            self.assertEqual(run(q.root, "index")[0], 0)
            self.assertEqual(run(q.root, "index", "--check")[0], 0)
            self.assertEqual(audit.check_index_rows(q.root)[0], PASS)
        finally:
            q.cleanup()


class KbWithoutIndex(unittest.TestCase):
    def test_missing_index_is_a_usage_error_not_a_traceback(self):
        q = TempQueue()
        try:
            with self.assertRaises(UsageError):
                kb.build(q.root)
            self.assertEqual(run(q.root, "kb")[0], 2)
        finally:
            q.cleanup()


class UnclosedHint(unittest.TestCase):
    def test_unclosed_comment_does_not_count_as_verification(self):
        self.assertFalse(tickets.section_has_content("<!-- The check you ran"))
        self.assertFalse(tickets.section_has_content("<!-- a --> <!-- b"))
        self.assertTrue(tickets.section_has_content("Ran it. <!-- note"))

    def test_close_refuses_unclosed_hint(self):
        q = TempQueue()
        try:
            q.ticket("TKT-1", verified="<!-- The check you ran and what it showed.")
            self.assertEqual(run(q.root, "close", "TKT-1")[0], 1)
        finally:
            q.cleanup()


class SecretShapes(unittest.TestCase):
    # Built from pieces so this file never holds a whole credential shape.
    CAUGHT = [
        "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dc",
        "AI" + "za" + "SyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY",
        "github" + "_pat_" + "11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz0123456789ABCD",
        "gl" + "pat-" + "xxxxxxxxxxxxxxxxxxxx",
        "ey" + "JhbGciOiJIUzI1NiJ9." + "ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N",
        "https://admin:" + "hunter2hunter2" + "@db.example.com/x",
        "aws_secret" + "_access_key = " + "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEX",
        "Authorization: Basic " + "YWRtaW46aHVudGVyMmh1bnRlcjI=",
        "client_secret" + "=" + "8Q~abcdefghijklmnopqrstuvwxyz0123456",
    ]
    PROSE = [
        "The token: a value sent in the header.",
        "Use a bearer token in the header for this request.",
        "The password reset flow is documented here.",
    ]

    def test_common_shapes_are_caught(self):
        for s in self.CAUGHT:
            self.assertTrue(any(rx.search(s) for _, rx in audit.SECRET_PATTERNS), s[:20])

    def test_prose_does_not_trip(self):
        for s in self.PROSE:
            self.assertFalse(any(rx.search(s) for _, rx in audit.SECRET_PATTERNS), s)

    def test_pass_evidence_says_it_is_not_proof(self):
        q = TempQueue()
        try:
            q.write("notes.md", "nothing here\n")
            state, ev = audit.check_secrets(q.root)
            self.assertEqual(state, PASS)
            self.assertIn("not proof", ev[0])
        finally:
            q.cleanup()


class NotUtf8(unittest.TestCase):
    def test_non_utf8_files_exit_2_without_a_traceback(self):
        q = TempQueue()
        try:
            q.write("tickets/INDEX.md", INDEX_MD)
            q.write("retros/PATTERNS.md", PATTERNS_MD)
            q.ticket("TKT-1")
            with open(q.path("tickets", "TKT-1", "analysis.md"), "wb") as fh:
                fh.write(b"\xff\xfe")
            self.assertEqual(run(q.root, "kb")[0], 2)
            with open(q.path("tickets", "TKT-1", "ticket.md"), "wb") as fh:
                fh.write(b"\xff\xfe")
            for cmd in ("list", "index", "lab"):
                self.assertEqual(run(q.root, cmd)[0], 2, cmd)
        finally:
            q.cleanup()


if __name__ == "__main__":
    unittest.main()
