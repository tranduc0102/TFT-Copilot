import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from backend import app as backend
from backend.knowledge import Knowledge
from scripts.tactics_pack import LiteralReader, catalog_entry, parse_static
from scripts import update_data as update
import test_data_update


class Season19Tests(unittest.TestCase):
    def test_both_season_bundles_verify_and_have_separate_knowledge(self):
        old, current = Knowledge(18), Knowledge(19)
        self.assertIn('S18', old.resident)
        self.assertIn('S19', current.resident)
        self.assertNotIn('拉克丝形态为其可变羁绊 +2', current.general)
        self.assertEqual(backend.KN.set_number, 19)

    def test_s19_references_localizations_recipes_and_codes_are_complete(self):
        kn = Knowledge(19)
        vi = json.loads((Path(__file__).resolve().parents[1] / 'data/packs/set19/localization.vi.json').read_text(encoding='utf-8'))
        traits = {t['apiName'] for t in kn.traits}
        component_names = {i['name'] for i in kn.items['component']}
        for entries in [kn.champions, kn.traits, kn.augments, *kn.items.values()]:
            self.assertEqual(len(entries), len({e['name'] for e in entries}))
            for entry in entries:
                self.assertTrue(vi['names'][entry['name']])
                self.assertTrue(vi['descriptions'].get(entry['apiName']))
        for champion in kn.champions:
            self.assertTrue(champion['planner_code'])
            self.assertIsInstance(champion['unlock'], list)
            self.assertTrue(all(isinstance(p, str) for p in champion['unlock']))
            self.assertTrue(all(t in {t['name'] for t in kn.traits} for t in champion['traits']))
        for item in kn.items['craftable'] + kn.items['emblem']:
            self.assertTrue(set(item['composition']) <= component_names)
        for item in kn.items['emblem']:
            self.assertTrue(item['traits'])
            self.assertTrue(set(item['traits']) <= traits)
            self.assertTrue(set(item['composition']) <= component_names)
        deathblade = next(i for i in kn.items['craftable'] if i['apiName'] == 'DA_Deathblade')
        self.assertEqual(deathblade['composition'], ['暴风大剑', '暴风大剑'])
        baron = next(c for c in kn.champions if c['apiName'] == 'DA_BaronNashor19')
        self.assertEqual(baron['cost'], 7)
        self.assertIn('Collect all 5 members', baron['unlock'][0])
        self.assertIn('Unlock required', kn.detail_text(baron['name']))
        self.assertTrue(kn.team_code([baron['name']]).endswith('TFTSet19'))

    def test_emblems_increment_exact_trait_and_akali_forms_are_exclusive(self):
        kn = Knowledge(19)
        emblem = kn.items['emblem'][0]
        trait = next(t for t in kn.traits if t['apiName'] == emblem['traits'][0])
        self.assertIn(trait['name'] + ': 1 ->', kn.analyze_comp([], [emblem['name']]))
        akalis = [c['name'] for c in kn.champions if c.get('exclusive_group') == 'Akali']
        self.assertEqual(len(akalis), 2)
        self.assertIn('mutually exclusive', kn.analyze_comp(akalis))

    def test_kda_counts_stars_and_missing_star_levels_fail_closed(self):
        kn = backend.KN
        kda = next(t['name'] for t in kn.traits if t['apiName'] == 'DA_KDA19')
        units = [c['name'] for c in kn.champions if kda in c['traits']][:2]
        self.assertIn('Incomplete verification', kn.analyze_comp(units))
        self.assertIn(kda + ': 5 -> 激活5档', kn.analyze_comp(units, stars=['2', '3']))
        emblem = next(i['name'] for i in kn.items['emblem'] if i['traits'] == ['DA_KDA19'])
        self.assertIn(kda + ': 7 -> 激活7档', kn.analyze_comp(units, [emblem], ['2', '3'], ['2']))
        structured = {'target_comp': [{'unit': units[0], 'star': 3, 'items': [emblem]}]}
        backend.attach_trait_check(structured)
        self.assertTrue(any(kda + ': 3 -> 激活3档' in line for line in structured['trait_check']))

    def test_s18_vision_cannot_process_s19_even_with_invalid_image(self):
        from vision.vision_api import app, health
        self.assertFalse(health()['supported'])
        self.assertFalse(health()['warm'])
        response = TestClient(app).post('/api/recognize', files={'image': ('s19.png', b'not an image', 'image/png')})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['detail']['code'], 'unsupported_vision_season')
        self.assertFalse(TestClient(backend.app).get('/api/data').json()['vision']['supported'])


class CatalogParsingTests(unittest.TestCase):
    def test_data_is_parsed_without_evaluating_javascript(self):
        raw = '{tier:5,cost:7,traits:[["a"]],sets:[190],unlock:!0,code:""}'
        record = catalog_entry('before,Unit19:' + raw + ',after:1', 'Unit19', ':{tier:')
        self.assertEqual(record['cost'], 7)
        self.assertTrue(record['unlock'])
        for raw in ['{cost:danger()}', '{cost:process.exit()}', '{cost:(()=>7)()}']:
            with self.assertRaises(ValueError):
                LiteralReader(raw).value()
        with self.assertRaises(ValueError):
            parse_static('window.data18=JSON.parse(`{}`)', 19)

    def test_other_season_item_feed_is_omitted_but_expert_feed_must_match(self):
        data, sources = test_data_update.SourceValidationTests().sources()
        data['tactics_game'] = {'season': 19}
        data['metatft_augments']['tft_set'] = 'TFTSet19'
        for source in sources.values():
            source['patch'] = '19.1'
        self.assertEqual(update.validate_sources(data, sources, 19), '19.1')
        self.assertIn('different', data['_exclude_metatft_items'])
        data['metatft_augments']['queue_id'] = 'pbe'
        with self.assertRaisesRegex(ValueError, 'wrong season or queue'):
            update.validate_sources(data, sources, 19)


if __name__ == '__main__':
    unittest.main()
