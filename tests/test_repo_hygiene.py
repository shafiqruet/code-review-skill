"""Repository hygiene guards.

Rule 10: `.code-review/` is ephemeral, and run output, scratch repositories, or
session data must never be committed. A submodule link without a `.gitmodules`
is how scratch work slips into a release unnoticed, so the git index itself is
checked rather than a convention someone has to remember.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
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
        for path in (
            ".code-review/runs/x/report.json",
            ".scratch/smoke/repo/file.txt",
            ".env",
            ".env.local",
        ):
            with self.subTest(path=path):
                ignored = _git("check-ignore", "-q", path)
                self.assertEqual(
                    0,
                    ignored.returncode,
                    f"{path} is not ignored; ephemeral/secret paths belong in .gitignore (Rule 10)",
                )

    def test_claude_directory_only_self_links_the_code_review_skill(self) -> None:
        skills = ROOT / ".claude" / "skills"
        self.assertEqual(["code-review"], sorted(path.name for path in skills.iterdir()))
        for name in ("SKILL.md", "checks", "references", "schemas", "scripts"):
            link = skills / "code-review" / name
            self.assertTrue(link.is_symlink(), f"{link} should be a relative symlink")
            self.assertFalse(Path(link.readlink()).is_absolute())

    def test_install_script_excludes_vcs_and_local_claude_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / ".claude" / "skills" / "code-review"
            proc = subprocess.run(
                ["bash", str(ROOT / "install.sh"), str(dest.parents[2])],
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "pipeline.py").is_file())
            self.assertFalse((dest / ".git").exists())
            self.assertFalse((dest / ".claude").exists())
            self.assertFalse((dest / ".scratch").exists())
            self.assertFalse((dest / "__pycache__").exists())

    def test_install_package_creates_ready_to_move_folder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            proc = subprocess.run(
                ["bash", str(ROOT / "install.sh"), "--package", directory],
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            package = Path(directory) / "code-review"
            self.assertTrue((package / "SKILL.md").is_file())
            self.assertFalse((package / ".git").exists())
            self.assertFalse((package / ".claude").exists())

    def test_install_refuses_to_copy_into_the_skill_repo_itself(self) -> None:
        proc = subprocess.run(
            ["bash", str(ROOT / "install.sh")],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(0, proc.returncode)
        self.assertIn("Refusing to install into the skill repository itself", proc.stderr)


if __name__ == "__main__":
    unittest.main()