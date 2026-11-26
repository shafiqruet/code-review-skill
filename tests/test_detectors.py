"""Regression tests: deterministic detectors must fire on every language the
check catalog declares for them. A check that declares python/go/typescript but
only has Rust syntax patterns is a silent false negative -- CI would report the
diff as clean when it is not. `--check` validates fixture metadata, not whether
a detector actually matches a non-primary-language hunk, so this file closes
that gap."""

import tempfile
import unittest
from pathlib import Path

from support import git, init_repo, write

from dedupe import ensure_fingerprint
from detect import DetectContext, detect_all
from parse_diff import parse_unified_diff
from validate import validate_named


def _repo(tmp: Path, filename: str, base_source: str, head_source: str) -> tuple[Path, str, str]:
    init_repo(tmp)
    write(tmp / filename, base_source)
    git(tmp, "add", ".")
    git(tmp, "commit", "-qm", "base")
    base_sha = git(tmp, "rev-parse", "HEAD")
    git(tmp, "checkout", "-qb", "feature")
    write(tmp / filename, head_source)
    git(tmp, "commit", "-qam", "feat: change behavior")
    head_sha = git(tmp, "rev-parse", "HEAD")
    return tmp, base_sha, head_sha


def _candidates(tmp: Path, base_sha: str, head_sha: str, catalog: dict, check_ids: list[str]):
    diff_text = git(tmp, "diff", "--unified=3", f"{base_sha}..{head_sha}")
    files = parse_unified_diff(diff_text)
    for record in files:
        record.setdefault("classification", "source")
    ctx = DetectContext(repo=tmp, base_sha=base_sha, head_sha=head_sha, files=files)
    hits = detect_all(ctx, catalog)
    return [hit for hit in hits if hit["check_id"] in check_ids]


ERR_001_CATALOG = {
    "CR-ERR-001": {
        "id": "CR-ERR-001",
        "name": "Swallowed failure on a new path",
        "dimension": "error_handling",
        "default_severity": "major",
        "languages": ["rust", "python", "typescript", "go"],
    }
}


class DetectorLanguageCoverageTests(unittest.TestCase):
    def test_err_001_fires_on_rust_let_underscore(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/lib.rs",
                "fn main() {\n    save();\n}\n",
                "fn main() {\n    let _ = save();\n}\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "rust detector regressed")

    def test_err_001_fires_on_python_throwaway_assignment(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/store.py",
                "def persist(tab):\n    save(tab)\n",
                "def persist(tab):\n    _ = save(tab)\n    return tab\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "catalog declares python for CR-ERR-001 but no python hit was produced")

    def test_err_001_fires_on_python_bare_except_pass(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/session.py",
                "def persist(tab):\n    save(tab)\n    return tab\n",
                "def persist(tab):\n    try:\n        save(tab)\n    except Exception:\n        pass\n    return tab\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "bare except/pass swallows a failure but was not detected")

    def test_err_001_does_not_fire_on_python_bare_except_with_body(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/session.py",
                "def persist(tab):\n    save(tab)\n    return tab\n",
                "def persist(tab):\n    try:\n        save(tab)\n    except OSError as exc:\n        raise SaveError(exc)\n    return tab\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertFalse(hits, "a re-raising except body is not a swallowed failure")

    def test_err_001_fires_on_go_underscore_assignment(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "internal/store.go",
                "func persist(tab Tab) {\n\tsave(tab)\n}\n",
                "func persist(tab Tab) {\n\t_ = save(tab)\n}\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "catalog declares go for CR-ERR-001 but no go hit was produced")

    def test_detector_candidates_satisfy_the_finding_schema(self):
        # Detector output flows through the same schema validation as model
        # candidates. A field the schema does not know is dropped in silence,
        # which would disable the entire deterministic layer in production.
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/store.py",
                "def persist(tab):\n    save(tab)\n",
                "def persist(tab):\n    _ = save(tab)\n    return tab\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "fixture produced no candidate")
            for hit in hits:
                ensure_fingerprint(hit)
                self.assertEqual([], validate_named(hit, "finding-1.0.json"), hit.get("detected_by"))

    def test_err_001_offers_a_rust_patch(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/lib.rs",
                "fn main() {\n    let a = 1;\n    let b = 2;\n    let c = 3;\n    save();\n    let d = 4;\n    let e = 5;\n    let f = 6;\n}\n",
                "fn main() {\n    let a = 1;\n    let b = 2;\n    let c = 3;\n    let _ = save();\n    let d = 4;\n    let e = 5;\n    let f = 6;\n}\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "fixture produced no candidate")
            patch = hits[0]["suggested_fix"]["patch"]
            self.assertIsNotNone(patch, "a local Rust fix should be offered")
            self.assertIn("+save()?;", patch)

    def test_err_001_fires_on_typescript_void_call(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/session.ts",
                "function persist(tab: Tab): void {\n  save(tab);\n}\n",
                "function persist(tab: Tab): void {\n  void save(tab);\n}\n",
            )
            hits = _candidates(repo, base, head, ERR_001_CATALOG, ["CR-ERR-001"])
            self.assertTrue(hits, "catalog declares typescript for CR-ERR-001 but no ts hit was produced")


if __name__ == "__main__":
    unittest.main()
