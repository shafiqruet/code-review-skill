"""Declared-language coverage for the deterministic detectors.

`catalog.yaml` says which languages a check applies to. `detect_all` gates on
that list, and `--check` only validates fixture *metadata* -- so a check that
declares python but holds a Rust-shaped regex reports "no findings" on python
code forever, and every gate stays green. That is the class of bug these tests
close: a declared language is now a promise, and the promise is exercised
against the real detector.

Fixture layout (one directory per check, per language binding)::

    checks/fixtures/CR-ERR-001/python/base/app/session.py
    checks/fixtures/CR-ERR-001/python/head/app/session.py
    checks/fixtures/CR-ERR-001/python-clean/app/session.py   (no_hit variant)

A binding directory named ``<lang>`` must make that check fire; a directory
named ``<lang>-clean`` must not. Tests build a real git repo from base/head so
detectors that read full files or grep the tree behave as they do in production.
"""

import shutil
import subprocess
import tempfile
import unittest
import yaml
from pathlib import Path

from support import ROOT

from common import classify_path
from detect import DetectContext, detect_all
from parse_diff import parse_unified_diff

FIXTURES = ROOT / "checks" / "fixtures"
LANGUAGES = ("rust", "python", "go", "typescript")

# A check is "ported" once it has at least one per-language binding fixture, so
# its detectors are actually executed by this suite. A ported check must then
# cover every language it declares: each declared language needs a binding, or
# an entry in UNPORTED below. Checks with no binding at all are listed in
# UNVERIFIED -- their detectors exist but this suite never runs them, so their
# claims are not yet evidence. Both sets can only shrink, never silently grow.
#
# UNPORTED is currently empty: every check that has a binding now binds every
# language it declares. `CR-PRF-001` was the last debt here (go, rust, and
# typescript gained base/head fixtures alongside the python one).
UNPORTED: set[tuple[str, str]] = set()

UNVERIFIED = {
    "CR-API-002",
    "CR-BND-002",
    "CR-CMP-001",
    "CR-CON-001",
    "CR-CON-002",
    "CR-CON-004",
    "CR-COR-001",
    "CR-COR-002",
    "CR-COR-003",
    "CR-ERR-002",
    "CR-ERR-003",
    "CR-MNT-002",
    "CR-MNT-003",
    "CR-PRF-002",
    "CR-RES-001",
    "CR-RES-002",
    "CR-TST-002",
    "CR-TST-003",
}


def _catalog():
    raw = yaml.safe_load((ROOT / "checks" / "catalog.yaml").read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in raw["checks"]}


def _run(check_id: str, binding: Path) -> set:
    """Build a repo from base/head, run the real detectors, return check ids."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        repo = root / "repo"
        repo.mkdir()
        for args in (
            ["init", "-q"],
            ["config", "user.email", "test@example.com"],
            ["config", "user.name", "Test User"],
        ):
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
        _populate(repo, binding / "base")
        base_sha = _commit(repo, "base")
        _populate(repo, binding / "head")
        head_sha = _commit(repo, "feat: change behavior")
        diff = subprocess.run(
            ["git", "diff", "--unified=3", f"{base_sha}..{head_sha}"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        files = parse_unified_diff(diff)
        assert files, f"{check_id}/{binding.name}: fixture produces an empty diff"
        for record in files:
            record["classification"] = classify_path(record["path"])
        ctx = DetectContext(repo=repo, base_sha=base_sha, head_sha=head_sha, files=files)
        return {candidate["check_id"] for candidate in detect_all(ctx, _catalog())}


def _populate(repo: Path, source: Path) -> None:
    """Make the worktree match `source`, deleting tracked files it does not have."""
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.split()
    for name in tracked:
        target = repo / name
        if target.exists():
            target.unlink()
    for path in sorted(source.rglob("*")):
        if path.is_file():
            target = repo / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def _commit(repo: Path, message: str) -> str:
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", message], cwd=repo, check=True, capture_output=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def _bindings():
    for check_dir in sorted(FIXTURES.glob("CR-*")):
        for binding in sorted(check_dir.iterdir()):
            # A binding is a directory holding both sides. Requiring both keeps a
            # stray directory (for example a fixture's leftover `base/`) from
            # being mistaken for a binding and failing the whole suite.
            if not binding.is_dir():
                continue
            if not (binding / "base").is_dir() or not (binding / "head").is_dir():
                continue
            yield check_dir.name, binding


class DetectorBindingTests(unittest.TestCase):
    def test_failing_binding_makes_its_check_fire(self):
        checked = 0
        for check_id, binding in _bindings():
            if binding.name.endswith("-clean"):
                continue
            with self.subTest(check=check_id, binding=binding.name):
                self.assertIn(check_id, _run(check_id, binding))
                checked += 1
        self.assertGreaterEqual(checked, 24, "per-language bindings disappeared")

    def test_clean_binding_does_not_fire(self):
        # A guard that never rejects is as useless as a detector that never
        # fires: these fixtures pin the false-positive half of each check.
        seen = 0
        for check_id, binding in _bindings():
            if not binding.name.endswith("-clean"):
                continue
            with self.subTest(check=check_id, binding=binding.name):
                self.assertNotIn(check_id, _run(check_id, binding))
                seen += 1
        self.assertGreaterEqual(seen, 5, "clean bindings disappeared")

    def test_binding_language_is_declared_in_the_catalog(self):
        catalog = _catalog()
        for check_id, binding in _bindings():
            language = binding.name.replace("-clean", "")
            with self.subTest(check=check_id, binding=binding.name):
                self.assertIn(language, LANGUAGES, f"unknown language in {binding}")
                declared = catalog[check_id].get("languages") or ["any"]
                self.assertIn(
                    language,
                    declared,
                    f"{check_id} has a {language} binding but does not declare {language}",
                )


class DeclaredLanguageLedgerTests(unittest.TestCase):
    def test_ported_check_covers_every_language_it_declares(self):
        catalog = _catalog()
        by_check: dict[str, set] = {}
        for check_id, binding in _bindings():
            by_check.setdefault(check_id, set()).add(binding.name.replace("-clean", ""))
        for check_id, languages in sorted(by_check.items()):
            declared = {item for item in (catalog[check_id].get("languages") or []) if item != "any"}
            for language in sorted(declared):
                pair = (check_id, language)
                with self.subTest(check=check_id, language=language):
                    if language in languages:
                        self.assertNotIn(
                            pair, UNPORTED, f"{pair} is ported; drop it from UNPORTED"
                        )
                    else:
                        self.assertIn(
                            pair,
                            UNPORTED,
                            f"{check_id} declares {language} with no binding and no ledger "
                            "entry: the check would report clean without ever searching",
                        )

    def test_unverified_checks_are_only_those_without_bindings(self):
        with_bindings = {check_id for check_id, _binding in _bindings()}
        catalog = _catalog()
        # A check listed as unverified that now has a binding is stale ledger debt.
        self.assertFalse(
            UNVERIFIED & with_bindings,
            f"these checks have bindings; remove them from UNVERIFIED: {sorted(UNVERIFIED & with_bindings)}",
        )
        declared = {entry["id"] for entry in catalog.values()}
        self.assertEqual(
            declared,
            with_bindings | UNVERIFIED,
            "every check must either have a per-language binding or be listed as unverified",
        )

    def test_ledger_entries_have_no_binding(self):
        covered = {(check_id, b.name.replace("-clean", "")) for check_id, b in _bindings()}
        for pair in sorted(UNPORTED):
            self.assertNotIn(pair, covered, f"{pair} is ported; drop it from UNPORTED")


if __name__ == "__main__":
    unittest.main()
