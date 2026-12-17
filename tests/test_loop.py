"""Tests for the learning loop: retros, index, patterns, backlog, clients, audit, lint, kb."""

import datetime as dt
import io
import os
import shutil
import unittest

from helpers import ROOT, TempQueue, chain, step

from tfk import audit, index, kb, lint, markdown, retros
from tfk.cli import main
from tfk.result import COULD_NOT_CHECK, FAIL, PASS, UsageError

INDEX_MD = "# Index\n\n<!-- q:begin index -->\n<!-- q:end index -->\n"
PATTERNS_MD = "# Patterns\n\n<!-- q:begin frequency -->\n<!-- q:end frequency -->\n\n## alpha\n\nA write-up.\n"


def run(root, *argv):
    out = io.StringIO()
    return main(["--root", root, *argv], out=out), out.getvalue()


def retro_text(tid, lesson="A lesson.", patterns=("alpha",)):
    pats = "".join(f"  - {p}\n" for p in patterns)
    return f"---\nticket: {tid}\ndate: 2026-10-09\nlesson: {lesson}\npatterns:\n{pats}---\n# Retro\n"


class LoopCase(unittest.TestCase):
    def setUp(self):
        self.q = TempQueue()
        self.q.write("tickets/INDEX.md", INDEX_MD)
        self.q.write("retros/PATTERNS.md", PATTERNS_MD)
        shutil.copyfile(os.path.join(ROOT, "retros", "TEMPLATE.md"), self.q.path("retros", "TEMPLATE.md"))
        self.q.ticket("TKT-1", status="done", verified="Checked.", closed="2026-10-08", due="2026-10-07",
                      client="acme", opened="2026-10-01")
        self.q.ticket("TKT-2", status="open", client="acme")

    def tearDown(self):
        self.q.cleanup()


class RetroTests(LoopCase):
    def test_scaffold_from_template(self):
        path = retros.scaffold(self.q.root, "TKT-1", today=dt.date(2026, 10, 9))
        text = self.q.read("retros/TKT-1.md")
        self.assertIn("ticket: TKT-1", text)
        self.assertIn("## Backlog check", text)
        self.assertEqual(retros.load(self.q.root, "TKT-1").ticket, "TKT-1")
        self.assertTrue(path.endswith("TKT-1.md"))
        with self.assertRaises(UsageError):
            retros.scaffold(self.q.root, "TKT-1")

    def test_refuses_open_ticket(self):
        self.assertEqual(run(self.q.root, "retro", "TKT-2")[0], 2)

    def test_retro_must_name_its_ticket_and_valid_patterns(self):
        self.q.write("retros/TKT-1.md", retro_text("TKT-9"))
        with self.assertRaises(UsageError):
            retros.load(self.q.root, "TKT-1")
        self.q.write("retros/TKT-1.md", retro_text("TKT-1", patterns=("Not A Slug",)))
        with self.assertRaises(UsageError):
            retros.load(self.q.root, "TKT-1")


class IndexTests(LoopCase):
    def test_no_retro_means_no_lesson_and_no_tags(self):
        index.write(self.q.root)
        rows = {r["id"]: r for r in index.parse_index(self.q.read("tickets/INDEX.md"))}
        self.assertEqual(rows["TKT-1"]["lesson"], index.NO_RETRO)
        self.assertEqual(rows["TKT-1"]["tags"], [])

    def test_tags_come_from_the_retro_and_patterns_mirror_the_index(self):
        self.q.write("retros/TKT-1.md", retro_text("TKT-1", patterns=("alpha", "beta")))
        index.write(self.q.root)
        rows = {r["id"]: r for r in index.parse_index(self.q.read("tickets/INDEX.md"))}
        self.assertEqual(rows["TKT-1"]["tags"], ["alpha", "beta"])
        self.assertIn("retros/TKT-1.md", rows["TKT-1"]["lesson"])
        freq = index.read_block(self.q.read("retros/PATTERNS.md"), "frequency")
        self.assertIn("[alpha](#alpha) | 1 |", freq)
        self.assertIn("[beta](#beta) | 1 |", freq)

    def test_check_reports_drift_then_passes(self):
        self.assertEqual(run(self.q.root, "index", "--check")[0], 1)
        self.assertEqual(run(self.q.root, "index")[0], 0)
        self.assertEqual(run(self.q.root, "index", "--check")[0], 0)
        self.assertEqual(index.write(self.q.root), [])  # second run writes nothing

    def test_missing_markers_is_a_usage_error(self):
        self.q.write("tickets/INDEX.md", "# Index\n")
        self.assertEqual(run(self.q.root, "index")[0], 2)

    def test_client_cycle_time_and_due_date(self):
        self.q.write("clients/acme.md", "# Acme\n\n<!-- q:begin tickets -->\n<!-- q:end tickets -->\n")
        table = index.client_table(self.q.root, "acme")
        self.assertIn("| 7 days | late by 1 day |", table)
        self.assertIn("| open | no due date |", table)
        self.assertIn("1 closed, 1 open. Median cycle time 7 days. 0 of 1", table)


