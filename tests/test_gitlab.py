"""GitLab MR targets: gather, resolve, and post (§13.2 two-platform parity)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import collect
import post_review as posting
from support import git, init_repo, write


HTTPS_REMOTE = "https://gitlab.com/acme/widgets.git"
SSH_REMOTE = "git@gitlab.com:acme/widgets.git"


class ParseGitLabRemoteTests(unittest.TestCase):
    def test_https_url_with_suffix(self):
        self.assertEqual(
            ("acme/widgets", "https://gitlab.com"),
            collect.gitlab_project_from_remote(HTTPS_REMOTE),
        )

    def test_ssh_url(self):
        self.assertEqual(
            ("acme/widgets", "https://gitlab.com"),
            collect.gitlab_project_from_remote(SSH_REMOTE),
        )

    def test_nested_group(self):
        url = "git@gitlab.example.com:platform/team/widgets.git"
        project, host = collect.gitlab_project_from_remote(url)
        self.assertEqual("platform/team/widgets", project)
        self.assertEqual("https://gitlab.example.com", host)

    def test_github_remote_is_not_gitlab(self):
        self.assertFalse(collect.is_gitlab_remote("https://github.com/acme/widgets.git"))
        self.assertTrue(collect.is_gitlab_remote(HTTPS_REMOTE))
        self.assertTrue(collect.is_gitlab_remote("git@gitlab.example.com:acme/widgets.git"))


class GitLabMetaTests(unittest.TestCase):
    def test_mr_meta_parses_glab_api_response(self):
        api_payload = {
            "iid": 7,
            "title": "Add pager",
            "description": "Adds the pager.",
            "state": "opened",
            "author": {"username": "dev"},
            "source_branch": "feature/pager",
            "target_branch": "main",
            "sha": "b" * 40,
            "web_url": "https://gitlab.com/acme/widgets/-/merge_requests/7",
            "diff_refs": {"base_sha": "a" * 40, "head_sha": "b" * 40, "start_sha": "a" * 40},
        }

        def fake_run(args, **kwargs):
            self.assertEqual(args[0], "glab")
            self.assertEqual(args[1], "api")
            self.assertIn("acme%2Fwidgets", args[2])
            self.assertIn("merge_requests/7", args[2])
            return mock.Mock(returncode=0, stdout=json.dumps(api_payload), stderr="")

        with mock.patch.object(collect, "run", side_effect=fake_run):
            meta = collect._mr_meta(Path("/repo"), 7, "acme/widgets", "https://gitlab.com")
        self.assertEqual("Add pager", meta["title"])
        self.assertEqual("b" * 40, meta["headRefOid"])
        self.assertEqual("main", meta["baseRefName"])
        self.assertEqual("feature/pager", meta["source_branch"])
        self.assertEqual(7, meta["mr"])

    def test_mr_meta_raises_on_glab_failure(self):
        with mock.patch.object(
            collect, "run", return_value=mock.Mock(returncode=1, stdout="", stderr="not found")
        ):
            with self.assertRaises(collect.ReviewError) as ctx:
                collect._mr_meta(Path("/repo"), 7, "acme/widgets", "https://gitlab.com")
        self.assertEqual("mr_metadata_unavailable", ctx.exception.code)

    def test_mr_meta_names_missing_glab_binary(self):
        with mock.patch.object(
            collect, "run", side_effect=FileNotFoundError(2, "No such file or directory: 'glab'")
        ):
            with self.assertRaises(collect.ReviewError) as ctx:
                collect._mr_meta(Path("/repo"), 7, "acme/widgets", "https://gitlab.com")
        self.assertEqual("mr_metadata_unavailable", ctx.exception.code)
        self.assertIn("glab", str(ctx.exception))


class GitLabTargetTests(unittest.TestCase):
    def _repo_with_remote(self, tmp: Path, remote: str) -> None:
        init_repo(tmp)
        git(tmp, "remote", "add", "origin", remote)

    def test_target_url_maps_to_mr_kind(self):
        import argparse

        from pipeline import _target_from_args

        args = argparse.Namespace(
            staged=False,
            pr=None,
            mr=None,
            commit_range=None,
            target="https://gitlab.com/acme/widgets/-/merge_requests/7",
            base=None,
            head=None,
        )
        target = _target_from_args(args, {"target": {"kind": "branch"}})
        self.assertEqual("mr", target["kind"])
        self.assertEqual(7, target["mr"])

    def test_resolve_mr_target_uses_api_shas(self):
        api_payload = {
            "iid": 7,
            "title": "Add pager",
            "description": "",
            "state": "opened",
            "author": {"username": "dev"},
            "source_branch": "feature/pager",
            "target_branch": "main",
            "sha": "",
            "web_url": "https://gitlab.com/acme/widgets/-/merge_requests/7",
            "diff_refs": {"base_sha": "", "head_sha": "", "start_sha": ""},
        }
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self._repo_with_remote(tmp, SSH_REMOTE)
            write(tmp / "src/lib.rs", "fn a() {}\n")
            git(tmp, "add", ".")
            git(tmp, "commit", "-qm", "base")
            base_commit = git(tmp, "rev-parse", "HEAD")
            api_payload["sha"] = base_commit
            api_payload["diff_refs"] = {
                "base_sha": base_commit,
                "head_sha": base_commit,
                "start_sha": base_commit,
            }
            with mock.patch.object(
                collect, "run", return_value=mock.Mock(returncode=0, stdout=json.dumps(api_payload), stderr="")
            ):
                resolved = collect._resolve_target(tmp, {"kind": "mr", "mr": 7}, allow_dirty=True)
        self.assertEqual("mr", resolved["kind"])
        self.assertEqual(base_commit, resolved["head_sha"])
        self.assertEqual(base_commit, resolved["base_sha"])
        self.assertEqual("main", resolved["base_ref"])
        self.assertEqual("feature/pager", resolved["head_ref"])
        self.assertEqual(7, resolved["meta"]["mr"])

    def test_resolve_mr_target_without_glab_raises_mr_error(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self._repo_with_remote(tmp, SSH_REMOTE)
            with mock.patch.object(
                collect, "run", return_value=mock.Mock(returncode=1, stdout="", stderr="glab: command not found")
            ):
                with self.assertRaises(collect.ReviewError) as ctx:
                    collect._resolve_target(tmp, {"kind": "mr", "mr": 7}, allow_dirty=True)
        self.assertEqual("mr_metadata_unavailable", ctx.exception.code)


class GitLabTargetReportTests(unittest.TestCase):
    def test_mr_target_keeps_mr_number_in_report(self):
        from render_report import build_report
        from support import make_report

        _report, manifest, triage = make_report()
        resolved = {"kind": "mr", "base_sha": "1" * 40, "head_sha": "2" * 40, "meta": {"mr": 7}}
        report = build_report(
            manifest,
            resolved,
            {"verdict": "eligible", "reasons": []},
            triage,
            {"findings": [], "suppressed": [], "errors": []},
            {"tools": [], "tests": {"ran": False}},
            [],
        )
        self.assertEqual(7, report["target"]["mr"])
        self.assertIsNone(report["target"]["pr"])


class GitLabPostTests(unittest.TestCase):
    def _report(self) -> dict:
        # Reuse the deterministic fixture report; posting only needs the shape.
        from support import make_report

        report, _manifest, _triage = make_report()
        report["target"]["kind"] = "mr"
        report["target"]["mr"] = 7
        return report

    def test_gitlab_discussion_payload_from_report(self):
        payload = posting.gitlab_payload(self._report(), changed_lines={"src/lib.rs": {3}})
        self.assertTrue(payload["summary"])
        self.assertEqual(1, len(payload["discussions"]))
        discussion = payload["discussions"][0]
        position = discussion["position"]
        self.assertEqual("src/lib.rs", position["new_path"])
        self.assertEqual(position["head_sha"], "2" * 40)
        self.assertEqual(position["base_sha"], "1" * 40)
        self.assertEqual(position["position_type"], "text")
        self.assertIn("new_line", position)
        self.assertIn("fingerprint", discussion["body"])

    def test_left_finding_uses_left_changed_lines(self):
        report = self._report()
        report["findings"][0]["location"]["side"] = "LEFT"
        report["findings"][0]["location"]["line_start"] = 4
        report["findings"][0]["location"]["line_end"] = 4
        nested = {"RIGHT": {"src/lib.rs": {3}}, "LEFT": {"src/lib.rs": set()}}
        payload = posting.gitlab_payload(report, changed_lines=nested)
        self.assertIsNone(payload["discussions"][0].get("position"))
        nested["LEFT"]["src/lib.rs"] = {4}
        payload = posting.gitlab_payload(report, changed_lines=nested)
        self.assertEqual(4, payload["discussions"][0]["position"]["old_line"])
        self.assertNotIn("new_line", payload["discussions"][0]["position"])

    def test_out_of_diff_finding_posts_file_level(self):
        payload = posting.gitlab_payload(self._report(), changed_lines={})
        position = payload["discussions"][0].get("position")
        self.assertIsNone(position)
        self.assertIn("src/lib.rs", payload["discussions"][0]["body"])

    def test_post_review_gitlab_dry_run_default(self):
        report = self._report()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", SSH_REMOTE)
            with mock.patch.object(posting, "run") as run_mock:
                result = posting.post_review(report, tmp, tmp / "run", changed_lines={"src/lib.rs": {3}})
            self.assertFalse(result["posted"])
            self.assertIn("dry-run", result["reason"])
            run_mock.assert_not_called()

    def test_replying_does_not_repost_summary_when_only_new_finding_appears(self):
        report = self._report()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", SSH_REMOTE)
            bodies = []

            def fake_run(args, **kwargs):
                bodies.append(json.loads(kwargs.get("input_text") or "{}"))
                return mock.Mock(returncode=0, stdout=json.dumps({"id": "abc123"}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                posting.post_review(report, tmp, tmp / "run", changed_lines={"src/lib.rs": {3}}, dry_run=False)
                posting.post_review(report, tmp, tmp / "run", changed_lines={"src/lib.rs": {3}}, dry_run=False)
            summary_posts = [body for body in bodies if body.get("body") == posting.review_body(report)]
            self.assertEqual(1, len(summary_posts))

    def test_post_review_gitlab_posts_discussions(self):
        report = self._report()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            init_repo(tmp)
            git(tmp, "remote", "add", "origin", SSH_REMOTE)
            calls = []

            def fake_run(args, **kwargs):
                calls.append(args)
                return mock.Mock(returncode=0, stdout=json.dumps({"id": "abc123"}), stderr="")

            with mock.patch.object(posting, "run", side_effect=fake_run):
                result = posting.post_review(
                    report, tmp, tmp / "run", changed_lines={"src/lib.rs": {3}}, dry_run=False
                )
            self.assertTrue(result["posted"])
            self.assertEqual(2, len(calls), "summary discussion + finding discussion")
            for args in calls:
                self.assertEqual("glab", args[0])
                self.assertEqual("api", args[1])
                self.assertIn("merge_requests/7/discussions", args[2])
            ledger = json.loads((tmp / "run" / "posted.json").read_text(encoding="utf-8"))
            self.assertIn(report["findings"][0]["fingerprint"], ledger)


if __name__ == "__main__":
    unittest.main()
