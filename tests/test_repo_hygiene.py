"""Repository hygiene guards.

Rule 10: `.code-review/` is ephemeral, and run output, scratch repositories, or
session data must never be committed. A submodule link without a `.gitmodules`
is how scratch work slips into a release unnoticed, so the git index itself is
checked rather than a convention someone has to remember.
"""

from __future__ import annotations

import shutil
import subprocess
import unittest
from typing import Any

from support import ROOT


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _in_a_work_tree() -> bool:
    if shutil.which("git") is None:
        return False
    return _git("rev-parse", "--is-inside-work-tree").returncode == 0


@unittest.skipUnless(_in_a_work_tree(), "git is required to inspect the index")
class RepositoryHygieneTests(unittest.TestCase):
    def test_no_submodule_links_are_committed(self) -> None:
        stage = _git("ls-files", "--stage")
        self.assertEqual(0, stage.returncode, stage.stderr)
        links = [line for line in stage.stdout.splitlines() if line.startswith("160000 ")]
        self.assertEqual(
            [],
            links,
            "submodule links are committed artifacts (Rule 10); untrack them and gitignore the path",
        )

    def test_ephemeral_directories_are_gitignored(self) -> None:
        for path in (".code-review/runs/x/report.json", ".scratch/smoke/repo/file.txt"):
            with self.subTest(path=path):
                ignored = _git("check-ignore", "-q", path)
                self.assertEqual(
                    0,
                    ignored.returncode,
                    f"{path} is not ignored; ephemeral directories belong in .gitignore (Rule 10)",
                )


if __name__ == "__main__":
    unittest.main()