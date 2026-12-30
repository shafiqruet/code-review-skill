"""Team check packs loaded from checks.custom_paths."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from common import ReviewError
from config import default_config
from pipeline import _catalog


class CustomPathTests(unittest.TestCase):
    def test_configured_custom_paths_directory_is_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "checks").mkdir()
            (repo / "checks" / "team.yaml").write_text(
                "checks:\n  - id: CR-COR-901\n    dimension: correctness\n    default_severity: major\n",
                encoding="utf-8",
            )
            config = default_config()
            _raw, checks = _catalog(config, repo)
            self.assertIn("CR-COR-901", {entry["id"] for entry in checks})

    def test_duplicate_check_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "checks").mkdir()
            (repo / "checks" / "dup.yaml").write_text(
                "checks:\n  - id: CR-COR-001\n    dimension: correctness\n    default_severity: major\n",
                encoding="utf-8",
            )
            with self.assertRaises(ReviewError) as caught:
                _catalog(default_config(), repo)
            self.assertIn("duplicate check id", caught.exception.message)

    def test_catalog_yaml_in_custom_paths_is_not_treated_as_a_pack(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "checks").mkdir()
            (repo / "checks" / "catalog.yaml").write_text(
                "pack_version: 1.0.0\nchecks:\n  - id: CR-COR-001\n",
                encoding="utf-8",
            )
            _raw, checks = _catalog(default_config(), repo)
            self.assertEqual(25, len(checks))


if __name__ == "__main__":
    unittest.main()
