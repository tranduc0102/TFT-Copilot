import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simulation.coverage import ROOT, coverage, status_text
from simulation.source import PATCHES, SPEC, apply_patches, digest


class SimulatorTests(unittest.TestCase):
    def test_current_catalog_is_not_executable_mechanics(self):
        report = coverage(19)
        total = 0
        for kind, rows in report['entities'].items():
            data = json.loads((ROOT / f'data/packs/set19/{kind}.json').read_text(encoding='utf-8'))
            expected = [r for group in data.values() for r in group] if isinstance(data, dict) else data
            self.assertEqual({r['apiName'] for r in rows}, {r['apiName'] for r in expected})
            self.assertTrue(all(r['combat_implementation'] in ['missing', 'experimental_partial'] for r in rows))
            total += len(expected)
        self.assertEqual(report['catalog_entities'], total)
        self.assertEqual(report['implemented_combat_entities'], 0)
        self.assertFalse(report['live_calibrated'])
        self.assertTrue(report['simulation_available'])
        self.assertFalse(report['complete_mechanics_available'])
        self.assertEqual(report['experimental_skill_entities'], 94)
        self.assertEqual(report['experimental_trait_entities'], 49)
        self.assertEqual(report['experimental_passive_entities'], 33)
        self.assertEqual(report['passive_champions_total'], 33)
        self.assertEqual(report['experimental_item_entities'], 140)
        self.assertEqual(report['experimental_augment_entities'], 357)
        self.assertEqual(report['experimental_combat_augment_entities'], 109)
        self.assertEqual(report['runtime_llm_calls'], 0)
        self.assertIn('chưa xác nhận', status_text(19))

    def test_patches_are_idempotent_and_reject_unrecognized_source(self):
        # Construct precisely the original blobs pinned by the manifest.
        import subprocess
        import os
        source = ROOT.parent / 'teamfight-simulator'
        if not (source / '.git').is_dir():
            self.skipTest('External source not downloaded')
        with tempfile.TemporaryDirectory() as temp:
            for p in PATCHES:
                # Other tests temporarily rebuild os.environ; Windows drops
                # empty GIT_CONFIG_VALUE_* entries during that rebuild.
                env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_CONFIG_')}
                original = subprocess.check_output(['git', '-C', str(source), 'show', SPEC['commit'] + ':' + p['path']], env=env).decode()
                target = Path(temp) / p['path']; target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(original, encoding='utf-8')
            def fake_git(directory, *args):
                return SPEC['commit'] if args == ('rev-parse', 'HEAD') else ''
            with patch('simulation.source.git', side_effect=fake_git):
                apply_patches(temp); apply_patches(temp)
                for p in PATCHES:
                    self.assertEqual(digest((Path(temp) / p['path']).read_text(encoding='utf-8')), p['patched_sha256'])
                target.write_text('unknown edits', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'Unexpected content'):
                    apply_patches(temp)
