import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import init_repo, write

from audit import build_audit_report, hotspot_scores, inventory, render_audit_markdown, run_audit
from config import default_config
from validate import validate_named


class AuditTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        init_repo(self.repo)
        write(self.repo / "src/lib.rs", "pub fn value() -> u32 { 1 }\n")
        write(self.repo / "src/other.rs", "pub fn other() -> u32 { 2 }\n")
        write(self.repo / "README.md", "# Demo\n")
        import subprocess

        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=self.repo, check=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_inventory_excludes_docs_from_source_count(self):
        inv = inventory(self.repo)
        self.assertEqual(2, inv["source_files"])
        self.assertIn("src/lib.rs", [item["path"] for item in inv["files"] if item["source"]])

    def test_inventory_skips_ephemeral_and_local_directories(self):
        for rel in (
            ".scratch/smoke/app.py",
            ".claude/skills/code-review/scripts/pipeline.py",
            ".pytest_cache/cache.py",
            ".venv/lib/site.py",
            "node_modules/pkg/index.js",
        ):
            write(self.repo / rel, "print('ignored')\n")
        inv = inventory(self.repo)
        paths = {item["path"] for item in inv["files"]}
        for rel in (
            ".scratch/smoke/app.py",
            ".claude/skills/code-review/scripts/pipeline.py",
            ".pytest_cache/cache.py",
            ".venv/lib/site.py",
            "node_modules/pkg/index.js",
        ):
            self.assertNotIn(rel, paths)
        self.assertEqual(2, inv["source_files"])

    def test_hotspot_marks_covered_source_without_test_gap(self):
        write(self.repo / "tests/test_lib.py", "def test_value():\n    assert True\n")
        inv = inventory(self.repo)
        ranked = {item["path"]: item for item in hotspot_scores(self.repo, inv)}
        self.assertEqual(0.0, ranked["src/lib.rs"]["signals"]["test_gap"])
        self.assertEqual(1.0, ranked["src/other.rs"]["signals"]["test_gap"])

    def test_hotspots_are_deterministic_and_ranked(self):
        inv = inventory(self.repo)
        first = hotspot_scores(self.repo, inv)
        second = hotspot_scores(self.repo, inv)
        self.assertEqual(first, second)
        self.assertEqual(sorted([item["score"] for item in first], reverse=True), [item["score"] for item in first])

    def test_empty_audit_report_validates_and_renders(self):
        result = run_audit(self.repo, default_config(), limit=10)
        report = build_audit_report(
            self.repo,
            result["inventory"],
            result["hotspots"],
            [],
            result["run_id"],
        )
        self.assertEqual([], validate_named(report, "audit-report-1.0.json"))
        markdown = render_audit_markdown(report, result["hotspots"])
        self.assertIn("# Codebase audit", markdown)
        self.assertIn("## Improvement roadmap", markdown)

    def test_hotspot_scoring_does_not_shell_out_per_file(self):
        from unittest import mock

        inv = inventory(self.repo)
        with mock.patch(
            "audit.git", return_value=mock.Mock(returncode=0, stdout="")
        ) as fake_git:
            ranked = hotspot_scores(self.repo, inv)
        self.assertEqual(2, len(ranked))
        self.assertLessEqual(fake_git.call_count, 2)

    def test_invalid_time_budget_is_rejected_by_cli(self):
        from pipeline import main

        code = main(["audit", "--repo", str(self.repo), "--time", "soon"])
        self.assertEqual(2, code)

    def test_budget_hit_is_reported(self):
        result = run_audit(self.repo, default_config(), limit=1)
        self.assertTrue(result["budget_hit"])
        self.assertEqual(1, len(result["hotspots"]))

    def test_audit_format_controls_written_artifacts(self):
        from pipeline import main

        with tempfile.TemporaryDirectory() as output:
            code = main(
                [
                    "audit",
                    "--repo",
                    str(self.repo),
                    "--output-dir",
                    output,
                    "--format",
                    "markdown",
                ]
            )
            self.assertEqual(0, code)
            run_dir = next(Path(output).iterdir())
            self.assertTrue((run_dir / "AUDIT_REPORT.md").exists())
            self.assertFalse((run_dir / "audit-report.json").exists())

    def test_audit_scores_confirmed_candidate_with_matching_quote(self):
        from pipeline import main

        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, check=True, capture_output=True, text=True
        ).stdout.strip()
        candidate = {
            "check_id": "CR-COR-001",
            "title": "Unchecked Option dereference",
            "severity": "major",
            "confidence": 0.90,
            "dimension": "correctness",
            "location": {
                "file": "src/lib.rs",
                "line_start": 1,
                "line_end": 1,
                "side": "RIGHT",
                "commit_sha": head,
            },
            "code_quote": "pub fn value() -> u32 { 1 }",
            "explanation": "The function returns a constant that can be wrong for callers.",
            "trigger_scenario": "Call value() after the configuration changes and the result is stale.",
            "impact": "Callers receive an incorrect value without an error.",
            "suggested_fix": {"summary": "Read the current configuration instead of a constant.", "patch": None},
            "verifier": {
                "outcome": "confirmed",
                "strength": 0.85,
                "evidence": "invariant",
                "notes": "Quote matches the cited line and the trigger is reachable.",
            },
            "detected_by": ["correctness"],
        }
        candidates_dir = self.repo / "candidates"
        candidates_dir.mkdir()
        write(candidates_dir / "c01.json", json.dumps(candidate))
        with tempfile.TemporaryDirectory() as output:
            code = main(
                [
                    "audit",
                    "--repo",
                    str(self.repo),
                    "--candidates",
                    str(candidates_dir),
                    "--output-dir",
                    output,
                    "--format",
                    "json",
                ]
            )
            self.assertEqual(0, code)
            run_dir = next(Path(output).iterdir())
            report = json.loads((run_dir / "audit-report.json").read_text())
        self.assertEqual(1, len(report["findings"]))
        self.assertGreater(report["findings"][0]["confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
