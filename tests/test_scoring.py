import unittest
from pathlib import Path

from support import ROOT

from config import default_config
from dedupe import apply_state, merge_candidates, merge_verified
from detect import detector_records
from score import (
    adjust_severity,
    candidate_to_finding,
    evidence_score,
    reviewer_confidence,
    validate_suggestion,
)
from common import fingerprint


def catalog_entry():
    return {"id": "CR-COR-001", "dimension": "correctness", "default_severity": "major"}


def candidate(**overrides):
    base = {
        "check_id": "CR-COR-001",
        "title": "Panic on a closed tab",
        "severity": "major",
        "confidence": 0.80,
        "dimension": "correctness",
        "location": {
            "file": "src/state.rs",
            "line_start": 120,
            "line_end": 120,
            "side": "RIGHT",
            "commit_sha": "2" * 40,
        },
        "code_quote": "let tab = &mut self.tabs[idx.unwrap()];",
        "explanation": "The lookup can return None for a tab closed earlier in the session, and unwrap panics.",
        "trigger_scenario": "activate_tab(closed_id) after the tab was closed leaves position() returning None.",
        "impact": "The application panics instead of reporting a missing tab.",
        "suggested_fix": {"summary": "Return an error with ok_or and propagate it.", "patch": None},
        "convention_citation": None,
        "verifier": {
            "outcome": "confirmed",
            "strength": 0.85,
            "evidence": "invariant",
            "notes": "Quote matches, line is new, trigger path exists, no guard, no tool duplicate, intent silent.",
        },
        "detected_by": ["correctness"],
        "created_at": "2026-01-01T00:00:00Z",
        "fingerprint": "",
        "finding_id": "",
        "blocking": False,
        "displayed": True,
    }
    base.update(overrides)
    return base


