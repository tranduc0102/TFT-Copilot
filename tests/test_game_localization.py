import unittest
from fastapi.testclient import TestClient
from backend import app as backend


class GameLocalizationTests(unittest.TestCase):
    def test_vietnamese_alias_lookup_preserves_canonical_details_and_team_code(self):
        self.assertEqual(backend.KN.lookup(["Elise"]), backend.KN.lookup(["伊莉丝"]))
        self.assertEqual(backend.KN.lookup(["Khu Giao Dịch"]), backend.KN.lookup(["DD街区"]))
        self.assertEqual(backend.KN.team_code(["Elise"]), backend.KN.team_code(["伊莉丝"]))

    def test_api_adds_display_data_without_replacing_canonical_values(self):
        client = TestClient(backend.app, base_url="http://remote.example", client=("192.168.1.10", 50000))
        data = client.get("/api/data").json()
        labels = data["localization"]["vi"]["names"]
        self.assertEqual(labels["DD街区"], "Khu Giao Dịch")
        augment = next(a for a in data["augments"] if a["apiName"].lower() == "da_tradesector")
        self.assertEqual(augment["name"], "DD街区")
        self.assertTrue(all(a["name"] in labels for a in data["augments"]))


if __name__ == "__main__":
    unittest.main()
