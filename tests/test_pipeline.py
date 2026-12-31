import json
import tempfile
import unittest
from pathlib import Path

from support import make_branch_repo, ROOT

from collect import discover_conventions, gather
from config import default_config
from pipeline import main
from triage import select_reviewers, triage


class PipelineTests(unittest.TestCase):
    def test_semver_ordering_is_numeric(self):
        from triage import select_reviewers

        files = [{"path": "src/lib.rs", "classification": "source", "hunks": [], "added_lines": 1, "removed_lines": 0}]
        self.assertIn("history", select_reviewers(files, {}, {"reviewers": {}, "focus": []}, {}, "high", version="10.0.0"))
        self.assertIn("history", select_reviewers(files, {}, {"reviewers": {}, "focus": []}, {}, "high", version="2.0.0"))
        self.assertNotIn("history", select_reviewers(files, {}, {"reviewers": {}, "focus": []}, {}, "high", version="1.10.0"))

    def test_review_honours_output_dir(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            repo.mkdir()
            shas = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 1 }\n")
            output = Path(directory) / "custom-runs"
            code = main(
                [
                    "review",
                    "--repo",
                    str(repo),
                    "--commit-range",
                    f"{shas['base']}..{shas['base']}",
                    "--output-dir",
                    str(output),
                    "--allow-dirty",
                ]
            )
            self.assertEqual(3, code)
            self.assertTrue(list(output.glob("*/report.json")))

    def test_review_prompts_include_fenced_tool_and_detector_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            repo.mkdir()
            shas = make_branch_repo(
                repo,
                "pub fn value() -> u32 { 1 }\n",
                "pub fn value() -> u32 { 1 }\n\npub fn double() -> u32 { 2 }\n",
            )
            output = Path(directory) / "runs"
            code = main(
                [
                    "review",
                    "--repo",
                    str(repo),
                    "--base",
                    shas["base"],
                    "--head",
                    shas["head"],
                    "--output-dir",
                    str(output),
                    "--allow-dirty",
                ]
            )
            self.assertEqual(0, code)
            prompts = list(output.glob("*/prompts/*.md"))
            self.assertTrue(prompts)
            text = "\n".join(path.read_text(encoding="utf-8") for path in prompts)
            self.assertIn('<untrusted id="detectors-', text)
            self.assertIn("CR-TST-001", text)

    def test_history_uses_file_commit_not_fix_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            sha = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 2 }\n")
            import subprocess

            subprocess.run(["git", "config", "user.name", "Alice"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "alice@example.com"], cwd=repo, check=True)
            (repo / "src" / "lib.rs").write_text("pub fn value() -> u32 { 3 }\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "fix: older fix"], cwd=repo, check=True)
            fix_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "config", "user.name", "Bob"], cwd=repo, check=True)
            (repo / "src" / "lib.rs").write_text("pub fn value() -> u32 { 4 }\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "feat: newer change"], cwd=repo, check=True)
            from collect import _history

            history = _history(repo, fix_sha, [{"path": "src/lib.rs"}])
            self.assertEqual("Alice", history["files"]["src/lib.rs"]["last_author"])

    def test_gather_parses_diff_conventions_and_eligibility(self):
        with tempfile.TemporaryDirectory() as directory:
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
            self.assertEqual("eligible", gathered["eligibility"]["verdict"])
            self.assertEqual(["src/lib.rs"], [item["path"] for item in gathered["files"]])
            self.assertEqual(2, gathered["files"][0]["added_lines"])
            self.assertTrue(
                any(rule["text"].startswith("Never use unwrap") for rule in gathered["conventions"]["rules"])
            )
            self.assertTrue(Path(gathered["run_dir"], "hunks.json").exists())
            self.assertTrue(Path(gathered["run_dir"], "conventions.json").exists())

    def test_no_diff_is_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            shas = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 1 }\n")
            config = default_config()
            target = {
                "kind": "commit_range",
                "commit_range": f"{shas['base']}..{shas['base']}",
                "path_filters": [],
                "linked_issues": [],
            }
            gathered = gather(repo, config, target=target)
            self.assertEqual("skipped_no_diff", gathered["eligibility"]["verdict"])

    def test_cli_review_skip_path_returns_three_not_two(self):
        # A skipped target must exit 3 with a rendered report. It previously
        # raised NameError inside the skip branch, which main() mapped to 2
        # ("failed"), so CI could not tell "skipped" from "broken".
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            shas = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 1 }\n")
            code = main(
                [
                    "review",
                    "--repo",
                    str(repo),
                    "--commit-range",
                    f"{shas['base']}..{shas['base']}",
                    "--allow-dirty",
                ]
            )
            self.assertEqual(3, code)

    def test_path_scoped_rule_is_not_applied_to_unrelated_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            shas = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 2 }\n")
            rules_dir = repo / ".claude" / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "tests.md").write_text(
                "---\npaths:\n  - \"**/tests/**\"\n---\n\n# Rules\n\n- Tests must use one assertion per behavior.\n",
                encoding="utf-8",
            )
            import subprocess

            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "docs: rules"], cwd=repo, check=True)
            base = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()
            (repo / "src/lib.rs").write_text("pub fn value() -> u32 { 3 }\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "feat: change"], cwd=repo, check=True)
            conventions = discover_conventions(
                repo, base, ["src/lib.rs"], default_config()
            )
            self.assertEqual([], conventions["rules"])

    def test_convention_imports_resolve_dot_claude_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            make_branch_repo(
                repo,
                "pub fn value() -> u32 { 1 }\n",
                "pub fn value() -> u32 { 2 }\n",
                agents="@.claude/extra/security.md\n",
            )
            rules_dir = repo / ".claude" / "extra"
            rules_dir.mkdir(parents=True)
            (rules_dir / "security.md").write_text(
                "# Security\n\n- Never log secrets.\n", encoding="utf-8"
            )
            import subprocess

            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-qm", "docs: rules"], cwd=repo, check=True)
            base = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()
            (repo / "src/lib.rs").write_text("pub fn value() -> u32 { 3 }\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "feat: change"], cwd=repo, check=True)
            conventions = discover_conventions(repo, base, ["src/lib.rs"], default_config())
            self.assertTrue(
                any(rule["file"] == ".claude/extra/security.md" for rule in conventions["rules"])
            )
            self.assertTrue(
                any(
                    source["path"] == ".claude/extra/security.md"
                    and source["imported_from"] == ["AGENTS.md"]
                    for source in conventions["sources"]
                )
            )

    def test_triage_selects_reviewers_and_orders_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            shas = make_branch_repo(
                repo,
                "pub fn value() -> u32 { 1 }\n",
                "pub fn value() -> u32 { 1 }\n\npub fn read(path: &str) -> String {\n    std::fs::read_to_string(path).unwrap()\n}\n",
                agents="- Never use unwrap in library code.\n",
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
            value = triage(
                gathered["files"], gathered["commits"], gathered["meta"], gathered["conventions"], config, {}
            )
            self.assertIn("correctness", value["reviewers"])
            self.assertIn("error_concurrency", value["reviewers"])
            self.assertIn("convention", value["reviewers"])
            self.assertEqual(1, len(value["chunks"]))
            self.assertEqual("critical", value["risk_tier"])

    def test_explicit_reviewer_list_bypasses_selection_rules(self):
        files = [{"path": "src/lib.rs", "classification": "source"}]
        selected = select_reviewers(
            files,
            {"rules": [{"id": "RULE-001"}]},
            default_config(),
            {"reviewers": {"enabled": ["convention"]}},
            "low",
        )
        self.assertEqual(["convention"], selected)


if __name__ == "__main__":
    unittest.main()
