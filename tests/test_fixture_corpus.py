"""The fixture corpus is the evidence that the check pack detects what it claims.

`--check` validates fixture *metadata* and never runs a detector, and the
language-binding suite exercises only the checks that ship base/head bindings.
Neither one proves that every check's detectors still fire on the failing side
of its own diff, land on the golden file/line/side, and stay quiet on the
passing side. This suite runs the real detectors over the whole corpus, so a
detector that goes silent fails CI instead of being noticed by a reader of the
report.
"""

from __future__ import annotations

import unittest

import support  # noqa: F401 - puts scripts/ on sys.path before fixture_run
import fixture_run


class FixtureCorpusTests(unittest.TestCase):
    """Run the detector corpus once and assert every claim it reports."""

    result: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.result = fixture_run.evaluate_all()

    def test_every_catalog_check_is_evaluated(self) -> None:
        self.assertTrue((support.ROOT / "checks" / "catalog.yaml").is_file())
        self.assertEqual(len(fixture_run.CATALOG["checks"]), self.result["checks"])
        evaluated = {entry["check_id"] for entry in self.result["results"]}
        catalog = {entry["id"] for entry in fixture_run.CATALOG["checks"]}
        self.assertEqual(catalog, evaluated)

    def test_every_failing_fixture_is_detected(self) -> None:
        silent = [
            entry["check_id"] for entry in self.result["results"] if not entry.get("detected")
        ]
        self.assertEqual([], silent, "checks whose failing fixture no longer fires")
        self.assertEqual(1.0, self.result["recall"])

    def test_no_detector_fires_on_a_passing_fixture(self) -> None:
        self.assertEqual(0, self.result["false_positives"])
        noisy = [
            entry["check_id"]
            for entry in self.result["results"]
            if entry.get("false_positives") or entry.get("cross_check_hits")
        ]
        self.assertEqual([], noisy, "checks firing outside their own fixture")

    def test_each_detection_cites_the_golden_location_and_quote(self) -> None:
        for entry in self.result["results"]:
            with self.subTest(check_id=entry["check_id"]):
                # `detected` means a hit matched the golden file, line, and side.
                self.assertIn(
                    entry["expected_line"],
                    entry.get("lines", []),
                    "detector fired away from the golden line",
                )
                self.assertTrue(
                    entry.get("quote_ok"),
                    "code quote does not match the claimed side of the diff",
                )


if __name__ == "__main__":
    unittest.main()