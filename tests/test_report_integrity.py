"""Report integrity: a report must describe its own coverage and defenses truthfully.

Three claims in the Markdown render used to be hardcoded rather than measured:

* the verdict reason blamed a budget cap for *any* partial run, even when the
  real cause was missing reviewer coverage;
* the chunk line guessed how many chunks were reviewed by subtracting one;
* the security line printed `0 secrets redacted` regardless of how many
  redactions `redact_structure` had actually performed.

Each is asserted here against the rendered text, so the report cannot quietly
start overstating what it reviewed or understating what it redacted.
"""

from __future__ import annotations

import copy
import unittest

from support import make_report  # noqa: I001 - puts scripts/ on sys.path first
from render_report import render_markdown, verdict_reason

REVIEWER_GAP = {
    "phase": "review",
    "code": "reviewer_error",
    "message": "no reviewer candidates were supplied; report cannot claim complete coverage",
    "retryable": False,
}
BUDGET_GAP = {
    "phase": "triage",
    "code": "reviewer_error",
    "message": "only 1 of 6 reviewer call(s) returned coverage",
    "retryable": False,
}
AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


class VerdictReasonTests(unittest.TestCase):
    def _partial(self, errors: list[dict]) -> dict:
        report, _manifest, _triage = make_report()
        partial = copy.deepcopy(report)
        partial["partial"] = True
        partial["errors"] = copy.deepcopy(errors)
        return partial

    def test_partial_run_names_the_reviewer_gap(self) -> None:
        reason = verdict_reason(self._partial([REVIEWER_GAP]))
        self.assertIn("no reviewer candidates were supplied", reason)
        self.assertNotIn("budget cap", reason)

    def test_partial_run_names_a_thin_reviewer_response(self) -> None:
        reason = verdict_reason(self._partial([BUDGET_GAP]))
        self.assertIn("only 1 of 6 reviewer call(s) returned coverage", reason)
        self.assertNotIn("budget cap", reason)

    def test_partial_run_blames_the_budget_only_when_no_cause_is_recorded(self) -> None:
        reason = verdict_reason(self._partial([]))
        self.assertEqual("coverage is incomplete; a budget cap stopped the run", reason)

    def test_complete_run_is_not_blamed(self) -> None:
        report, _manifest, _triage = make_report()
        self.assertNotIn("budget cap", verdict_reason(report))
        self.assertNotIn("coverage is incomplete", verdict_reason(report))


class ChunkCoverageTests(unittest.TestCase):
    def _render(self, triage: dict) -> str:
        report, manifest, _triage = make_report()
        return render_markdown(report, manifest, triage)

    def test_chunk_line_uses_the_measured_coverage(self) -> None:
        _report, _manifest, triage = make_report()
        triage = copy.deepcopy(triage)
        triage["chunks"] = [
            {"chunk_id": "c01", "files": ["src/lib.rs"]},
            {"chunk_id": "c02", "files": ["src/other.rs"]},
            {"chunk_id": "c03", "files": ["src/more.rs"]},
        ]
        triage["coverage"] = {"calls_expected": 3, "calls_returned": 1, "chunks_reviewed": 1}
        rendered = self._render(triage)
        self.assertIn("Reviewed 1 of 3 chunks", rendered)

    def test_chunk_line_reports_zero_when_no_reviewer_returned(self) -> None:
        _report, _manifest, triage = make_report()
        triage = copy.deepcopy(triage)
        triage["coverage"] = {"calls_expected": 3, "calls_returned": 0, "chunks_reviewed": 0}
        rendered = self._render(triage)
        self.assertIn("Reviewed 0 of 1 chunks", rendered)


class RedactionCountTests(unittest.TestCase):
    def test_secret_is_redacted_and_counted(self) -> None:
        report, manifest, triage = make_report(secret=f'api_key = "{AWS_KEY}"')
        rendered = render_markdown(report, manifest, triage)

        self.assertGreaterEqual(
            manifest.get("secrets_redacted", 0),
            1,
            "a redaction was performed but not counted",
        )
        self.assertNotIn(AWS_KEY, rendered, "a secret survived into the report")
        self.assertIn("[REDACTED:", rendered)
        self.assertIn(f"{manifest['secrets_redacted']} secrets redacted.", rendered)

    def test_report_without_secrets_counts_zero(self) -> None:
        report, manifest, triage = make_report()
        rendered = render_markdown(report, manifest, triage)
        self.assertEqual(0, manifest.get("secrets_redacted"))
        self.assertIn("0 secrets redacted.", rendered)


if __name__ == "__main__":
    unittest.main()