class ScoreTests(unittest.TestCase):
    def test_worked_example_reports_at_expected_confidence(self):
        item = candidate()
        item["fingerprint"] = fingerprint(item["check_id"], "src/state.rs", "impl BrowserState::activate_tab", item["code_quote"])
        context = {
            "config": default_config(),
            "tool_records": [
                {
                    "path": "src/state.rs",
                    "line_start": 120,
                    "line_end": 120,
                }
            ],
            "history": {
                "files": {
                    "src/state.rs": {
                        "last_change": "2026-01-01T00:00:00Z",
                        "fix_commits": [{"sha": "a" * 40, "subject": "fix: tab activation"}],
                    }
                }
            },
            "quote_matches": {item["fingerprint"]: True},
            "context_read": True,
            "degraded_files": [],
            "risk_by_path": {"src/state.rs": "high"},
            "risk_tier": "high",
            "confidence_floor": 0.65,
            "state": {},
            "duplicate_fingerprints": set(),
        }
        finding = candidate_to_finding(item, context, catalog_entry(), "2026-01-01T00:00:00Z")
        # The specification's prose example contains a 0.035 arithmetic slip;
        # this assertion follows the fixed equation: 0.85 * 0.90 = 0.765.
        self.assertAlmostEqual(0.765, finding["confidence"], places=4)
        self.assertFalse(finding["blocking"])

    def test_speculative_candidate_falls_below_floor(self):
        item = candidate(
            title="Possible race on the counter",
            dimension="concurrency",
            check_id="CR-CON-002",
            explanation="",
            impact="",
            trigger_scenario="Concurrent access might possibly interleave.",
        )
        context = {
            "config": default_config(),
            "tool_records": [],
            "history": {},
            "quote_matches": {fingerprint(item["check_id"], "src/state.rs", "file-root", item["code_quote"]): True},
            "context_read": True,
            "degraded_files": [],
            "risk_by_path": {},
            "risk_tier": "low",
            "confidence_floor": 0.65,
            "state": {},
            "duplicate_fingerprints": set(),
        }
        finding = candidate_to_finding(
            {**item, "fingerprint": fingerprint(item["check_id"], "src/state.rs", "file-root", item["code_quote"])},
            context,
            {"id": "CR-CON-002", "dimension": "concurrency", "default_severity": "major"},
            "2026-01-01T00:00:00Z",
        )
        self.assertLess(finding["confidence"], 0.65)

    def test_detector_finding_is_corroborated_without_external_tools(self):
        # A detector supplies its own static record. If that record is not fed
        # to the fusion score, the tool term is zero and every deterministic
        # finding lands below the confidence floor even though it is proven.
        item = candidate(
            check_id="CR-TST-001",
            dimension="test_adequacy",
            confidence=0.90,
            detected_by=["deterministic"],
            verifier={
                "outcome": "confirmed",
                "strength": 0.85,
                "evidence": "invariant",
                "notes": "Static detector matched the cited line.",
            },
        )
        item["fingerprint"] = fingerprint(
            item["check_id"], "src/state.rs", "file-root", item["code_quote"]
        )
        context = {
            "config": default_config(),
            "tool_records": detector_records([item]),
            "history": {},
            "quote_matches": {item["fingerprint"]: True},
            "context_read": True,
            "degraded_files": ["src/state.rs"],
            "risk_by_path": {},
            "risk_tier": "low",
            "confidence_floor": 0.65,
            "state": {},
            "duplicate_fingerprints": set(),
        }
        finding = candidate_to_finding(
            item,
            context,
            {"id": "CR-TST-001", "dimension": "test_adequacy", "default_severity": "minor"},
            "2026-01-01T00:00:00Z",
        )
        self.assertGreaterEqual(finding["confidence"], 0.65)

    def test_dimension_ceiling_caps_reviewer_confidence(self):
        self.assertEqual(0.60, reviewer_confidence({"dimension": "performance", "confidence": 0.99}))
        self.assertEqual(0.60, reviewer_confidence({"dimension": "correctness", "confidence": 0.99}, degraded=True))

    def test_data_loss_raises_severity_to_major(self):
        item = candidate(severity="minor", impact="This causes data loss on restart.")
        self.assertEqual("major", adjust_severity(item, catalog_entry()))

    def test_test_and_convention_findings_cap_at_minor(self):
        item = candidate(severity="major", check_id="CR-TST-001")
        self.assertEqual("minor", adjust_severity(item, {"default_severity": "major"}))
        item = candidate(severity="major", check_id="CR-CMP-001")
        self.assertEqual("minor", adjust_severity(item, {"default_severity": "major"}))

    def test_suggestion_must_be_one_hunk_with_context(self):
        finding = {
            "location": {"file": "src/lib.rs"},
            "suggested_fix": {
                "summary": "Fix it.",
                "patch": "--- a/src/lib.rs\n+++ b/src/lib.rs\n@@ -1,2 +1,2 @@\n-old\n+new\n",
            },
        }
        cleaned, error = validate_suggestion(finding)
        self.assertIsNotNone(error)
        self.assertIsNone(cleaned["suggested_fix"]["patch"])

    def test_merge_candidates_unions_reviewers(self):
        first = candidate(detected_by=["correctness"])
        second = candidate(detected_by=["error_concurrency"], severity="major")
        first["fingerprint"] = fingerprint("CR-COR-001", "src/state.rs", "file-root", first["code_quote"])
        second["fingerprint"] = first["fingerprint"]
        merged = merge_candidates([first, second])
        self.assertEqual(1, len(merged))
        self.assertEqual(["correctness", "error_concurrency"], merged[0]["detected_by"])

    def test_state_suppresses_unchanged_and_dismissed(self):
        item = candidate()
        item["fingerprint"] = fingerprint("CR-COR-001", "src/state.rs", "file-root", item["code_quote"])
        item["finding_id"] = "F-" + item["fingerprint"][7:19]
        state = {
            "findings": {
                item["fingerprint"]: {
                    "outcome": "dismissed",
                    "reason": "single-threaded callback",
                }
            }
        }
        kept, suppressed = apply_state([item], state)
        self.assertEqual([], kept)
        self.assertEqual("dismissed_previously", suppressed[0]["reason"])

    def test_merge_verified_keeps_strongest(self):
        first = candidate()
        second = candidate(severity="blocker", confidence=0.9)
        first["fingerprint"] = second["fingerprint"] = fingerprint(
            "CR-COR-001", "src/state.rs", "file-root", first["code_quote"]
        )
        first["finding_id"] = second["finding_id"] = "F-" + first["fingerprint"][7:19]
        merged = merge_verified([first, second])
        self.assertEqual(1, len(merged))
        self.assertEqual("blocker", merged[0]["severity"])


if __name__ == "__main__":
    unittest.main()
