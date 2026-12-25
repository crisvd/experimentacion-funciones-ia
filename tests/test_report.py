import json
import unittest

from abtest import decision, report

COMMITTED = json.loads((report.REPORTS / "analysis.json").read_text(encoding="utf-8"))


class CompareTests(unittest.TestCase):
    def test_identical_reports_match(self):
        self.assertEqual(report.compare(COMMITTED, COMMITTED), [])

    def test_a_flipped_simulation_or_two_is_tolerated(self):
        other = json.loads(json.dumps(COMMITTED))
        other["pitfalls"]["peeking"]["null"]["peeking"] += 0.004
        self.assertEqual(report.compare(other, COMMITTED), [])

    def test_a_real_change_is_caught(self):
        other = json.loads(json.dumps(COMMITTED))
        other["pitfalls"]["peeking"]["null"]["peeking"] += 0.2
        self.assertEqual(len(report.compare(other, COMMITTED)), 1)

    def test_structural_changes_are_caught(self):
        other = json.loads(json.dumps(COMMITTED))
        other["pitfalls"]["extra"] = 1
        self.assertTrue(report.compare(other, COMMITTED))
        other = json.loads(json.dumps(COMMITTED))
        other["prereg"]["sha256"] = "0" * 64
        self.assertTrue(report.compare(other, COMMITTED))

    def test_rounding(self):
        self.assertEqual(report._round({"a": [0.123456789, 3, "x"]}), {"a": [0.1235, 3, "x"]})


class CommittedReportTests(unittest.TestCase):
    def test_report_was_made_under_the_current_frozen_plan(self):
        self.assertEqual(COMMITTED["prereg"]["sha256"], decision.prereg_hash())
        self.assertEqual(COMMITTED["heldout"]["prereg_sha256"], decision.prereg_hash())

    def test_markdown_is_the_rendering_of_the_json(self):
        md = (report.REPORTS / "analysis.md").read_text(encoding="utf-8")
        self.assertEqual(md.strip(), report.markdown(COMMITTED).strip())

    def test_markdown_has_every_section_and_no_missing_numbers(self):
        md = report.markdown(COMMITTED)
        for h in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "### 3.1", "### 3.9"):
            self.assertIn(h, md)
        for bad in ("nan", "None", "inf"):
            self.assertNotIn(bad, md)

    def test_heldout_numbers_tell_the_expected_story(self):
        w = COMMITTED["heldout"]["worlds"]
        self.assertEqual(w["null"]["ship"], 0.0)
        self.assertEqual(w["harmful"]["ship"], 0.0)
        self.assertGreater(w["effective"]["ship"], 0.8)
        self.assertEqual(COMMITTED["heldout"]["runs_per_world"], 200)


if __name__ == "__main__":
    unittest.main()
