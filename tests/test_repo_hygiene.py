"""Repository hygiene guards.

Rule 10: `.code-review/` is ephemeral, and run output, scratch repositories, or
session data must never be committed. A submodule link without a `.gitmodules`
is how scratch work slips into a release unnoticed, so the git index itself is
checked rather than a convention someone has to remember.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from support import ROOT

SECRET_PATTERNS = {
    "aws_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    "gitlab_token": re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    "slack_token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    "model_key": re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b"),
    "google_key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "connection_string": re.compile(
        r"(?i)\b(?:postgres|postgresql|mysql|mongodb|redis|amqp|mssql)://[^\s\"']+:[^\s\"']+@"
    ),
    "bearer": re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{20,}"),
}

# Deliberate fake fixtures used by the redaction tests. Built by concatenation
# so this allowlist itself does not trip the scanner.
ALLOWED_SECRET_FIXTURES = {
    ("tests/test_security.py", "AKIA" + "ABCDEFGHIJKLMNOP"),
    ("tests/test_security.py", "-----BEGIN RSA " + "PRIVATE KEY-----"),
}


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

    def test_install_pi_mode_installs_into_agents_skills(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            env = dict(__import__("os").environ, HOME=home)
            proc = subprocess.run(
                ["bash", str(ROOT / "install.sh"), "--pi"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            dest = Path(home) / ".agents" / "skills" / "code-review"
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "pipeline.py").is_file())
            self.assertFalse((dest / ".git").exists())
            self.assertFalse((dest / ".claude").exists())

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

    def test_no_high_confidence_secrets_in_tracked_files(self) -> None:
        files = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True
        ).stdout.split(b"\0")
        findings = []
        for raw in files:
            if not raw:
                continue
            path = raw.decode()
            if (ROOT / path).is_symlink() or not (ROOT / path).is_file():
                continue
            data = (ROOT / path).read_bytes()
            if b"\0" in data[:4096]:
                continue
            text = data.decode("utf-8", "replace")
            for name, pattern in SECRET_PATTERNS.items():
                for match in pattern.finditer(text):
                    token = match.group(0)
                    if (path, token) in ALLOWED_SECRET_FIXTURES:
                        continue
                    findings.append(f"{path}: {name}: {token[:40]}")
        self.assertEqual([], findings, "high-confidence secret found in tracked files")

    def test_no_high_confidence_secrets_in_commit_messages(self) -> None:
        log = subprocess.run(
            ["git", "log", "--all", "--format=%B"], cwd=ROOT, capture_output=True, text=True
        ).stdout
        findings = []
        for name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(log):
                findings.append(f"{name}: {match.group(0)[:40]}")
        self.assertEqual([], findings, "high-confidence secret found in commit messages")


if __name__ == "__main__":
    unittest.main()