import json
import tempfile
import unittest
from pathlib import Path

from support import make_branch_repo

from collect import gather
from config import default_config
from pipeline import _finish, main
from post_review import build_payload, post_review
from triage import triage


class FinishTests(unittest.TestCase):
    def _run(
        self,
        directory: str,
        severity: str = "blocker",
        candidates: bool = True,
        tool_output: bool = True,
        secret: str | None = None,
    ) -> tuple[int, Path, dict]:
        repo = Path(directory)
        shas = make_branch_repo(
            repo,
            "pub fn value() -> u32 { 1 }\n",
            "pub fn value() -> u32 { 1 }\n\npub fn double() -> u32 { 2 }\n",
            agents="# Rules\n\n- Never use unwrap in library code.\n",
        )
        config = default_config()
        target = {
            "kind": "branch",
            "base": shas["base"],
            "head": shas["head"],
            "path_filters": [],
            "linked_issues": [],
        }
        gathered = gather(repo, config, target=target)
        run_dir = Path(gathered["run_dir"])
        from triage import triage as triage_fn

        triage_value = triage_fn(
            gathered["files"], gathered["commits"], gathered["meta"], gathered["conventions"], config, {}
        )
        (run_dir / "triage.json").write_text(json.dumps(triage_value), encoding="utf-8")
        tool_record = {
            "tool": "clippy",
            "rule_id": "clippy::unwrap_used",
            "path": "src/lib.rs",
            "line_start": 3,
            "line_end": 3,
            "severity_raw": "warning",
            "message": "used unwrap",
            "in_diff": True,
            "tool_exit": "findings",
            "fingerprint": "sha256:" + "a" * 64,
        }
        if tool_output:
            (run_dir / "tool-output.json").write_text(
                json.dumps(
                    {
                        "tools": [{"name": "clippy@.", "version": "1", "status": "ok"}],
                        "records": [tool_record],
                        "tests": {"ran": False, "passed": 0, "failed": 0, "skipped": 0, "note": "disabled"},
                    }
                ),
                encoding="utf-8",
            )
        candidate = {
            "check_id": "CR-COR-001",
            "title": "Panic on a closed tab",
            "severity": severity,
            "confidence": 0.95,
            "dimension": "correctness",
            "location": {
                "file": "src/lib.rs",
                "line_start": 3,
                "line_end": 3,
                "side": "RIGHT",
                "commit_sha": shas["head"],
            },
            "code_quote": "pub fn double() -> u32 { 2 }",
            "explanation": "The lookup can return None for a closed tab.",
            "trigger_scenario": "activate_tab(closed_id) after the tab was closed leaves position() returning None.",
            "impact": "The process panics instead of returning a missing-tab error.",
            "suggested_fix": {"summary": "Return an error with ok_or and propagate it.", "patch": None},
            "convention_citation": None,
            "verifier": {
                "outcome": "confirmed",
                "strength": 1.0,
                "evidence": "reproduction",
                "notes": "Reproduced the panic in a focused test.",
            },
            "detected_by": ["correctness"],
            "created_at": "2026-01-01T00:00:00Z",
            "fingerprint": "",
            "finding_id": "",
            "blocking": False,
            "displayed": True,
        }
        if secret:
            candidate["explanation"] = f'{candidate["explanation"]} api_key = "{secret}"'
        candidates_file = Path(directory) / "candidates.json"
        candidates_file.write_text(json.dumps([candidate]), encoding="utf-8")
        code = _finish(
            repo,
            run_dir,
            config,
            candidates_file if candidates else None,
            auto_verify=False,
            explain=False,
            allow_exec=False,
        )
        report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
        return code, run_dir, report

    def test_confirmed_blocker_exits_one_and_is_blocking(self):
        with tempfile.TemporaryDirectory() as directory:
            code, run_dir, report = self._run(directory, severity="blocker")
            self.assertEqual(1, code)
            self.assertEqual("needs-human-attention", report["verdict"])
            self.assertTrue(report["findings"][0]["blocking"])
            self.assertTrue((run_dir / "report.md").exists())

    def test_non_blocking_major_exits_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            code, _run_dir, report = self._run(directory, severity="major")
            self.assertEqual(0, code)
            self.assertEqual("needs-changes", report["verdict"])
            self.assertFalse(report["findings"][0]["blocking"])

    def test_blocker_is_withheld_from_posting_until_approved(self):
        with tempfile.TemporaryDirectory() as directory:
            _code, run_dir, report = self._run(directory, severity="blocker")
            changed = {"src/lib.rs": {3}}
            withheld = post_review(report, Path(directory), run_dir, changed_lines=changed, dry_run=True)
            self.assertFalse(withheld["posted"])
            self.assertIn("human approval", withheld["reason"])
            payload = build_payload(report, changed)
            self.assertEqual("COMMENT", payload["event"])
            self.assertTrue(payload["body"])
            self.assertGreaterEqual(len(payload["comments"]), 1)

    def test_detector_finding_survives_finish_without_model_candidates(self):
        # The deterministic layer must reach the report even when the host
        # model supplied nothing. The head adds a public Rust function with no
        # test, which CR-TST-001 detects directly.
        with tempfile.TemporaryDirectory() as directory:
            _code, _run_dir, report = self._run(directory, candidates=False, tool_output=False)
            detected = [item for item in report["findings"] if item["check_id"] == "CR-TST-001"]
            self.assertTrue(detected, "detector candidate was dropped before the report")
            self.assertIn("deterministic", detected[0]["detected_by"])
            # With no external tool the detector must still clear the floor.
            self.assertGreaterEqual(detected[0]["confidence"], 0.65)

    def test_partial_finish_names_the_missing_reviewer_coverage(self):
        # A detector-only run has no reviewer responses. The report must say
        # that is why coverage is incomplete, and must not claim a chunk was
        # reviewed when nothing came back.
        with tempfile.TemporaryDirectory() as directory:
            _code, run_dir, report = self._run(directory, candidates=False, tool_output=False)
            self.assertTrue(report["partial"])
            rendered = (run_dir / "report.md").read_text(encoding="utf-8")
            self.assertIn("no reviewer candidates were supplied", rendered)
            self.assertNotIn("budget cap", rendered)
            self.assertIn("Reviewed 0 of ", rendered)
            triage_value = json.loads((run_dir / "triage.json").read_text(encoding="utf-8"))
            self.assertEqual(0, triage_value["coverage"]["calls_returned"])
            self.assertEqual(0, triage_value["coverage"]["chunks_reviewed"])

    def test_secret_is_redacted_and_counted_end_to_end(self):
        key = "AKIA" + "ABCDEFGHIJKLMNOP"
        with tempfile.TemporaryDirectory() as directory:
            _code, run_dir, report = self._run(directory, severity="minor", secret=key)
            rendered = (run_dir / "report.md").read_text(encoding="utf-8")
            manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn(key, rendered, "secret leaked into the Markdown report")
            self.assertNotIn(key, json.dumps(report), "secret leaked into report.json")
            self.assertGreaterEqual(manifest.get("secrets_redacted", 0), 1)
            self.assertIn(f"{manifest['secrets_redacted']} secrets redacted.", rendered)

    def test_cli_finish_missing_run_returns_two(self):
        with tempfile.TemporaryDirectory() as directory:
            code = main(
                [
                    "finish",
                    "--repo",
                    directory,
                    "--run",
                    "2026-01-01T00-00-00Z-abcdef0",
                ]
            )
            self.assertEqual(2, code)


if __name__ == "__main__":
    unittest.main()
