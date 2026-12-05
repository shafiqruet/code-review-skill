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

PRF_001_CATALOG = {
    "CR-PRF-001": {
        "id": "CR-PRF-001",
        "name": "Per-iteration query inside a loop",
        "dimension": "performance",
        "default_severity": "major",
        "languages": ["python", "typescript", "go", "rust"],
    }
}

API_001_CATALOG = {
    "CR-API-001": {
        "id": "CR-API-001",
        "name": "Breaking public signature",
        "dimension": "api_compatibility",
        "default_severity": "major",
        "languages": ["python"],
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


class Prf001FalsePositiveTests(unittest.TestCase):
    """CR-PRF-001 must separate a query from an ordinary mapping lookup.

    `dict.get()`, `os.environ.get()`, and config lookups are everywhere inside
    loops and issue no query, so treating every `.get(` as N+1 floods a review
    with false positives -- the loudest failure of the signal-over-volume rule.
    A Django manager `.objects.get()` is a real query and must still fire.
    """

    def test_dict_get_inside_a_loop_is_not_a_query(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/views.py",
                "def summary(items):\n    return items\n",
                'def summary(items):\n    rows = []\n    for item in items:\n        rows.append(item.get("title"))\n    return rows\n',
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertFalse(hits, "dict.get() inside a loop is a lookup, not an N+1 query")

    def test_manager_get_inside_a_loop_is_a_query(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/views.py",
                "def summary(ids):\n    return ids\n",
                "def summary(ids):\n    rows = []\n    for tab_id in ids:\n        rows.append(Tab.objects.get(id=tab_id))\n    return rows\n",
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertTrue(hits, "Tab.objects.get() inside a loop is an N+1 query")

    def test_relation_method_inside_a_loop_is_a_query(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/views.py",
                "def summary(tabs):\n    return tabs\n",
                'def summary(tabs):\n    rows = []\n    for tab in tabs:\n        rows.append(tab.bookmarks.count())\n    return rows\n',
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertTrue(hits, "a relation count inside a loop is an N+1 query")


class Api001TestHelperTests(unittest.TestCase):
    """A signature change in a test helper is not a public API break."""

    def test_signature_change_in_a_test_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "tests/support.py",
                "def make_report(secret=None):\n    return secret\n",
                "def make_report(secret=None, extra=False):\n    return secret\n",
            )
            hits = _candidates(repo, base, head, API_001_CATALOG, ["CR-API-001"])
            self.assertFalse(hits, "a test helper signature is not a public contract")

    def test_signature_change_in_source_still_fires(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/api.py",
                "def close_tab(tab_id):\n    return True\n",
                "def close_tab(tab_id, force=False):\n    return True\n",
            )
            hits = _candidates(repo, base, head, API_001_CATALOG, ["CR-API-001"])
            self.assertTrue(hits, "a public source signature change must still be reported")


class Prf001BraceLanguageTests(unittest.TestCase):
    """CR-PRF-001 declares go, rust, and typescript; each must actually fire.

    The Python detector finds a loop by indentation. Brace languages need a
    separate path: locate a loop header in the full file, bound its body with
    brace counting, and only then treat a query call as N+1. These tests pin
    that path so a Rust-shaped regex can never silently pass for Go/TS.
    """

    def test_go_queryrow_inside_a_loop_fires(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/report.go",
                'package app\n\nimport "database/sql"\n\nfunc BuildReport(db *sql.DB, ids []int) ([]string, error) {\n\trows := []string{}\n\tfor _, id := range ids {\n\t\t_ = id\n\t\trows = append(rows, "tab")\n\t}\n\t_ = db\n\treturn rows, nil\n}\n',
                'package app\n\nimport "database/sql"\n\nfunc BuildReport(db *sql.DB, ids []int) ([]string, error) {\n\trows := []string{}\n\tfor _, id := range ids {\n\t\tvar title string\n\t\tif err := db.QueryRow("SELECT title FROM tabs WHERE id = ?", id).Scan(&title); err != nil {\n\t\t\treturn nil, err\n\t\t}\n\t\trows = append(rows, title)\n\t}\n\treturn rows, nil\n}\n',
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertTrue(hits, "catalog declares go for CR-PRF-001 but no go hit was produced")

    def test_typescript_findunique_inside_a_loop_fires(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/report.ts",
                "export async function buildReport(ids: number[]): Promise<string[]> {\n  const rows: string[] = [];\n  for (const id of ids) {\n    rows.push(`tab ${id}`);\n  }\n  return rows;\n}\n",
                "export async function buildReport(ids: number[]): Promise<string[]> {\n  const rows: string[] = [];\n  for (const id of ids) {\n    const tab = await prisma.tab.findUnique({ where: { id } });\n    rows.push(tab ? tab.title : \"unknown\");\n  }\n  return rows;\n}\n",
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertTrue(hits, "catalog declares typescript for CR-PRF-001 but no ts hit was produced")

    def test_typescript_array_find_inside_a_loop_does_not_fire(self):
        # `Array.find` is a pure in-memory lookup, not a query. Treating `.find(`
        # as N+1 is the TypeScript equivalent of the `.get(` false positive.
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/report.ts",
                "export function summarize(items: number[][]): number[] {\n  return [];\n}\n",
                "export function summarize(items: number[][]): number[] {\n  const rows: number[] = [];\n  for (const item of items) {\n    const first = item.find((value) => value > 0);\n    rows.push(first ?? 0);\n  }\n  return rows;\n}\n",
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertFalse(hits, "Array.find inside a loop is not an N+1 query")

    def test_rust_fetch_one_inside_a_loop_fires(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "src/report.rs",
                "pub fn summary(ids: &[i64]) -> Vec<String> {\n    let mut rows = Vec::new();\n    for id in ids {\n        rows.push(format!(\"tab {}\", id));\n    }\n    rows\n}\n",
                "pub fn summary(ids: &[i64]) -> Vec<String> {\n    let mut rows = Vec::new();\n    for id in ids {\n        let title = lookup(id).fetch_one();\n        rows.push(title);\n    }\n    rows\n}\n",
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertTrue(hits, "catalog declares rust for CR-PRF-001 but no rust hit was produced")

    def test_go_query_outside_a_loop_does_not_fire(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            repo, base, head = _repo(
                tmp,
                "app/report.go",
                'package app\n\nimport "database/sql"\n\nfunc BuildReport(db *sql.DB, ids []int) ([]string, error) {\n\trows := []string{}\n\t_ = db\n\tfor _, id := range ids {\n\t\t_ = id\n\t\trows = append(rows, "tab")\n\t}\n\treturn rows, nil\n}\n',
                'package app\n\nimport "database/sql"\n\nfunc BuildReport(db *sql.DB, ids []int) ([]string, error) {\n\trows := []string{}\n\tif err := db.QueryRow("SELECT 1").Scan(); err != nil {\n\t\treturn nil, err\n\t}\n\tfor _, id := range ids {\n\t\t_ = id\n\t\trows = append(rows, "tab")\n\t}\n\treturn rows, nil\n}\n',
            )
            hits = _candidates(repo, base, head, PRF_001_CATALOG, ["CR-PRF-001"])
            self.assertFalse(hits, "a query outside the loop is not an N+1 pattern")


if __name__ == "__main__":
    unittest.main()
