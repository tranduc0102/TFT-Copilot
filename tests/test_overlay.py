import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

from overlay.catalog import Catalog, win_interval
from overlay.matchup import compare, validate_board, trait_counts, battlefield_position, hex_distance


class OverlayDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(19)

    def test_win_rate_interval_reflects_sample_size_not_personal_match_probability(self):
        low, high = win_interval(50, 100)
        self.assertAlmostEqual(low, 40.383, places=2)
        self.assertAlmostEqual(high, 59.617, places=2)
        a, b = win_interval(50, 10000)
        self.assertLess(b - a, high - low)
        for p in [0, 100]:
            a, b = win_interval(p, 1)
            self.assertTrue(0 <= a <= b <= 100)
        with self.assertRaises(ValueError): win_interval(5, 0)

    def test_reference_search_sort_sample_filters_and_source_scope(self):
        catalog = self.catalog
        results = catalog.query('units', 'elise', minimum=0)
        self.assertEqual(len(results), 1)
        self.assertEqual(catalog.title(results[0]), 'Elise')
        results = catalog.query('units', minimum=100, sort='win_pct')
        values = [e['stats']['win_pct'] for e in results]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertTrue(all(e['stats']['games'] >= 100 for e in results))
        self.assertFalse(catalog.query('comps', minimum=100000000))
        comp = catalog.query('comps', minimum=0)[0]
        detail = catalog.details(comp)
        self.assertIn('thuộc cả nhóm', detail)
        self.assertIn('Bàn đại diện', detail)
        augment = catalog.query('augments', minimum=0)[0]
        self.assertNotIn('win_pct', augment['stats'] or {})
        self.assertIn('không phải tỷ lệ thắng', catalog.details(augment))

    def test_two_boards_validate_and_comparison_never_invents_probability(self):
        own = [{'unit': 'Elise', 'star': 2, 'items': [], 'pos': [0, 3]}]
        enemy = [{'unit': 'Lillia', 'star': 3, 'items': [], 'pos': [3, 1]}]
        result = compare(self.catalog, own, enemy)
        self.assertIsNone(result['win_probability'])
        self.assertEqual(result['own']['units'], 1)
        self.assertEqual(result['own']['stars'], {2: 1})
        self.assertEqual(result['enemy']['stars'], {3: 1})
        self.assertIn('mô phỏng', result['probability_reason'])
        for change in [{'pos': [4, 0]}, {'star': True}, {'star': 5}, {'items': ['unknown']}, {'unit': 'Karma'}]:
            invalid = copy.deepcopy(own); invalid[0].update(change)
            with self.assertRaises(ValueError): validate_board(self.catalog, invalid)
        with self.assertRaises(ValueError): validate_board(self.catalog, own + own)
        with self.assertRaises(ValueError): compare(self.catalog, own, [])

    def test_kda_stars_emblem_holder_and_exclusive_akali_forms(self):
        catalog = self.catalog
        kda = next(t['name'] for t in catalog.kn.traits if t['apiName'] == 'DA_KDA19')
        emblem = next(i['name'] for i in catalog.kn.items['emblem'] if i['traits'] == ['DA_KDA19'])
        board = validate_board(catalog, [
            {'unit': 'Neeko', 'star': 2, 'pos': [0, 0], 'items': [emblem]},
            {'unit': 'Lillia', 'star': 3, 'pos': [0, 1], 'items': []},
            {'unit': 'Elise', 'star': 2, 'pos': [0, 2], 'items': [emblem]}])
        self.assertEqual(trait_counts(catalog, board)[kda], 7)
        akalis = [c for c in catalog.kn.champions if c.get('exclusive_group') == 'Akali']
        with self.assertRaisesRegex(ValueError, 'hai dạng'):
            validate_board(catalog, [{'unit': c['name'], 'star': 1, 'pos': [0, i], 'items': []} for i, c in enumerate(akalis)])

    def test_positions_are_opposing_halves_and_distance_is_symmetric(self):
        own, enemy = battlefield_position([0, 0]), battlefield_position([0, 6], enemy=True)
        self.assertEqual(own, (4, 0)); self.assertEqual(enemy, (3, 0))
        self.assertEqual(hex_distance(own, enemy), 1)
        self.assertEqual(hex_distance(enemy, own), 1)
        self.assertEqual(hex_distance(own, own), 0)


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Optional overlay dependencies not installed')
class OverlayWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_draft_edit_invalidates_analysis_and_pin_and_positions_persist(self):
        from PySide6.QtCore import QSettings, Qt
        from overlay.window import OverlayWindow
        with tempfile.TemporaryDirectory(prefix='tft-overlay-test-') as directory:
            settings = QSettings(str(Path(directory) / 'test.ini'), QSettings.Format.IniFormat)
            window = OverlayWindow(settings=settings, system_integration=False)
            window.own.apply([{'unit': 'Elise', 'star': 2, 'pos': [0, 3], 'items': []}])
            window.enemy.apply([{'unit': 'Lillia', 'star': 3, 'pos': [3, 0], 'items': []}])
            window.analyze()
            self.assertIn('Tỷ lệ thắng đối đầu: chưa xác định', window.match_result.toPlainText())
            self.assertIn('Bàn đối thủ', window.match_result.toPlainText())
            window.own.move_to(3, 2)
            self.assertEqual(window.own.board[0]['pos'], [3, 2])
            self.assertIn('Bàn đấu đã đổi', window.match_result.toPlainText())
            entry = window.selected_entry(); window.toggle_pin()
            self.assertIn(entry['key'], window.pins)
            self.assertTrue(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
            window.cleanup(); window.deleteLater(); self.app.processEvents()
            restored = OverlayWindow(settings=settings, system_integration=False)
            self.assertEqual(restored.own.board[0]['pos'], [3, 2])
            self.assertEqual(restored.enemy.board[0]['star'], 3)
            self.assertIn(entry['key'], restored.pins)
            restored.cleanup(); restored.deleteLater(); self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
