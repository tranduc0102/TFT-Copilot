import json
import unittest
from backend import app as backend


class MetaKnowledgeTests(unittest.TestCase):
    def test_overview_uses_the_loaded_patch_and_source_filters(self):
        result = json.loads(backend.KN.lookup_meta([]))
        self.assertEqual(result["patch"], backend.KN.version["patch"])
        self.assertEqual(result["set"], backend.KN.set_number)
        self.assertTrue(result["comps"])
        self.assertEqual(result["sources"][0]["rank"], "Diamond+")
        self.assertIn("expert", result["sources"][1]["augment_rating"])

    def test_vietnamese_names_resolve_to_current_meta_and_unknowns_are_explicit(self):
        result = json.loads(backend.KN.lookup_meta(["Varus", "not-a-real-unit"]))
        self.assertTrue(any(row["name"] == "韦鲁斯" for row in result["units"]))
        self.assertIn("not-a-real-unit", result["no_entity_statistics"])
        self.assertNotIn("Varus", result["no_entity_statistics"])
        self.assertFalse(any(row["name"] == "not-a-real-unit" for row in result["units"]))

    def test_composition_codes_and_members_match_current_pack(self):
        for comp in backend.KN.meta_stats["comps"]:
            self.assertEqual(comp["team_code"], backend.KN.team_code(comp["team"]))
            self.assertTrue(all(name in backend.KN.index for name in comp["team"]))
            self.assertEqual(comp["scope"], "composition_group")

    def test_expert_tiers_do_not_claim_win_rates(self):
        for tier in backend.KN.meta_stats["augment_tiers"]:
            self.assertEqual(tier["kind"], "expert_tier")
            self.assertNotIn("win_pct", tier)
        self.assertIn("lookup_meta", backend.TOOL_HANDLERS)
        self.assertIn("call lookup_meta", backend.KN.system_prompt())


if __name__ == "__main__":
    unittest.main()
