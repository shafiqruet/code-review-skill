import unittest
from pathlib import Path

from support import ROOT

from config import default_config
from validate import check_all, validate_catalog, validate_instance, validate_named


class SchemaTests(unittest.TestCase):
    def test_check_suite_is_green(self):
        errors = check_all()
        self.assertEqual([], errors)

    def test_validator_rejects_invalid_uri_format(self):
        errors = validate_instance("not a uri", {"type": "string", "format": "uri"})
        self.assertTrue(errors)
        self.assertEqual([], validate_instance("https://example.com/a", {"type": "string", "format": "uri"}))

    def test_default_config_validates(self):
        config = default_config()
        self.assertEqual([], validate_named(config, "config-1.0.json"))

    def test_catalog_has_twenty_five_checks(self):
        catalog, errors = validate_catalog()
        self.assertEqual([], errors)
        self.assertEqual(25, len(catalog["checks"]))
        self.assertEqual("1.0.0", catalog["pack_version"])

    def test_every_fixture_has_the_three_required_files(self):
        for check_dir in sorted((ROOT / "checks" / "fixtures").glob("CR-*")):
            for name in ("failing.diff", "passing.diff", "expected.json"):
                self.assertTrue((check_dir / name).exists(), f"{check_dir.name}/{name}")

    def test_fixture_expected_matches_catalog_metadata(self):
        catalog, _ = validate_catalog()
        by_id = {entry["id"]: entry for entry in catalog["checks"]}
        for check_dir in sorted((ROOT / "checks" / "fixtures").glob("CR-*")):
            expected = (check_dir / "expected.json").read_text(encoding="utf-8")
            self.assertIn(f'"check_id": "{check_dir.name}"', expected)
            self.assertTrue(by_id[check_dir.name]["default_severity"] in {"blocker", "major", "minor", "nit"})


if __name__ == "__main__":
    unittest.main()
