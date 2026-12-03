import copy
import json
import os
import random
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from simulation.season19 import ROOT, Cancelled, Season19, distance, resistance_multiplier, hex_line, first_intercept


def board(unit='Elise', star=1, pos=None, items=None):
    return [{'unit': unit, 'star': star, 'pos': pos or [0, 3], 'items': items or []}]


class Season19CombatTests(unittest.TestCase):
    def setUp(self): self.engine = Season19()

    def test_armor_formula_and_hex_rotation(self):
        self.assertEqual(resistance_multiplier(0), 1)
        self.assertEqual(resistance_multiplier(100), .5)
        self.assertEqual(resistance_multiplier(-100), 1.5)
        self.assertEqual(distance((3, 4), (3, 3)), 1)
        for a, b in [((1,2),(5,6)), ((0,0),(6,7))]:
            self.assertEqual(distance(a,b), distance((6-a[0],7-a[1]),(6-b[0],7-b[1])))

    def test_elise_ray_stops_at_first_enemy_and_replay_has_aoe(self):
        entries = self.engine.prepare(board('Ziggs',pos=[3,3])+board('Taric',pos=[0,3]), 1, 'skills')
        back, front = [self.engine.fighter(entry,i) for i,entry in enumerate(entries)]
        back.pos=(3,1)  # Straight ray through the front hex, not along its edge.
        start = (3,4)
        self.assertEqual(hex_line(start,back.pos)[0],start)
        self.assertEqual(hex_line(start,back.pos)[-1],back.pos)
        self.assertIs(first_intercept(start,back,[back,front]),front)
        front.hp=0
        self.assertIs(first_intercept(start,back,[back,front]),back)
        sample=json.loads((ROOT/'examples/simulator-set19.json').read_text())
        result=self.engine.simulate(**sample,trials=1)
        effects=[e for f in result['replay'] for e in f['effects']]
        self.assertTrue(any(e['kind']=='bomb' and e['radius']==1 for e in effects))

    def test_simultaneous_lethal_attacks_produce_draw(self):
        units = [self.engine.fighter(self.engine.prepare(board(), side, 'basic')[0], side) for side in [0,1]]
        for unit in units:
            unit.hp = unit.max_hp = 10; unit.ad = 20; unit.armor = 0; unit.crit = 0
        outcome, seconds, frames = self.engine.combat(units, random.Random(1), 'basic', 1, True, None)
        self.assertEqual(outcome, 'draw')
        self.assertTrue(all(u.hp == 0 for u in units))
        self.assertTrue(all(u.damage == 10 for u in units))
        self.assertLess(seconds, 1)

    def test_item_stats_and_casts_are_applied(self):
        entry = self.engine.prepare(board('Taric', items=['DA_WarmogsArmor']), 0, 'skills')[0]
        unit = self.engine.fighter(entry, 0)
        self.assertAlmostEqual(unit.hp, (700 + 550)*1.18)
        sample = json.loads((ROOT / 'examples/simulator-set19.json').read_text())
        result = self.engine.simulate(**sample, trials=10)
        self.assertGreater(result['units'][0]['shielding'], 0)
        self.assertGreater(result['units'][1]['casts'], 0)
        self.assertGreater(result['units'][2]['healing'], 0)
        self.assertEqual(result['runtime_llm_calls'], 0)
        self.assertFalse(result['live_calibrated'])
        self.assertIsNone(result['live_win_probability'])
        for unit in result['replay'][0]['units']:
            self.assertIn(unit['apiName'], self.engine.units)
            self.assertIn('items', unit)

    def test_bundled_champion_and_item_artwork_matches_sources(self):
        import hashlib
        from simulation.portraits import DIRECTORY, records, portrait_path
        for kind, count in [('champions',94),('items',140)]:
            images = records(kind)
            self.assertEqual(len(images),count)
            for api, record in images.items():
                data = portrait_path(api,kind).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(),record['sha256'])
                self.assertEqual(len(data),record['bytes'])

    def test_repeated_seed_matches_and_timeout_is_not_a_loss(self):
        a = self.engine.simulate(board('Ziggs'), board('Neeko'), trials=15, seed=90)
        b = self.engine.simulate(board('Ziggs'), board('Neeko'), trials=15, seed=90)
        a.pop('compute_seconds'); b.pop('compute_seconds')
        self.assertEqual(a,b)
        result = self.engine.simulate(board(), board(), trials=3, max_seconds=1, mode='basic')
        self.assertEqual(result['unresolved'], 3)
        self.assertEqual(result['own_wins']+result['enemy_wins']+result['draws'], 0)
        self.assertIsNone(result['model_win_pct'])
        self.assertIsNone(result['model_sampling_interval_95'])

    def test_partial_mechanics_and_invalid_board_fail_explicitly(self):
        for own in [board('Zoe'), board(items=['DA_RedBuff']), board(star=4), board(pos=[4,0]), board()+board()]:
            with self.assertRaises(ValueError): self.engine.simulate(own, board(), trials=1)
        for options in [{'trials': True}, {'seed': -1}, {'mode': 'full'}, {'max_seconds': float('nan')}]:
            with self.assertRaises(ValueError): self.engine.simulate(board(), board(), **options)
        with self.assertRaises(Cancelled): self.engine.simulate(board(), board(), cancelled=lambda: True)

    def test_every_catalog_champion_can_run_basic_mode_without_spell_fallback(self):
        for unit in self.engine.champions:
            result = self.engine.simulate(board(unit['apiName']), board(), trials=1, mode='basic', max_seconds=1)
            self.assertEqual(result['units'][0]['casts'], 0)
            self.assertTrue(result['limitations'][0].startswith('Chỉ đánh thường'))

    def test_every_experimental_spell_runs_and_mirror_has_no_large_side_bias(self):
        for api in self.engine.rules['skills']:
            result = self.engine.simulate(board(api, star=2), board('Taric', star=2), trials=1)
            if api != 'DA_Kennen19': self.assertGreater(result['units'][0]['casts'], 0, api)
            self.assertGreater(result['units'][0]['damage']+result['units'][0]['shielding'], 0)
        result = self.engine.simulate(board('Ziggs',star=2), board('Ziggs',star=2), trials=500)
        self.assertEqual(result['unresolved'], 0)
        # A broad statistical control, not evidence of real-game calibration.
        self.assertLess(abs(result['own_wins']-result['enemy_wins']), 100)


