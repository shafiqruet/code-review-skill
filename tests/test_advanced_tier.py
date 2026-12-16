"""Contract tests for the v1.5 advanced tier (§18) config, check, and finding schemas.

These lock the additive contract only; no advanced layer executes yet. A default
run must stay byte-identical to §4: nothing outside the additive keys changes.
"""

import copy
import json
import unittest

from support import ROOT

from config import default_config, deep_merge
from validate import validate_catalog, validate_named


def config_with(overrides: dict) -> dict:
    return deep_merge(default_config(), overrides)


def example_finding() -> dict:
    report = json.loads((ROOT / "examples" / "report.json").read_text(encoding="utf-8"))
    return copy.deepcopy(report["findings"][0])


def catalog_check() -> dict:
    catalog, errors = validate_catalog()
    assert errors == []
    return copy.deepcopy(catalog["checks"][0])


class AdvancedConfigTests(unittest.TestCase):
    def test_default_config_declares_the_advanced_tier(self):
        advanced = default_config()["advanced"]
        self.assertEqual("auto", advanced["enabled"])

    def test_advanced_enabled_accepts_only_off_auto_or_on(self):
        for mode in ("off", "auto", "on"):
            self.assertEqual([], validate_named(config_with({"advanced": {"enabled": mode}}), "config-1.0.json"))
        self.assertTrue(validate_named(config_with({"advanced": {"enabled": "sometimes"}}), "config-1.0.json"))

    def test_a_layer_accepts_a_scalar_mode_or_an_object(self):
        self.assertEqual([], validate_named(config_with({"advanced": {"mutation": "auto"}}), "config-1.0.json"))
        self.assertEqual(
            [],
            validate_named(
                config_with({"advanced": {"mutation": {"mode": "on", "max_mutants": 100, "max_minutes": 15}}}),
                "config-1.0.json",
            ),
        )
        self.assertTrue(
            validate_named(config_with({"advanced": {"mutation": {"mode": "on", "max_mutants": 0}}}), "config-1.0.json")
        )

    def test_impact_and_ensemble_knobs_are_bounded(self):
        self.assertEqual(
            [],
            validate_named(
                config_with({"advanced": {"impact": {"mode": "auto", "max_hops": 2, "max_nodes": 200}}}),
                "config-1.0.json",
            ),
        )
        self.assertEqual(
            [],
            validate_named(
                config_with({"advanced": {"ensemble": {"mode": "auto", "k": 3, "near_block_band": 0.05}}}),
                "config-1.0.json",
            ),
        )
        self.assertTrue(
            validate_named(
                config_with({"advanced": {"ensemble": {"mode": "auto", "k": 9, "near_block_band": 0.05}}}),
                "config-1.0.json",
            )
        )

    def test_architecture_knobs_match_the_plan_defaults(self):
        advanced = default_config()["advanced"]
        self.assertEqual(25, advanced["architecture"]["max_new_transitive"])
        self.assertIn("Apache-2.0", advanced["architecture"]["allowed_licenses"])
        self.assertIn("MIT", advanced["architecture"]["allowed_licenses"])

    def test_unknown_layer_is_rejected(self):
        self.assertTrue(
            validate_named(config_with({"advanced": {"crystal_ball": "auto"}}), "config-1.0.json")
        )


class AdvancedCheckCatalogTests(unittest.TestCase):
    def test_check_schema_accepts_the_additive_advanced_flag(self):
        record = catalog_check()
        record["advanced"] = True
        self.assertEqual([], validate_named(record, "check-1.0.json"))
        record["advanced"] = "yes"
        self.assertTrue(validate_named(record, "check-1.0.json"))

    def test_check_id_pattern_admits_the_advanced_areas(self):
        for area in ("IMP", "TNT", "MUT", "UNS", "INT", "ARC"):
            record = catalog_check()
            record["id"] = f"CR-{area}-001"
            errors = validate_named(record, "check-1.0.json")
            self.assertEqual([], [e for e in errors if "pattern" in e and "id" in e], area)


class AdvancedFindingTests(unittest.TestCase):
    def test_finding_accepts_an_analysis_annotation(self):
        finding = example_finding()
        finding["analysis"] = {"layer": "impact", "tool": "tree-sitter", "degraded": False}
        self.assertEqual([], validate_named(finding, "finding-1.0.json"))

    def test_analysis_requires_layer_and_tool(self):
        finding = example_finding()
        finding["analysis"] = {"layer": "impact"}
        self.assertTrue(validate_named(finding, "finding-1.0.json"))

    def test_analysis_tool_missing_is_invalid(self):
        # Probe-and-degrade contract (§18.13): a finding cannot claim a layer
        # whose tool was absent; only degraded fallbacks may exist, marked as such.
        finding = example_finding()
        finding["analysis"] = {"layer": "dataflow", "tool": "missing"}
        self.assertTrue(validate_named(finding, "finding-1.0.json"))

    def test_analysis_layer_must_be_a_known_layer(self):
        finding = example_finding()
        finding["analysis"] = {"layer": "horoscope", "tool": "model"}
        self.assertTrue(validate_named(finding, "finding-1.0.json"))

    def test_detected_by_accepts_the_advanced_reviewers(self):
        for reviewer in ("impact", "dataflow", "mutation_gap", "unsafe_auditor", "intent"):
            finding = example_finding()
            finding["detected_by"] = [reviewer]
            self.assertEqual([], validate_named(finding, "finding-1.0.json"), reviewer)


if __name__ == "__main__":
    unittest.main()
