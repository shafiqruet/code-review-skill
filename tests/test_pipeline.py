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