class SimulationApiTests(unittest.TestCase):
    def test_page_catalog_simulation_and_errors_never_call_llm(self):
        from backend import app as backend
        client = TestClient(backend.app)
        with patch.object(backend, 'llm', side_effect=AssertionError('No runtime LLM allowed')):
            self.assertEqual(client.get('/battle').status_code, 200)
            catalog = client.get('/api/simulation/catalog').json()
            self.assertEqual(len(catalog['champions']), 94)
            self.assertEqual(len(catalog['items']), 25)
            for row in [catalog['champions'][0],catalog['items'][0]]:
                self.assertTrue(row['icon'].startswith('/static/assets/set19/'))
                self.assertEqual(client.get(row['icon']).status_code,200)
            sample = json.loads((ROOT / 'examples/simulator-set19.json').read_text())
            payload = {**sample, 'trials': 3}
            response = client.post('/api/simulation', json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['trials'], 3)
            self.assertEqual(response.json()['runtime_llm_calls'], 0)
            self.assertEqual(client.post('/api/simulation', json={**payload,'trials':201}).status_code, 422)
            self.assertEqual(client.post('/api/simulation', json={**payload,'own':board('Zoe')}).status_code, 422)
            self.assertEqual(client.post('/api/simulation', json={**payload,'trials':True}).status_code, 422)
            self.assertTrue(backend._simulation_slot.acquire(blocking=False))
            try: self.assertEqual(client.post('/api/simulation', json=payload).status_code, 429)
            finally: backend._simulation_slot.release()


@unittest.skipUnless(__import__('importlib').util.find_spec('PySide6'), 'No Qt')
class BattleWidgetTests(unittest.TestCase):
    def test_worker_replay_and_stale_results(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from overlay.window import OverlayWindow
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            window = OverlayWindow(settings=QSettings(str(Path(directory)/'test.ini'), QSettings.Format.IniFormat), system_integration=False)
            panel = window.battle
            self.assertTrue(any(window.tabs.tabText(i)=='Giả lập trận chiến' for i in range(window.tabs.count())))
            panel.load_sample(); panel.trials.setValue(10); panel.run()
            deadline = time.monotonic()+5
            while panel.worker and time.monotonic()<deadline: QTest.qWait(20)
            self.assertIsNone(panel.worker)
            self.assertIsNotNone(panel.result, panel.status.text())
            self.assertIn('Chưa phải xác suất thắng trận thật', panel.output.toPlainText())
            self.assertGreater(len(panel.frames),1)
            panel.timeline.setValue(len(panel.frames)-1)
            panel.canvas.grab()  # Exercise actual paintEvent and geometry.
            self.assertTrue(panel.canvas.portraits)
            self.assertTrue(all(not picture.isNull() for picture in panel.canvas.portraits.values()))
            panel.own.move_to(1,2)
            self.assertIsNone(panel.result)
            self.assertFalse(panel.export.isEnabled())
            window.cleanup(); window.deleteLater(); app.processEvents()
