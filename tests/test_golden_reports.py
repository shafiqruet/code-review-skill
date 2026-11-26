import unittest

from support import ROOT, make_report

from render_report import render_markdown, sarif_export, validate_report


class GoldenReportTests(unittest.TestCase):
    def test_rendered_report_matches_golden(self):
        report, manifest, triage = make_report()
        self.assertEqual([], validate_report(report))
        rendered = render_markdown(report, manifest, triage)
        golden = (ROOT / "examples" / "report.md").read_text(encoding="utf-8")
        self.assertEqual(golden, rendered)

    def test_example_json_matches_generated_report(self):
        report, _manifest, _triage = make_report()
        example = (ROOT / "examples" / "report.json").read_text(encoding="utf-8")
        import json

        self.assertEqual(report, json.loads(example))

    def test_rendering_is_byte_stable(self):
        report, manifest, triage = make_report()
        first = render_markdown(report, manifest, triage)
        second = render_markdown(report, manifest, triage)
        self.assertEqual(first, second)

    def test_sarif_maps_severities_and_fingerprints(self):
        report, _manifest, _triage = make_report()
        sarif = sarif_export(report)
        self.assertEqual("code-review", sarif["runs"][0]["tool"]["driver"]["name"])
        self.assertEqual(1, len(sarif["runs"][0]["results"]))
        self.assertEqual("warning", sarif["runs"][0]["results"][0]["level"])
        self.assertTrue(sarif["runs"][0]["results"][0]["partialFingerprints"]["primaryLocationLineHash"].startswith("sha256:"))
        self.assertTrue(sarif["runs"][0]["invocations"][0]["executionSuccessful"])


if __name__ == "__main__":
    unittest.main()
