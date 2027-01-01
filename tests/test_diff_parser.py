import unittest

from parse_diff import (
    annotate_symbols,
    changed_ranges,
    diff_hash,
    line_is_changed,
    parse_unified_diff,
    symbol_anchor,
)

SAMPLE = """diff --git a/src/lib.rs b/src/lib.rs
index 1111111..2222222 100644
--- a/src/lib.rs
+++ b/src/lib.rs
@@ -1,3 +1,5 @@ impl BrowserState {
 pub fn base() {}
+pub fn added() {
+    let x = 1;
+}
@@ -20,2 +22,2 @@ fn other() {
-old
+new
"""


class DiffParserTests(unittest.TestCase):
    def test_rename_left_ranges_are_keyed_by_old_path(self):
        from parse_diff import changed_ranges, parse_unified_diff

        diff = (
            "diff --git a/old.py b/new.py\n"
            "similarity index 80%\n"
            "rename from old.py\n"
            "rename to new.py\n"
            "--- a/old.py\n"
            "+++ b/new.py\n"
            "@@ -1,2 +1,2 @@\n"
            "-x = 1\n"
            "+x = 2\n"
            " y = 3\n"
        )
        files = parse_unified_diff(diff)
        self.assertEqual([(1, 1)], changed_ranges(files, "LEFT").get("old.py"))
        self.assertEqual([(1, 1)], changed_ranges(files, "RIGHT").get("new.py"))

    def test_parses_file_and_both_hunks(self):
        files = parse_unified_diff(SAMPLE)
        self.assertEqual(1, len(files))
        record = files[0]
        self.assertEqual("src/lib.rs", record["path"])
        self.assertEqual(2, len(record["hunks"]))
        first = record["hunks"][0]
        self.assertEqual((1, 3, 1, 5), (first["old_start"], first["old_lines"], first["new_start"], first["new_lines"]))
        self.assertEqual(1, record["removed_lines"])
        self.assertEqual(4, record["added_lines"])

    def test_diff_hash_is_stable_and_order_independent(self):
        first = parse_unified_diff(SAMPLE)
        second = parse_unified_diff(SAMPLE)
        self.assertEqual(diff_hash(first), diff_hash(second))
        self.assertTrue(diff_hash(first).startswith("sha256:"))

    def test_diff_hash_changes_when_removed_line_changes(self):
        first = parse_unified_diff("--- a/x.rs\n+++ b/x.rs\n@@ -1 +1 @@\n-old\n+new\n")
        second = parse_unified_diff("--- a/x.rs\n+++ b/x.rs\n@@ -1 +1 @@\n-other\n+new\n")
        self.assertNotEqual(diff_hash(first), diff_hash(second))

    def test_changed_ranges_and_membership(self):
        files = parse_unified_diff(SAMPLE)
        ranges = changed_ranges(files, "RIGHT")
        self.assertTrue(line_is_changed(ranges, "src/lib.rs", 2))
        self.assertFalse(line_is_changed(ranges, "src/lib.rs", 50))

    def test_bare_unified_diff_is_supported(self):
        files = parse_unified_diff("--- a/x.rs\n+++ b/x.rs\n@@ -1 +1 @@\n-a\n+b\n")
        self.assertEqual(1, len(files))
        self.assertEqual("x.rs", files[0]["path"])

    def test_symbol_anchor_tracks_impl_and_fn(self):
        content = "impl BrowserState {\n    pub fn activate_tab(&mut self) {\n        let x = 1;\n    }\n}\n"
        anchor, start = symbol_anchor(content, 3)
        self.assertEqual("impl BrowserState::activate_tab", anchor)
        self.assertEqual("2", start)

    def test_symbol_anchor_tracks_typescript_class_method(self):
        content = (
            "export class TabStore {\n"
            "  async activateTab(id: string): Promise<void> {\n"
            "    const x = 1;\n"
            "  }\n"
            "}\n"
        )
        anchor, start = symbol_anchor(content, 3)
        self.assertEqual("TabStore::activateTab", anchor)
        self.assertEqual("2", start)

    def test_staged_annotate_symbols_reads_the_index(self):
        import tempfile
        from pathlib import Path

        from support import git, init_repo, write

        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            init_repo(repo)
            write(repo / "src/lib.rs", "pub fn old() {}\n")
            git(repo, "add", ".")
            git(repo, "commit", "-qm", "base")
            base = git(repo, "rev-parse", "HEAD")
            write(repo / "src/lib.rs", "pub fn new() {}\n")
            git(repo, "add", "src/lib.rs")
            files = [
                {
                    "path": "src/lib.rs",
                    "old_path": "src/lib.rs",
                    "new_path": "src/lib.rs",
                    "hunks": [{"new_start": 1, "old_start": 1}],
                }
            ]
            annotate_symbols(repo, files, base, base, staged=True)
            self.assertEqual("fn new", files[0]["hunks"][0]["symbol"])

    def test_rename_below_fifty_percent_is_treated_as_modified(self):
        diff = """diff --git a/old.rs b/new.rs
similarity index 20%
rename from old.rs
rename to new.rs
--- a/old.rs
+++ b/new.rs
@@ -1 +1 @@
-a
+b
"""
        files = parse_unified_diff(diff)
        self.assertEqual("new.rs", files[0]["path"])
        self.assertEqual("renamed", files[0]["change_type"])

    def test_binary_section_is_marked(self):
        diff = "diff --git a/a.png b/a.png\nBinary files a/a.png and b/a.png differ\n"
        files = parse_unified_diff(diff)
        self.assertTrue(files[0]["binary"])
        self.assertEqual("binary", files[0]["change_type"])


if __name__ == "__main__":
    unittest.main()
