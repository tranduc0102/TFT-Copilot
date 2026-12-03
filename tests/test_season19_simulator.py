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
        for own in [board('NotAChampion'), board(items=['NotAnItem']), board(star=4), board(pos=[4,0]), board()+board()]:
            with self.assertRaises(ValueError): self.engine.simulate(own, board(), trials=1)
        for options in [{'trials': True}, {'seed': -1}, {'mode': 'full'}, {'max_seconds': float('nan')}]:
            with self.assertRaises(ValueError): self.engine.simulate(board(), board(), **options)
        with self.assertRaises(Cancelled): self.engine.simulate(board(), board(), cancelled=lambda: True)

    def test_every_catalog_champion_can_run_basic_mode_without_spell_fallback(self):
        for unit in self.engine.champions:
            result = self.engine.simulate(board(unit['apiName']), board(), trials=1, mode='basic', max_seconds=1)
            self.assertEqual(result['units'][0]['casts'], 0)
            self.assertGreater(result['units'][0]['max_hp'], 0, unit['apiName'])
            self.assertTrue(result['limitations'][0].startswith('Chỉ đánh thường'))

    def test_every_experimental_spell_runs_and_mirror_has_no_large_side_bias(self):
        self.assertEqual(len(self.engine.rules['skills']), 94)
        self.assertEqual(set(self.engine.handlers), {u['apiName'] for u in self.engine.champions})
        for api in self.engine.rules['skills']:
            result = self.engine.simulate(
                board(api, star=2),
                board('Taric', star=3, items=['DA_WarmogsArmor']),
                trials=1, seed=1901,
            )
            u = result['units'][0]
            self.assertGreater(u['max_hp'], 0, api)
            if self.engine.units[api]['stats']['mana'] != '0/0':
                self.assertGreater(u['casts'], 0, api)
            self.assertGreater(u['damage']+u['shielding']+u['healing'], 0, api)
        result = self.engine.simulate(board('Ziggs',star=2), board('Ziggs',star=2), trials=500)
        self.assertEqual(result['unresolved'], 0)
        # A broad statistical control, not evidence of real-game calibration.
        self.assertLess(abs(result['own_wins']-result['enemy_wins']), 100)

    def test_bonus_hp_full_mana_and_new_passives_skills(self):
        # Sett passive (+30% max HP from all sources) + Warmog bonus HP breakdown
        sett_entry = self.engine.prepare(board('Sett', star=2, items=['DA_WarmogsArmor']), 0, 'skills')[0]
        sett = self.engine.fighter(sett_entry, 0, mode='skills')
        base_hp = 700 * 1.8
        after_warmog = (base_hp + 550) * 1.18
        self.assertAlmostEqual(sett.base_max_hp, base_hp)
        self.assertAlmostEqual(sett.item_bonus_hp, after_warmog - base_hp)
        self.assertAlmostEqual(sett.passive_bonus_hp, after_warmog * 0.30)
        self.assertAlmostEqual(sett.max_hp, after_warmog * 1.30)
        # Basic mode disables Sett passive bonus HP
        sett_basic = self.engine.fighter(sett_entry, 0, mode='basic')
        self.assertEqual(sett_basic.passive_bonus_hp, 0)
        self.assertAlmostEqual(sett_basic.max_hp, after_warmog)
        # Renekton gains permanent skill bonus HP on cast, visible in replay and summary
        ren = self.engine.simulate(board('Renekton', star=2), board('Taric', star=2), trials=1, seed=1901)
        self.assertGreater(ren['units'][0]['skill_bonus_hp'], 0)
        self.assertGreater(ren['units'][0]['bonus_hp'], 0)
        self.assertEqual(ren['units'][0]['max_mana'], 110)
        self.assertEqual(ren['units'][0]['start_mana'], 60)
        last_ren = next(u for u in ren['replay'][-1]['units'] if u['apiName'] == 'DA_Renekton19')
        self.assertGreater(last_ren['skill_bonus_hp'], 0)
        self.assertIn('mana', last_ren)
        self.assertIn('max_mana', last_ren)
        # Olaf passive: heals on attack and revives once on lethal blow
        olaf = self.engine.simulate(board('Olaf', star=1), board('Karthus', star=3, items=['DA_RabadonsDeathcap']), trials=1, seed=1901)
        self.assertGreater(olaf['units'][0]['healing'], 600)
        # Gnar 0/3 attack-counter passive throws boulder and stacks AS
        gnar = self.engine.simulate(board('Gnar', star=2), board('Taric', star=2), trials=1, seed=1901)
        self.assertEqual(gnar['units'][0]['max_mana'], 3)
        self.assertGreater(gnar['units'][0]['casts'], 0)
        # Zoe overkill bounce hits a second enemy when the first dies
        zoe_res = self.engine.simulate(
            board('Zoe', star=3, pos=[3, 3], items=['DA_BlueBuff']),
            board('Neeko', star=1, pos=[3, 3]) + board('Taric', star=1, pos=[3, 2]),
            trials=1, seed=1901,
        )
        self.assertEqual(zoe_res['own_wins'], 1)
        # Last Whisper applies armor sunder on physical abilities too, and IE lets physical abilities crit
        varus_no_ie = self.engine.simulate(board('Varus', star=2), board('Taric', star=2), trials=10, seed=7)
        varus_ie_lw = self.engine.simulate(board('Varus', star=2, items=['DA_InfinityEdge', 'DA_LastWhisper']), board('Taric', star=2), trials=10, seed=7)
        self.assertGreater(varus_ie_lw['units'][0]['damage'], varus_no_ie['units'][0]['damage'])
        # Annie applies shield, cone burn/wound
        annie = self.engine.simulate(board('Annie', star=2), board('Lillia', star=2), trials=1, seed=1901)
        self.assertGreater(annie['units'][0]['shielding'], 0)
        self.assertTrue(any(e['kind'] == 'cone' and e.get('cells') for f in annie['replay'] for e in f['effects']))
        # Camille passive hookshot triggers on kill in multi-unit fight
        camille = self.engine.simulate(
            board('Camille', star=3, pos=[0, 3]),
            board('Neeko', star=1, pos=[0, 3]) + board('Ziggs', star=1, pos=[0, 4]),
            trials=1, seed=1901,
        )
        self.assertEqual(camille['own_wins'], 1)
        # Catalog hp=0 units (Tibbers, Shyvana, Locke, Sona) have valid base HP and active skills/passives
        for api in ['DA_Tibbers19', 'DA_Shyvana19', 'DA_Locke19', 'DA_Sona19']:
            res = self.engine.simulate(board(api, star=2), board('Taric', star=2), trials=1, seed=1901)
            self.assertGreater(res['units'][0]['base_hp'], 0, api)
            self.assertGreater(res['units'][0]['damage'] + res['units'][0]['shielding'], 0, api)
        # Shyvana transforms into Dragon Form (<70% HP) and gains skill bonus HP
        shyv = self.engine.simulate(board('Shyvana', star=2), board('Jinx', star=2, items=['DA_InfinityEdge']), trials=1, seed=1901)
        self.assertGreater(shyv['units'][0]['skill_bonus_hp'], 0)
        # Dr. Mundo with >=3000 max HP triggers passive bonus max HP
        mundo = self.engine.simulate(board('Dr. Mundo', star=2, items=['DA_WarmogsArmor']), board('Taric', star=3), trials=1, seed=1901)
        self.assertGreater(mundo['units'][0]['skill_bonus_hp'], 500)
        # Jhin converts bonus AS into AD and tracks 4-shot passive counter
        jhin = self.engine.simulate(board('Jhin', star=2, items=['DA_Component_RecurveBow']), board('Taric', star=2), trials=1, seed=1901)
        self.assertEqual(jhin['units'][0]['max_mana'], 4)
        self.assertGreater(jhin['units'][0]['casts'], 0)
        # Smeech 4-second beat timer + Baron Nashor 7-cost orchestra
        smeech = self.engine.simulate(board('Smeech', star=2), board('Taric', star=3), trials=1, seed=1901)
        self.assertGreater(smeech['units'][0]['shielding'], 0)
        baron = self.engine.simulate(board('Baron Nashor', star=2), board('Taric', star=3, pos=[0, 3]) + board('Lillia', star=3, pos=[0, 4]), trials=1, seed=1901)
        self.assertEqual(baron['own_wins'], 1)
        # All 140 catalog items (10 components + 39 craftable + 22 emblems + 32 artifacts + 37 radiant) run cleanly
        self.assertEqual(len(self.engine.rules['items']), 140)
        for item_api in self.engine.rules['items']:
            res = self.engine.simulate(board('Taric', star=2, items=[item_api]), board('Lillia', star=2), trials=1, seed=1901)
            self.assertGreater(res['units'][0]['damage'] + res['units'][0]['shielding'], 0, item_api)
        # Item VFX emitted for Sunfire Cape / Ionic Spark / Bramble Vest / Zhonya's Paradox
        vfx_res = self.engine.simulate(
            board('Taric', star=2, items=['DA_SunfireCape', 'DA_IonicSpark', 'DA_BrambleVest']),
            board('Lillia', star=2, items=['DA_Artifact_ZhonyasParadox']),
            trials=1, seed=1901,
        )
        vfx_kinds = {e['kind'] for f in vfx_res['replay'] for e in f['effects']}
        self.assertTrue({'item_burn', 'item_thorns', 'item_stasis'} & vfx_kinds)
        # Bramble Vest + Sunfire Cape bonus HP and Protector's Vow starting mana
        tank = self.engine.fighter(self.engine.prepare(board('Taric', star=1, items=['DA_SunfireCape', 'DA_ProtectorsVow']), 0, 'skills')[0], 0)
        self.assertAlmostEqual(tank.max_hp, (700 + 150) * 1.08)
        self.assertAlmostEqual(tank.start_mana, 50.0)

    def test_traits_emblems_and_trait_bonus_hp(self):
        # 1. Frontman (2) + Heartsteel (3) activates both traits and grants trait_bonus_hp
        res = self.engine.simulate(
            board('Sett', star=2, pos=[0, 2], items=['DA_WarmogsArmor'])
            + board('Kayn', star=2, pos=[0, 3])
            + board('Ezreal', star=2, pos=[3, 3])
            + board('Elise', star=2, pos=[0, 4]),
            board('Lillia', star=2, pos=[0, 2], items=['DA_WarmogsArmor'])
            + board('Neeko', star=2, pos=[3, 2], items=['DA_SpearOfShojin'])
            + board('Gragas', star=2, pos=[0, 3])
            + board("Kai'Sa", star=2, pos=[3, 4]),
            trials=3, seed=1901,
        )
        own_active = {t['apiName']: t['active'] for t in res['traits']['own'] if t['active']}
        enemy_active = {t['apiName']: t['active'] for t in res['traits']['enemy'] if t['active']}
        self.assertEqual(own_active['DA_Heartsteel19'], 3)
        self.assertEqual(own_active['DA_Frontman19'], 2)
        # K/DA counts total star levels: 4 x 2* = 8 stars -> breakpoint 7
        self.assertEqual(enemy_active['DA_KDA19'], 7)
        sett = next(u for u in res['units'] if u['apiName'] == 'DA_Sett19')
        self.assertGreater(sett['trait_bonus_hp'], 200)
        self.assertGreater(sett['item_bonus_hp'], 800)
        self.assertGreater(sett['skill_bonus_hp'], 500)
        # K/DA (5+) Drum Go Dum gives shields to all K/DA units
        for u in res['units']:
            if u['side'] == 1:
                self.assertGreater(u['shielding'], 0, u['apiName'])
        # Replay frames also carry trait_bonus_hp
        frame_sett = next(u for u in res['replay'][0]['units'] if u['apiName'] == 'DA_Sett19')
        self.assertGreater(frame_sett['trait_bonus_hp'], 0)
        # 2. Emblem activates a trait breakpoint (Frontman Emblem + Elise -> Frontman 2)
        emb_res = self.engine.simulate(
            board('Elise', star=2, pos=[0, 3]) + board('Taric', star=2, pos=[0, 4], items=['DA_Frontman19_Emblem']),
            board('Lillia', star=2, pos=[0, 3]),
            trials=1, seed=1901,
        )
        emb_active = {t['apiName']: t['active'] for t in emb_res['traits']['own'] if t['active']}
        self.assertEqual(emb_active['DA_Frontman19'], 2)
        # 3. R&B (2) Mel + Rell activates soul link (Rell takes redirected dmg & heals)
        rnb = self.engine.simulate(
            board('Mel', star=2, pos=[3, 3]) + board('Rell', star=2, pos=[0, 3]),
            board('Ziggs', star=2, pos=[3, 3]) + board('Taric', star=2, pos=[0, 3]),
            trials=1, seed=1901,
        )
        self.assertEqual({t['apiName']: t['active'] for t in rnb['traits']['own'] if t['active']}['DA_RnB19'], 2)
        rell = next(u for u in rnb['units'] if u['apiName'] == 'DA_Rell19')
        self.assertGreater(rell['healing'], 0)
        # 4. Sona (Producer) adopts her team's band trait (e.g. K/DA)
        sona_res = self.engine.simulate(
            board('Sona', star=2, pos=[3, 3]) + board('Neeko', star=2, pos=[3, 2]),
            board('Taric', star=2, pos=[0, 3]),
            trials=1, seed=1901,
        )
        sona_traits = {t['apiName']: t for t in sona_res['traits']['own']}
        self.assertEqual(sona_traits['DA_KDA19']['count'], 4)  # 2* Neeko + 2* Sona = 4 stars -> K/DA (3)
        self.assertEqual(sona_traits['DA_KDA19']['active'], 3)
        self.assertTrue(sona_traits['DA_KDA19']['effect_vi'])

    def test_augments_validation_and_combat_effects(self):
        self.assertEqual(len(self.engine.rules['augments']), 357)
        combat_augs = [api for api, meta in self.engine.rules['augments'].items() if meta['kind'] == 'combat']
        self.assertEqual(len(combat_augs), 109)
        # Validation: max 3, no duplicates, no unknown
        for bad in [
            ['NotAnAugment'],
            ['da_giantandmighty', 'da_giantandmighty'],
            ['da_giantandmighty', 'da_ascension', 'da_jeweledlotus_i', 'da_tonsofstatsi'],
        ]:
            with self.assertRaises(ValueError):
                self.engine.simulate(board('Taric'), board('Lillia'), own_augments=bad, trials=1)
        # Giant & Mighty adds real augment_bonus_hp visible in units & replay frames
        base = self.engine.simulate(board('Taric', star=2), board('Lillia', star=2), trials=1, seed=1901)
        giant = self.engine.simulate(
            board('Taric', star=2), board('Lillia', star=2),
            own_augments=['da_giantandmighty'], trials=1, seed=1901,
        )
        self.assertGreater(giant['units'][0]['augment_bonus_hp'], 300)
        self.assertGreater(giant['units'][0]['max_hp'], base['units'][0]['max_hp'] + 300)
        self.assertGreater(giant['replay'][0]['units'][0]['augment_bonus_hp'], 300)
        self.assertEqual(giant['augments']['own'][0]['apiName'], 'da_giantandmighty')
        # Economy augment is transparent no-op in combat
        econ = self.engine.simulate(
            board('Taric', star=2), board('Lillia', star=2),
            own_augments=['da_gaingold'], trials=1, seed=1901,
        )
        self.assertEqual(econ['units'][0]['augment_bonus_hp'], 0)
        self.assertEqual(econ['units'][0]['max_hp'], base['units'][0]['max_hp'])
        self.assertEqual(econ['augments']['own'][0]['kind'], 'economy')
        # Celestial Blessing III provides omnivamp & overheal shielding
        cel = self.engine.simulate(
            board('Ziggs', star=2, items=['DA_RabadonsDeathcap']),
            board('Taric', star=2, items=['DA_WarmogsArmor']),
            own_augments=['da_celestialblessingiii'], trials=1, seed=1901,
        )
        self.assertGreater(cel['units'][0]['shielding'] + cel['units'][0]['healing'], 100)
        # Zz'rot Portal augment spawns a frontline Voidspawn summon
        zz = self.engine.simulate(
            board('Ziggs', star=2, pos=[3, 3]), board('Taric', star=2),
            own_augments=['da_zzrotaugment'], trials=1, seed=1901,
        )
        self.assertTrue(any(u['apiName'] == 'DA_Summon_Voidspawn' for u in zz['units']))
        # Every single one of the 109 combat augments executes cleanly without errors
        for api in combat_augs:
            res = self.engine.simulate(
                board('Sett', star=2, pos=[0, 3], items=['DA_WarmogsArmor']) + board('Ziggs', star=2, pos=[3, 3], items=['DA_HextechGunblade']),
                board('Taric', star=2, pos=[0, 3]) + board('Neeko', star=2, pos=[3, 3]),
                own_augments=[api], trials=1, seed=1901, max_seconds=20,
            )
            self.assertEqual(res['augments']['own'][0]['apiName'], api)

    def test_projectiles_debuff_charm_vladimir_and_real_trait_summons(self):
        # 1. Vladimir passive charms debuffed enemies (Void Staff MR shred) & drops Chandelier on 5th cast
        vlad_res = self.engine.simulate(
            board('Vladimir', star=2, pos=[2, 3], items=['DA_VoidStaff', 'DA_BlueBuff', 'DA_JeweledGauntlet'])
            + board('Thresh', star=2, pos=[0, 3], items=['DA_WarmogsArmor', 'DA_GargoyleStoneplate']),
            board('Braum', star=2, pos=[0, 3], items=['DA_WarmogsArmor', 'DA_SpiritVisage'])
            + board('Taric', star=2, pos=[0, 4], items=['DA_WarmogsArmor']),
            trials=1, seed=1901,
        )
        v_effs = {e['kind'] for f in vlad_res['replay'] for e in f['effects']}
        vlad_u = next(u for u in vlad_res['units'] if u['apiName'] == 'DA_Vladimir19')
        self.assertGreaterEqual(vlad_u['casts'], 5)
        self.assertIn('chandelier', v_effs)
        # 2. Rock (3+) spawns a real combatable Thần Tượng Hỏa Ngục summon unit
        rock_res = self.engine.simulate(
            board('Varus', star=2, pos=[3, 3]) + board('Swain', star=2, pos=[0, 3]) + board('Camille', star=2, pos=[0, 4]),
            board('Taric', star=2, pos=[0, 3], items=['DA_WarmogsArmor']),
            trials=1, seed=1901,
        )
        idol = next((u for u in rock_res['units'] if u['apiName'] == 'DA_Summon_HellfireIdol'), None)
        self.assertIsNotNone(idol)
        self.assertGreater(idol['max_hp'], 2000)
        self.assertGreater(idol['damage'], 0)
        # 3. Pentakill (3+) executes low-HP enemy and spawns a real Ma Sương (Ghoul) summon unit
        pk_res = self.engine.simulate(
            board('Mordekaiser', star=2, pos=[0, 3]) + board('Karthus', star=2, pos=[3, 3]) + board('Olaf', star=2, pos=[0, 4]),
            board('Neeko', star=1, pos=[0, 3]) + board('Ziggs', star=1, pos=[3, 3]),
            trials=1, seed=1901,
        )
        ghoul = next((u for u in pk_res['units'] if u['apiName'] == 'DA_Summon_Ghoul'), None)
        self.assertIsNotNone(ghoul)
        # 4. Nunu moving Disco Ball emits disco_ball VFX & Zeri/Aphelios emit traveling projectiles
        vfx_res = self.engine.simulate(
            board('Nunu & Willump', star=2, pos=[0, 3]) + board('Zeri', star=2, pos=[3, 3], items=['DA_SpearOfShojin']),
            board('Taric', star=2, pos=[0, 3], items=['DA_WarmogsArmor']) + board('Aphelios', star=2, pos=[3, 3], items=['DA_SpearOfShojin']),
            trials=1, seed=1901,
        )
        kinds = {e['kind'] for f in vfx_res['replay'] for e in f['effects']}
        self.assertIn('disco_ball', kinds)
        self.assertIn('projectile', kinds)