class ActionItemTests(LoopCase):
    HEAD = "# Action items\n\n"

    def test_parse_open_and_closed(self):
        self.q.write("retros/ACTION-ITEMS.md", self.HEAD +
                     "- [ ] **AI-01** · for: TKT-2 · raised by: [r](TKT-1.md) · Do a thing.\n"
                     "- [x] **AI-02** · for: any, TKT-1 · raised by: [r](TKT-1.md) · closed by: [r](TKT-1.md) · Done.\n")
        items = retros.action_items(self.q.root)
        self.assertEqual([(a.id, a.done) for a in items], [("AI-01", False), ("AI-02", True)])
        self.assertEqual(items[1].applies_to, ["any", "TKT-1"])
        self.assertEqual(items[1].closed_by, "TKT-1.md")

    def test_checked_item_must_cite_closing_retro(self):
        self.q.write("retros/ACTION-ITEMS.md", self.HEAD +
                     "- [x] **AI-01** · for: any · raised by: [r](TKT-1.md) · Done with no citation.\n")
        with self.assertRaises(UsageError) as cm:
            retros.action_items(self.q.root)
        self.assertIn("closed by", str(cm.exception))


class AuditTests(LoopCase):
    def setUp(self):
        super().setUp()
        self.q.write("retros/TKT-1.md", retro_text("TKT-1"))
        self.q.write("README.md", "# R\n\n![loop](docs/loop.svg)\n\nIn words: it goes round.\n")
        self.q.write("retros/ACTION-ITEMS.md", "# Action items\n\n"
                     "- [ ] **AI-01** · for: TKT-2 · raised by: [TKT-1 retro](TKT-1.md) · Do a thing.\n")
        index.write(self.q.root)

    def states(self):
        return {name: state for name, state, _ in audit.run_all(self.q.root)}

    def test_clean_fixture_passes(self):
        self.assertEqual(set(self.states().values()), {PASS})
        self.assertEqual(run(self.q.root, "audit")[0], 0)

    def test_1_folder_without_index_row(self):
        self.q.ticket("TKT-3")
        self.assertEqual(audit.check_index_rows(self.q.root)[0], FAIL)

    def test_2_tag_without_section_and_section_without_tag(self):
        self.q.write("retros/TKT-1.md", retro_text("TKT-1", patterns=("gamma",)))
        index.write(self.q.root)
        state, ev = audit.check_pattern_anchors(self.q.root)
        self.assertEqual(state, FAIL)
        self.assertTrue(any("gamma" in e for e in ev))
        self.assertTrue(any("'alpha' is not a tag" in e for e in ev))

    def test_3_drawing_without_in_words(self):
        self.q.write("docs/notes.md", "Text.\n\n![flow](img/x.svg)\n\nA caption that is not it.\n")
        state, ev = audit.check_in_words(self.q.root)
        self.assertEqual(state, FAIL)
        self.assertIn("docs/notes.md line 3", ev[0])

    def test_3_no_drawings_could_not_check(self):
        os.remove(self.q.path("README.md"))
        self.assertEqual(audit.check_in_words(self.q.root)[0], COULD_NOT_CHECK)

    def test_4_secret_shapes(self):
        # Built from pieces so this test file never holds a credential-shaped string itself.
        samples = [
            "AK" + "IA" + "ABCDEFGHIJKLMNOP",
            "-----BEGIN RSA " + "PRIVATE KEY-----",
            "api_" + "key = " + "Zx9" * 6,
            "Authorization: Bear" + "er " + "q" * 24,
        ]
        for s in samples:
            with self.subTest(s=s[:12]):
                self.q.write("notes.txt", f"line one\n{s}\n")
                state, ev = audit.check_secrets(self.q.root)
                self.assertEqual(state, FAIL)
                self.assertIn("notes.txt line 2", ev[0])

    def test_5_lesson_without_retro(self):
        os.remove(self.q.path("retros", "TKT-1.md"))  # index still shows the lesson
        state, ev = audit.check_lessons_have_retros(self.q.root)
        self.assertEqual(state, FAIL)
        self.assertIn("TKT-1", ev[0])

    def test_missing_index_could_not_check(self):
        os.remove(self.q.path("tickets", "INDEX.md"))
        s = self.states()
        self.assertEqual(s["every ticket folder has an index row"], COULD_NOT_CHECK)
        self.assertEqual(audit.overall(audit.run_all(self.q.root)), COULD_NOT_CHECK)


