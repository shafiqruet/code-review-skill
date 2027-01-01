import subprocess
import tempfile
import unittest
from pathlib import Path

from support import make_branch_repo

from collect import _inline_suppressions
from config import (
    default_config,
    is_allowlisted,
    load_allowlist,
    load_state,
    record_dismissal,
    save_state,
)
from validate import validate_quote


class SuppressionTests(unittest.TestCase):
    def test_allowlist_requires_a_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / ".code-review-allowlist.yaml").write_text(
                "version: 1\nentries:\n  - fingerprint: \"sha256:" + "a" * 64 + "\"\n",
                encoding="utf-8",
            )
            entries, errors = load_allowlist(repo, default_config())
            self.assertEqual([], entries)
            self.assertEqual("suppression_invalid", errors[0]["code"])

    def test_allowlist_fingerprint_and_glob_match(self):
        entries = [
            {"fingerprint": "sha256:" + "a" * 64, "reason": "known fixture"},
            {"check_id": "CR-CMP-001", "path_glob": "src/*.rs", "reason": "GTK convention"},
        ]
        self.assertIsNotNone(is_allowlisted({"fingerprint": "sha256:" + "a" * 64}, entries))
        self.assertIsNotNone(
            is_allowlisted(
                {"check_id": "CR-CMP-001", "location": {"file": "src/lib.rs"}}, entries
            )
        )
        self.assertIsNone(
            is_allowlisted(
                {"check_id": "CR-CMP-001", "location": {"file": "tests/lib.rs"}}, entries
            )
        )

    def test_allowlist_glob_does_not_cross_directories(self):
        entries = [
            {"check_id": "CR-CMP-001", "path_glob": "src/*.rs", "reason": "root only"},
        ]
        self.assertIsNotNone(
            is_allowlisted({"check_id": "CR-CMP-001", "location": {"file": "src/lib.rs"}}, entries)
        )
        self.assertIsNone(
            is_allowlisted(
                {"check_id": "CR-CMP-001", "location": {"file": "src/nested/lib.rs"}}, entries
            ),
            "a single * must not cross directory boundaries",
        )
        recursive = [
            {"check_id": "CR-CMP-001", "path_glob": "src/**/*.rs", "reason": "recursive"},
        ]
        self.assertIsNotNone(
            is_allowlisted(
                {"check_id": "CR-CMP-001", "location": {"file": "src/nested/lib.rs"}}, recursive
            )
        )

    def test_allowlist_rejects_non_list_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / ".code-review-allowlist.yaml").write_text(
                "version: 1\nentries: not-a-list\n", encoding="utf-8"
            )
            entries, errors = load_allowlist(repo, default_config())
            self.assertEqual([], entries)
            self.assertEqual("suppression_invalid", errors[0]["code"])

    def test_inline_marker_requires_a_reason(self):
        files = [
            {
                "path": "src/lib.rs",
                "hunks": [
                    {
                        "lines": [
                            {"type": "added", "new_line": 4, "text": "// code-review: ignore CR-CMP-001 reason: GTK callback"},
                            {"type": "added", "new_line": 5, "text": "self.state.borrow_mut().unwrap();"},
                            {"type": "added", "new_line": 6, "text": "// code-review: ignore"},
                        ]
                    }
                ],
            }
        ]
        suppressions = _inline_suppressions(files, default_config())
        self.assertEqual(1, len(suppressions))
        self.assertEqual("CR-CMP-001", suppressions[0]["check_id"])
        self.assertEqual(4, suppressions[0]["line"])

    def test_dismissal_uses_finding_id_and_requires_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 2 }\n")
            config = default_config()
            state = {
                "version": 1,
                "findings": {
                    "sha256:" + "a" * 64: {
                        "finding_id": "F-aaaaaaaaaaaa",
                        "check_id": "CR-COR-001",
                        "path": "src/lib.rs",
                        "outcome": "confirmed",
                    }
                },
                "runs": {},
            }
            save_state(repo, config, state)
            entry = record_dismissal(repo, config, "F-aaaaaaaaaaaa", "single-threaded callback")
            self.assertEqual("dismissed", entry["outcome"])
            self.assertEqual("single-threaded callback", entry["reason"])
            self.assertEqual("dismissed", load_state(repo, config)["findings"]["sha256:" + "a" * 64]["outcome"])
            with self.assertRaises(Exception):
                record_dismissal(repo, config, "F-aaaaaaaaaaaa", "")

    def test_staged_quote_reads_the_index(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            shas = make_branch_repo(repo, "pub fn value() -> u32 { 1 }\n", "pub fn value() -> u32 { 2 }\n")
            (repo / "src/lib.rs").write_text("pub fn value() -> u32 { 3 }\n", encoding="utf-8")
            subprocess.run(["git", "add", "src/lib.rs"], cwd=repo, check=True)
            finding = {
                "location": {
                    "file": "src/lib.rs",
                    "line_start": 1,
                    "line_end": 1,
                    "side": "RIGHT",
                    "commit_sha": shas["head"],
                },
                "code_quote": "pub fn value() -> u32 { 3 }",
            }
            self.assertEqual([], validate_quote(finding, repo, staged=True))
            self.assertNotEqual([], validate_quote(finding, repo, staged=False))


if __name__ == "__main__":
    unittest.main()