class SimulationApiTests(unittest.TestCase):
    def test_page_catalog_simulation_and_errors_never_call_llm(self):
        from backend import app as backend
        client = TestClient(backend.app)
        with patch.object(backend, 'llm', side_effect=AssertionError('No runtime LLM allowed')):
            self.assertEqual(client.get('/battle').status_code, 200)
            catalog = client.get('/api/simulation/catalog').json()
            self.assertEqual(len(catalog['champions']), 94)
            self.assertEqual(len(catalog['items']), 140)
            self.assertEqual(len(catalog['traits']), 49)
            self.assertEqual(len(catalog['augments']), 357)
            self.assertEqual(catalog['counts']['skills'], 94)
            self.assertEqual(catalog['counts']['traits'], 49)
            self.assertEqual(catalog['counts']['augments'], 357)
            self.assertEqual(catalog['counts']['combat_augments'], 109)
            self.assertTrue(any(t['tier_effects'] for t in catalog['traits']))
            self.assertEqual(catalog['counts']['passives_implemented'], 33)
            self.assertEqual(catalog['counts']['passives_total'], 33)
            self.assertTrue(all(c['stats']['hp'] > 0 for c in catalog['champions']))
            self.assertIn('stats', catalog['champions'][0])
            self.assertIn('max_mana', catalog['champions'][0]['stats'])
            for row in [catalog['champions'][0],catalog['items'][0]]:
                self.assertTrue(row['icon'].startswith('/static/assets/set19/'))
                self.assertEqual(client.get(row['icon']).status_code,200)
            sample = json.loads((ROOT / 'examples/simulator-set19.json').read_text())
            payload = {**sample, 'trials': 3, 'own_augments': ['da_giantandmighty'], 'enemy_augments': ['da_ascension']}
            response = client.post('/api/simulation', json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['trials'], 3)
            self.assertEqual(response.json()['runtime_llm_calls'], 0)
            self.assertEqual(response.json()['augments']['own'][0]['apiName'], 'da_giantandmighty')
            self.assertEqual(client.post('/api/simulation', json={**payload, 'own_augments': ['NotAnAugment']}).status_code, 422)
            self.assertEqual(client.post('/api/simulation', json={**payload, 'own_augments': ['da_ascension', 'da_ascension']}).status_code, 422)
            self.assertEqual(client.post('/api/simulation', json={**payload,'trials':201}).status_code, 422)
            self.assertEqual(client.post('/api/simulation', json={**payload,'own':board('NotAChampion')}).status_code, 422)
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
            self.assertIn('Mana', panel.frame_details.toPlainText())
            self.assertIn('+', panel.frame_details.toPlainText())
            self.assertTrue(panel.canvas.portraits)
            self.assertTrue(all(not picture.isNull() for picture in panel.canvas.portraits.values()))
            panel.own.move_to(1,2)
            self.assertIsNone(panel.result)
            self.assertFalse(panel.export.isEnabled())
            window.cleanup(); window.deleteLater(); app.processEvents()
