"""Live posting paths for GitHub PRs and GitLab MRs."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import post_review as posting
from support import git, init_repo, make_report


GITHUB_REMOTE = "git@github.com:acme/widgets.git"
GITLAB_REMOTE = "git@gitlab.com:acme/widgets.git"


class GitHubPostingTests(unittest.TestCase):
    def test_github_pr_live_posting_calls_gh_api_and_writes_ledger(self):
        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "pr"
        report["target"]["pr"] = 412
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", GITHUB_REMOTE)
            calls = []

            def fake_run(args, **kwargs):
                calls.append(args)
                if args[:3] == ["gh", "repo", "view"]:
                    return mock.Mock(returncode=0, stdout="acme/widgets\n", stderr="")
                return mock.Mock(returncode=0, stdout=json.dumps({"id": 99}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report, tmp, tmp / "run", changed_lines={"src/lib.rs": {3}}, dry_run=False
                )
            self.assertTrue(result["posted"], result)
            api_calls = [args for args in calls if args[:2] == ["gh", "api"]]
            self.assertEqual(1, len(api_calls))
            self.assertIn("repos/acme/widgets/pulls/412/reviews", api_calls[0][2])
            ledger = json.loads((tmp / "run" / "posted.json").read_text(encoding="utf-8"))
            self.assertIn(report["findings"][0]["fingerprint"], ledger)


    def test_github_ledger_preserves_existing_fingerprint_comment_id(self):
        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "pr"
        report["target"]["pr"] = 412
        fingerprint = report["findings"][0]["fingerprint"]
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", GITHUB_REMOTE)
            run_dir = tmp / "run"
            run_dir.mkdir()
            (run_dir / "posted.json").write_text(
                json.dumps({fingerprint: {"comment_id": 7, "posted_at": "2026-01-01T00:00:00Z"}}),
                encoding="utf-8",
            )

            def fake_run(args, **kwargs):
                if args[:3] == ["gh", "repo", "view"]:
                    return mock.Mock(returncode=0, stdout="acme/widgets\n", stderr="")
                return mock.Mock(returncode=0, stdout=json.dumps({"id": 99}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report, tmp, run_dir, changed_lines={"src/lib.rs": {3}}, dry_run=False
                )
            self.assertTrue(result["posted"], result)
            ledger = json.loads((run_dir / "posted.json").read_text(encoding="utf-8"))
            self.assertEqual(7, ledger[fingerprint]["comment_id"])


    def test_github_ledger_preserves_existing_summary_comment_id(self):
        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "pr"
        report["target"]["pr"] = 412
        summary_key = posting._summary_key(report)
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", GITHUB_REMOTE)
            run_dir = tmp / "run"
            run_dir.mkdir()
            (run_dir / "posted.json").write_text(
                json.dumps({summary_key: {"comment_id": 5, "posted_at": "2026-01-01T00:00:00Z"}}),
                encoding="utf-8",
            )

            def fake_run(args, **kwargs):
                if args[:3] == ["gh", "repo", "view"]:
                    return mock.Mock(returncode=0, stdout="acme/widgets\n", stderr="")
                return mock.Mock(returncode=0, stdout=json.dumps({"id": 99}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report, tmp, run_dir, changed_lines={"src/lib.rs": {3}}, dry_run=False
                )
            self.assertTrue(result["posted"], result)
            ledger = json.loads((run_dir / "posted.json").read_text(encoding="utf-8"))
            self.assertEqual(5, ledger[summary_key]["comment_id"])


class GitLabLedgerTests(unittest.TestCase):
    def test_each_finding_maps_to_its_own_discussion_id(self):
        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "mr"
        report["target"]["mr"] = 7
        # Two displayed findings so the ledger can distinguish their ids.
        second = json.loads(json.dumps(report["findings"][0]))
        second["fingerprint"] = "sha256:" + "b" * 64
        second["finding_id"] = "F-" + "b" * 12
        second["location"]["line_start"] = 4
        second["location"]["line_end"] = 4
        report["findings"].append(second)
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", GITLAB_REMOTE)
            counter = {"n": 0}

            def fake_run(args, **kwargs):
                counter["n"] += 1
                return mock.Mock(returncode=0, stdout=json.dumps({"id": f"disc-{counter['n']}"}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report,
                    tmp,
                    tmp / "run",
                    changed_lines={"src/lib.rs": {3, 4}},
                    dry_run=False,
                )
            self.assertTrue(result["posted"], result)
            ledger = json.loads((tmp / "run" / "posted.json").read_text(encoding="utf-8"))
            ids = {ledger[item["fingerprint"]]["comment_id"] for item in report["findings"]}
            self.assertEqual(2, len(ids), f"findings share a discussion id: {ids}")


    def test_gitlab_ledger_preserves_existing_summary_id(self):
        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "mr"
        report["target"]["mr"] = 7
        summary_key = posting._summary_key(report)
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", GITLAB_REMOTE)
            run_dir = tmp / "run"
            run_dir.mkdir()
            (run_dir / "posted.json").write_text(
                json.dumps({summary_key: {"comment_id": "old-summary", "posted_at": "2026-01-01T00:00:00Z"}}),
                encoding="utf-8",
            )

            def fake_run(args, **kwargs):
                return mock.Mock(returncode=0, stdout=json.dumps({"id": "disc-1"}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report, tmp, run_dir, changed_lines={"src/lib.rs": {3}}, dry_run=False
                )
            self.assertTrue(result["posted"], result)
            ledger = json.loads((run_dir / "posted.json").read_text(encoding="utf-8"))
            self.assertEqual("old-summary", ledger[summary_key]["comment_id"])


class SuggestionBlockTests(unittest.TestCase):
    def test_suggestion_block_excludes_unified_diff_headers(self):
        finding = {
            "severity": "minor",
            "title": "Fix it",
            "check_id": "CR-COR-001",
            "confidence": 0.9,
            "code_quote": "old",
            "trigger_scenario": "trigger",
            "impact": "impact",
            "fingerprint": "sha256:" + "a" * 64,
            "suggested_fix": {
                "summary": "replace old with new",
                "patch": (
                    "--- a/src/lib.rs\n"
                    "+++ b/src/lib.rs\n"
                    "@@ -1,4 +1,4 @@\n"
                    " context\n"
                    "-old\n"
                    "+new\n"
                    " context\n"
                    " context\n"
                ),
            },
            "verifier": {"outcome": "confirmed", "strength": 1.0, "notes": "reproduced"},
        }
        block = posting._suggestion_block(finding)
        self.assertIn("new", block)
        self.assertNotIn("++ b/", block)
        self.assertNotIn("--- a/", block)
        self.assertNotIn("@@ ", block)


class PostCommandValidationTests(unittest.TestCase):
    def test_post_with_missing_report_returns_two(self):
        from pipeline import main

        with tempfile.TemporaryDirectory() as directory:
            code = main(["post", "--repo", directory, "--run", "2026-01-01T00-00-00Z-abcdef0"])
            self.assertEqual(2, code)


if __name__ == "__main__":
    unittest.main()