class LintTests(unittest.TestCase):
    def flow(self, value):
        return chain("x", ("trigger", "halt"), ("fetch", "retry", 2)) | {
            "steps": [step("t", "trigger", next=["f"]), step("f", "fetch", "retry", 2, params={"id": value})]}

    def test_trailing_and_leading_whitespace_fail(self):
        for value, word in (("{{t.id}} ", "trailing"), (" {{t.id}}", "leading"), ("\t{{t.id}}\n", "leading and trailing")):
            with self.subTest(value=value):
                state, findings, refs = lint.check_data(self.flow(value))
                self.assertEqual((state, refs), (FAIL, 1))
                self.assertIn(word, findings[0])

    def test_clean_reference_passes(self):
        self.assertEqual(lint.check_data(self.flow("PO {{t.id}} ok"))[0], PASS)

    def test_whitespace_without_reference_is_not_this_bug(self):
        self.assertEqual(lint.check_data(self.flow("plain text "))[0], COULD_NOT_CHECK)

    def test_committed_before_artifact_fails_and_fixed_passes(self):
        before = os.path.join(ROOT, "tickets", "TKT-107", "sources", "invoice-approval.before.json")
        self.assertEqual(lint.check_file(before)[0], FAIL)
        self.assertEqual(lint.check_file(os.path.join(ROOT, "integrations", "invoice-approval.json"))[0], PASS)


class MarkdownTests(unittest.TestCase):
    def test_escapes_and_link_rules(self):
        html, title = markdown.render(
            "# T <b>\n\n<script>alert(1)</script>\n\n[x](javascript:alert(1)) [y](other.md#a) [z](https://e.example.com)\n\n"
            "![remote](https://e.example.com/p.png) ![local](img/a.svg)\n\n| a | b |\n|---|---|\n| <i> | `c` |\n"
        )
        self.assertEqual(title, "T <b>")
        self.assertNotIn("<script>", html)
        self.assertNotIn("<i>", html)
        self.assertNotIn("javascript:", html)
        self.assertIn('href="other.html#a"', html)
        self.assertIn('href="https://e.example.com"', html)
        self.assertNotIn('src="https://', html)
        self.assertIn('src="img/a.svg"', html)

    def test_comments_dropped_and_boxes_drawn(self):
        html, _ = markdown.render("<!-- hidden -->\n- [x] done\n- [ ] todo\n")
        self.assertNotIn("hidden", html)
        self.assertIn("☑", html)
        self.assertIn("☐", html)


class KbTests(LoopCase):
    def test_build_mirrors_folders_and_rewrites_links(self):
        self.q.write("retros/ACTION-ITEMS.md", "- [ ] **AI-01** · for: TKT-2 · raised by: [r](TKT-1.md) · <b>x</b>\n")
        index.write(self.q.root)
        dest = self.q.path("site")
        written, _ = kb.build(self.q.root, dest)
        self.assertGreater(written, 3)
        page = open(os.path.join(dest, "tickets", "INDEX.html"), encoding="utf-8").read()
        self.assertIn('href="TKT-1/ticket.html"', page)
        front = open(os.path.join(dest, "index.html"), encoding="utf-8").read()
        self.assertIn("Where you left off", front)
        self.assertIn("could not tell", front)  # the temp folder is not a git repo
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", front)
        self.assertEqual(kb.build(self.q.root, dest)[0], 0)  # second build writes nothing


class SampleLoopTests(unittest.TestCase):
    def test_committed_tables_are_current(self):
        self.assertEqual(index.write(ROOT, dry_run=True), [])

    def test_sample_counts(self):
        rows = index.parse_index(open(os.path.join(ROOT, "tickets", "INDEX.md"), encoding="utf-8").read())
        freq = {}
        for r in rows:
            for t in r["tags"]:
                freq[t] = freq.get(t, 0) + 1
        self.assertEqual(len(freq), 3)
        self.assertGreaterEqual(max(freq.values()), 3)
        items = retros.action_items(ROOT)
        self.assertEqual(sum(a.done for a in items), 2)

    def test_committed_repo_audits_clean(self):
        results = audit.run_all(ROOT)
        self.assertEqual(audit.overall(results), PASS, results)


if __name__ == "__main__":
    unittest.main()
