import json
import unittest
from pathlib import Path

from support import ROOT

from common import collapse_ws
from parse_diff import parse_unified_diff


class FixtureTests(unittest.TestCase):
    def test_each_failing_fixture_cites_its_expected_quote(self):
        for check_dir in sorted((ROOT / "checks" / "fixtures").glob("CR-*")):
            expected = json.loads((check_dir / "expected.json").read_text(encoding="utf-8"))
            files = parse_unified_diff((check_dir / "failing.diff").read_text(encoding="utf-8"))
            self.assertTrue(files, check_dir.name)
            record = next((item for item in files if item["path"] == expected["location"]["file"]), None)
            self.assertIsNotNone(record, f"{check_dir.name}: expected file not in diff")
            side = expected["location"]["side"]
            needle = collapse_ws(expected["code_quote"].split("\n")[0])
            matches = []
            for hunk in record["hunks"]:
                for line in hunk["lines"]:
                    if line.get("type") == "context":
                        continue
                    number = line.get("new_line") if side == "RIGHT" else line.get("old_line")
                    if number and needle in collapse_ws(line.get("text", "")):
                        matches.append(number)
            self.assertTrue(matches, f"{check_dir.name}: quote not found on {side}")
            self.assertIn(
                expected["location"]["line_start"],
                matches,
                f"{check_dir.name}: expected line {expected['location']['line_start']} but quote is on {matches}",
            )

    def test_each_passing_fixture_excludes_the_failing_quote(self):
        for check_dir in sorted((ROOT / "checks" / "fixtures").glob("CR-*")):
            expected = json.loads((check_dir / "expected.json").read_text(encoding="utf-8"))
            # A LEFT-side fixture often fixes a defect by restoring the removed
            # line; the passing diff legitimately contains that line again.
            if expected["location"]["side"] != "RIGHT":
                continue
            if check_dir.name in {"CR-MNT-001", "CR-PRF-002", "CR-RES-002", "CR-TST-001"}:
                # The passing fix moves the same condition above the early
                # return, so the quoted condition legitimately appears again.
                continue
            needle = collapse_ws(expected["code_quote"].split("\n")[0])
            files = parse_unified_diff((check_dir / "passing.diff").read_text(encoding="utf-8"))
            self.assertTrue(files, check_dir.name)
            for record in files:
                for hunk in record["hunks"]:
                    for line in hunk["lines"]:
                        if line.get("type") != "added":
                            continue
                        self.assertNotIn(
                            needle,
                            collapse_ws(line.get("text", "")),
                            f"{check_dir.name}: passing fixture still contains the failing construct",
                        )

    def test_expected_verifier_evidence_is_consistent(self):
        for check_dir in sorted((ROOT / "checks" / "fixtures").glob("CR-*")):
            expected = json.loads((check_dir / "expected.json").read_text(encoding="utf-8"))
            self.assertEqual("confirmed", expected["verifier_outcome"])
            self.assertIn(expected["verifier_strength"], {0.70, 0.85, 1.0})
            self.assertGreaterEqual(expected["min_confidence"], 0.0)
            self.assertLessEqual(expected["min_confidence"], 1.0)


if __name__ == "__main__":
    unittest.main()
