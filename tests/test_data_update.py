import copy
import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from backend.data_bundle import verify_bundle, text_sha256
from scripts import update_data as update


class SourceValidationTests(unittest.TestCase):
    def sources(self):
        timestamp = datetime.now(timezone.utc).timestamp()
        aperture = {"patch": {"_0": 16230}, "rankGroup": 1, "gameType": 0, "queue": 1100}
        payloads = {
            "cdragon_zh_cn": {"setData": [{"mutator": "TFTSet18"}]},
            "cdragon_vi_vn": {"setData": [{"mutator": "TFTSet18"}]},
            "tactics_comps": {"aperture": copy.deepcopy(aperture), "initialData": {"groups": [1]}},
            "tactics_units": {"aperture": copy.deepcopy(aperture), "statsData": {"lastUpdated": timestamp}},
            "tactics_items": {"aperture": copy.deepcopy(aperture), "statsData": {"lastUpdated": timestamp}},
            "metatft_items": {"tft_set": "TFTSet18", "queue_id": 1100, "updated": timestamp * 1000,
                "region_patch_adjustment": {"selected_patch": {"patch": "18.7"}, "global_patch": {"patch": "18.7"}}},
            "metatft_augments": {"tft_set": "TFTSet18", "queue_id": 1100, "updated": timestamp * 1000},
        }
        metadata = {key: {"patch": "18.7"} for key in ["tactics_comps", "tactics_units", "tactics_items"]}
        return payloads, metadata

    def test_consistent_sources_pass(self):
        data, metadata = self.sources()
        self.assertEqual(update.validate_sources(data, metadata, 18), "18.7")

    def test_mismatched_patch_is_rejected(self):
        data, metadata = self.sources()
        metadata["tactics_items"]["patch"] = "18.6"
        with self.assertRaisesRegex(ValueError, "patches disagree"):
            update.validate_sources(data, metadata, 18)

    def test_other_season_and_other_queue_are_rejected(self):
        for key, value in [("tft_set", "TFTSet19"), ("queue_id", 1160)]:
            data, metadata = self.sources()
            data["metatft_items"][key] = value
            with self.assertRaisesRegex(ValueError, "wrong season or queue"):
                update.validate_sources(data, metadata, 18)

    def test_mixed_filters_are_rejected(self):
        data, metadata = self.sources()
        data["tactics_units"]["aperture"]["rankGroup"] = 2
        with self.assertRaisesRegex(ValueError, "different filters"):
            update.validate_sources(data, metadata, 18)

    def test_stale_source_is_rejected(self):
        data, metadata = self.sources()
        data["tactics_units"]["statsData"]["lastUpdated"] -= 4 * 86400
        with self.assertRaisesRegex(ValueError, "older than 72 hours"):
            update.validate_sources(data, metadata, 18)

    def test_counts_and_percentages_are_distinct(self):
        counts = update.metrics({"count": 200, "place": 4.1, "top4": 120, "win": 30}, counts=True)
        percentages = update.metrics({"count": 200, "place": 4.1, "top4": 60, "won": 15})
        self.assertEqual(counts, percentages)
        self.assertEqual(counts["top4_pct"], 60)

    def test_invalid_statistics_are_rejected(self):
        for value in [float("nan"), 0, 9]:
            with self.assertRaises(ValueError):
                update.metrics({"count": 200, "place": value, "top4": 60, "won": 15})
        with self.assertRaises(ValueError):
            update.metrics({"count": 20, "place": 4, "top4": 21, "win": 2}, counts=True)

    def test_wrong_season_ids_never_map_by_reused_champion_name(self):
        champions = [{"name": "Ahri", "apiName": "DA_Ahri18", "planner_code": 1}]
        mapper = update.Mapper({"items": []}, {"number": 18, "champions": champions, "traits": []}, champions, [], {}, [])
        self.assertIsNone(mapper.get("unit", "DA_19_Ahri"))
        self.assertIn("DA_19_Ahri", mapper.other_season)
        self.assertNotIn("unit:DA_19_Ahri", mapper.unmapped)
        with self.assertRaises(ValueError):
            mapper.get("unit", "DA_19_Ahri", required=True)


class BundleTests(unittest.TestCase):
    def test_git_line_ending_conversion_does_not_invalidate_text_bundle(self):
        with tempfile.TemporaryDirectory(prefix="tft-line-ending-test-") as directory:
            root = Path(directory)
            file = root / "asset.json"
            file.write_bytes(b'{\r\n "name": "Karma"\r\n}\r\n')
            version = {"artifacts_sha256": {"asset.json": text_sha256(file.read_bytes())}}
            file.write_bytes(file.read_bytes().replace(b"\r\n", b"\n"))
            verify_bundle(root, version)
            file.write_bytes(file.read_bytes().replace(b"\n", b"\r\n"))
            verify_bundle(root, version)

    def test_modified_bundle_is_detected(self):
        with tempfile.TemporaryDirectory(prefix="tft-bundle-test-") as directory:
            root = Path(directory)
            file = root / "asset.json"
            file.write_bytes(b"original")
            version = {"artifacts_sha256": {"asset.json": hashlib.sha256(file.read_bytes()).hexdigest()}}
            verify_bundle(root, version)
            file.write_bytes(b"modified")
            with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                verify_bundle(root, version)

    def test_publish_failure_restores_previous_bundle(self):
        with tempfile.TemporaryDirectory(prefix="tft-publish-test-") as directory:
            root = Path(directory) / "project"
            stage = Path(directory) / "stage"
            for base in [root, stage]:
                (base / "data/packs/set18").mkdir(parents=True)
                (base / "knowledge").mkdir()
            for relative in ["data/packs/set18/units.json", "data/pool_overrides.json"]:
                (root / relative).write_text("old", encoding="utf-8")
                (stage / relative).write_text("new", encoding="utf-8")
            real_replace = update.os.replace
            calls = []
            def fail_second(source, destination):
                calls.append(destination)
                if len(calls) == 2:
                    raise OSError("simulated disk failure")
                real_replace(source, destination)
            with patch.object(update, "ROOT", root), patch.object(update.os, "replace", fail_second):
                with self.assertRaises(OSError):
                    update.publish(stage)
            self.assertEqual((root / "data/packs/set18/units.json").read_text(), "old")
            self.assertEqual((root / "data/pool_overrides.json").read_text(), "old")
            self.assertEqual(list(root.rglob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
