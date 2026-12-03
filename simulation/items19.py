"""Executable S19 Artifact (32), Radiant (37), and item-VFX handlers."""
from simulation.season19 import EPS, distance

# HP% multipliers applied during fighter initialization
ITEM_HP_PCT = {
    'DA_WarmogsArmor': 0.18,
    'DA_WarmogsArmorRadiant': 0.36,
    'DA_DragonsClaw': 0.06,
    'DA_DragonsClawRadiant': 0.28,
    'DA_BrambleVest': 0.06,
    'DA_BrambleVestRadiant': 0.12,
    'DA_SunfireCape': 0.08,
    'DA_SunfireCape_Radiant': 0.16,
    'DA_Artifact_TheIndomitable': 0.15,
}

ITEM_START_MANA = {
    'DA_BlueBuff': 10.0,
    'DA_BlueBuffRadiant': 20.0,
    'DA_ProtectorsVow': 20.0,
    'DA_ProtectorsVowRadiant': 40.0,
}


def init_fighter_items(f, sums):
    """Apply Radiant & Artifact stat modifiers during Fighter construction."""
    # Additional AD/AP multipliers for Radiant Deathblade / Rabadon
    if f.items['DA_DeathbladeRadiant']:
        f.ad *= (1.0 + 0.30 * f.items['DA_DeathbladeRadiant'])
    if f.items['DA_RabadonsDeathcap_Radiant']:
        f.ap *= (1.0 + 0.30 * f.items['DA_RabadonsDeathcap_Radiant'])

    # Radiant Adaptive Helm
    rad_helm = f.items['DA_AdaptiveHelm_Radiant']
    if rad_helm:
        if f.role in ('tank', 'fighter'):
            f.armor += 80.0 * rad_helm
            f.mr += 80.0 * rad_helm
        else:
            f.ad *= (1.0 + 0.35 * rad_helm)
            f.ap += 35.0 * rad_helm

    # Radiant Hand of Justice
    rad_hoj = f.items['DA_HandOfJusticeRadiant']
    if rad_hoj:
        f.ad *= (1.0 + 0.35 * rad_hoj)
        f.ap += 35.0 * rad_hoj
        f.omnivamp += 0.25 * rad_hoj

    # Precision crit damage stacking (includes Radiant IE/JG)
    rad_prec = f.items['DA_JeweledGauntletRadiant'] + f.items['DA_InfinityEdgeRadiant']
    base_prec = f.items['DA_JeweledGauntlet'] + f.items['DA_InfinityEdge']
    if rad_prec > 0:
        f.crit_multiplier += max(0, base_prec + rad_prec - 1) * 0.1 - max(0, base_prec - 1) * 0.1

    # Artifacts affecting base stats / range
    if f.items['DA_Artifact_Fishbones']:
        f.attack_range += 2 * f.items['DA_Artifact_Fishbones']
    if f.items['DA_Artifact_RapidFireCannon']:
        f.attack_range += 1 * f.items['DA_Artifact_RapidFireCannon']
    if f.items['DA_Artifact_GamblersBlade']:
        f.bonus_as += 0.15 * f.items['DA_Artifact_GamblersBlade']
    if f.items['DA_Artifact_Dawncore'] and f.max_mana > 0:
        f.max_mana = max(15.0, f.max_mana - 10.0 * f.items['DA_Artifact_Dawncore'])
        f.mana = min(f.mana, f.max_mana)


def on_combat_start(units, ctx):
    radiant_pool = [
        api for api, meta in ctx.engine.rules['items'].items()
        if meta.get('category') == 'radiant' and api not in ('DA_ThiefsGlovesRadiant', 'DA_RadiantLuckyItemChest')
    ]
    for u in units:
        if u.items['DA_ThiefsGlovesRadiant'] and len(radiant_pool) >= 2:
            for rolled in ctx.rng.sample(radiant_pool, 2):
                u.items[rolled] += 1
                st = ctx.engine.rules['items'][rolled]['stats']
                if st.get('scaleHealth'):
                    ctx.add_max_hp(u, st['scaleHealth'])
                u.ad += u.star_base_ad * (st.get('scaleAD', 0.0) / 100.0)
                u.ap += st.get('scaleAP', 0.0)
                u.item_as_pct += st.get('scaleAS', 0.0) / 100.0
                u.armor += st.get('scaleArmor', 0.0)
                u.mr += st.get('scaleMR', 0.0)
                u.mana_regen += st.get('TFTManaRegen', 0.0)
                u.crit = min(1.0, u.crit + st.get('scaleCrit', 0.0) / 100.0)
        if u.items['DA_CrownguardRadiant']:
            ctx.shield(u, u.max_hp * 0.30 * u.items['DA_CrownguardRadiant'], 8.0, u)
            ctx.mark('item_shield', u)
        if u.items['DA_QuicksilverRadiant']:
            u.state['qss_until'] = max(u.state.get('qss_until', 0.0), 45.0)
        if u.items['DA_EvenshroudRadiant']:
            u.state['evenshroud_rad_until'] = 20.0
        if u.items['DA_Artifact_VoidGauntlet']:
            u.state['void_stored'] = u.max_hp * 0.30
        if u.items['DA_Artifact_EternalPact']:
            allies = [a for a in units if a.side == u.side and a is not u]
            if allies:
                best = max(allies, key=lambda a: a.max_hp)
                u.state['pact_ally'] = best.id
        if u.items['DA_Artifact_Hullcrusher']:
            allies = [a for a in units if a.side == u.side and a is not u]
            if not any(distance(u.pos, a.pos) == 1 for a in allies):
                ctx.add_max_hp(u, 500.0 * u.items['DA_Artifact_Hullcrusher'])
                u.ad *= (1.0 + 0.15 * u.items['DA_Artifact_Hullcrusher'])
                u.ap += 15.0 * u.items['DA_Artifact_Hullcrusher']
        if u.items['DA_Artifact_Mittens']:
            u.state['mittens'] = True
        if u.items['DA_Artifact_SilvermereDawn']:
            u.unstoppable = True
        if u.items['DA_Artifact_TheIndomitable']:
            u.unstoppable = True


def on_second(u, ctx):
    sec = int(round(ctx.now))
    # Radiant periodic items
    if u.items['DA_SpiritVisage_Radiant']:
        ctx.heal(u, (u.max_hp - u.hp) * 0.04 * u.items['DA_SpiritVisage_Radiant'])
        ctx.mark('item_heal', u)
    if sec % 2 == 0 and u.items['DA_DragonsClawRadiant']:
        ctx.heal(u, u.max_hp * 0.05 * u.items['DA_DragonsClawRadiant'])
        ctx.mark('item_heal', u)
    if sec % 5 == 0 and u.items['DA_ArchangelsStaffRadiant']:
        u.ap += 40.0 * u.items['DA_ArchangelsStaffRadiant']
    if u.items['DA_QuicksilverRadiant']:
        u.bonus_as += 0.06 * u.items['DA_QuicksilverRadiant']
    if u.items['DA_IonicSparkRadiant']:
        for e in ctx.nearby(u.pos, 1 - u.side, 2):
            e.mr_shred_until = max(e.mr_shred_until, round(ctx.now + 1.5, 6))
    if u.items['DA_EvenshroudRadiant']:
        for e in ctx.nearby(u.pos, 1 - u.side, 3):
            e.armor_shred_until = max(e.armor_shred_until, round(ctx.now + 1.5, 6))
    if sec % 2 == 0 and u.items['DA_SunfireCape_Radiant']:
        near2 = ctx.nearby(u.pos, 1 - u.side, 2)
        if near2:
            unburned = [e for e in near2 if ctx.now + EPS >= e.burn_until]
            pick = ctx.rng.choice(unburned or near2)
            if not pick.state.get('mittens'):
                dur = round(ctx.now + 10.0, 6)
                pick.burn_until = max(pick.burn_until, dur)
                pick.wound_until = max(pick.wound_until, dur)
                pick.state['burn_pct'] = max(pick.state.get('burn_pct', 0.01), 0.02)
                pick.burn_source = u
                ctx.mark('item_burn', u, pick)

    # Artifact periodic effects
    if u.items['DA_Artifact_VoidGauntlet']:
        u.state['void_stored'] = u.state.get('void_stored', 0.0) + u.max_hp * 0.025
    if u.items['DA_Artifact_Manazane'] and ctx.now + EPS < u.state.get('manazane_until', 0.0):
        ctx.gain_mana(u, 22.0, ignore_lock=True)
    if u.items['DA_Artifact_EternalPact'] and sec % 6 == 0:
        ally = next((a for a in ctx.alive(u.side) if a.id == u.state.get('pact_ally')), None)
        if ally:
            ctx.shield(ally, u.ap * 2.0, 5.0, u)
            ctx.mark('item_shield', u, ally)
    if u.items['DA_Artifact_AegisOfDawn']:
        period = 1 if u.items['DA_Artifact_AegisOfDusk'] else 2
        if sec % period == 0:
            for e in ctx.nearby(u.pos, 1 - u.side, 1):
                e.flat_armor_shred += 3.0
                u.armor += 3.0
            ctx.heal(u, u.armor * 0.20)
            ctx.mark('item_heal', u)
    if u.items['DA_Artifact_AegisOfDusk']:
        period = 1 if u.items['DA_Artifact_AegisOfDawn'] else 2
        if sec % period == 0:
            near1 = ctx.nearby(u.pos, 1 - u.side, 1)
            for e in near1:
                e.flat_mr_shred += 3.0
                u.mr += 3.0
                ctx.hit(u, e, u.mr * 0.18)
            if near1:
                ctx.mark('item_thorns', u, radius=1)
    if u.items['DA_Artifact_LightshieldCrest'] and sec % 3 == 0:
        ally = ctx.lowest_hp_ratio(ctx.alive(u.side))
        if ally:
            ctx.shield(ally, (u.armor + u.mr) * 0.70, 5.0, u)
            ctx.mark('item_shield', u, ally)
    if u.items['DA_Item_Artifact_TalismanOfAscension'] and sec == 22 and not u.state.get('talisman_ascended'):
        u.state['talisman_ascended'] = True
        ctx.add_max_hp(u, u.max_hp)
        u.mana_regen += 12.0
        u.dmg_amp += 1.20
        ctx.mark('item_shield', u)

    # Death's Defiance staggered DoT tick
    dd = u.state.get('dd_dot')
    if dd:
        kept = []
        tick_dmg = 0.0
        for per_s, exp in dd:
            if exp > ctx.now + EPS:
                kept.append((per_s, exp))
                tick_dmg += per_s
        u.state['dd_dot'] = kept
        if tick_dmg > 0 and u.hp > 0:
            u.hp = max(0.0, u.hp - tick_dmg)


def on_cast(u, spent_mana, ctx):
    # Radiant Ionic Spark zap on enemy cast
    for e in ctx.nearby(u.pos, 1 - u.side, 2):
        if e.items['DA_IonicSparkRadiant']:
            ctx.hit(e, u, spent_mana * 3.0 * e.items['DA_IonicSparkRadiant'])
            ctx.mark('item_zap', e, u)
        elif e.items['DA_IonicSpark']:
            ctx.mark('item_zap', e, u)
    # Eternal Pact ally cast -> owner gains 10 mana
    for ally in ctx.alive(u.side):
        if ally.items['DA_Artifact_EternalPact'] and ally.state.get('pact_ally') == u.id:
            ctx.gain_mana(ally, 10.0, ignore_lock=True)
    # Manazane first cast
    if u.items['DA_Artifact_Manazane'] and u.casts == 1:
        u.state['manazane_until'] = round(ctx.now + 5.0, 6)
    # Lich Bane prime
    if u.items['DA_Artifact_LichBane']:
        u.state['lich_ready'] = True
    # Dawncore 5% max mana reduction per cast (min 15)
    if u.items['DA_Artifact_Dawncore'] and u.max_mana > 15.0:
        u.max_mana = max(15.0, round(u.max_mana * 0.95, 1))


def on_attack(u, target, crit, ctx):
    # Radiant Shojin / Nashor bonus mana
    rad_mana = 10 * u.items['DA_SpearOfShojinRadiant'] + (6 if crit else 4) * u.items['DA_NashorsToothRadiant']
    if rad_mana > 0:
        ctx.gain_mana(u, rad_mana)
    # Radiant Kraken's Fury
    if u.items['DA_KrakensFury_Radiant']:
        ks = u.state.get('rad_kraken_stacks', 0)
        if ks < 15:
            ks += 1
            u.state['rad_kraken_stacks'] = ks
            u.ad += u.star_base_ad * 0.07 * u.items['DA_KrakensFury_Radiant']
            if ks == 15:
                u.bonus_as += 0.30 * u.items['DA_KrakensFury_Radiant']
    # Radiant Striker's Flail on crit
    if crit and u.items['DA_StrikersFlailRadiant']:
        fl = [t for t in u.state.get('rad_flail_stacks', []) if t > ctx.now + EPS]
        fl.append(round(ctx.now + 5.0, 6))
        u.state['rad_flail_stacks'] = fl[-4:]
    # Artifact on-attack procs
    if u.items['DA_Artifact_HellfireHatchet']:
        ctx.hit(u, target, u.max_hp * 0.03 * u.items['DA_Artifact_HellfireHatchet'], 'physical', attack=False)
    if u.items['DA_Artifact_LichBane'] and u.state.get('lich_ready'):
        u.state['lich_ready'] = False
        ctx.hit(u, target, 400.0 * u.items['DA_Artifact_LichBane'])
        ctx.mark('item_zap', u, target)
    if u.items['DA_Artifact_SilvermereDawn']:
        if not target.unstoppable:
            target.stunned_until = max(target.stunned_until, round(ctx.now + 0.8, 6))
    if u.items['DA_Artifact_WitsEnd']:
        ctx.hit(u, target, 65.0 * u.items['DA_Artifact_WitsEnd'])
    if u.items['DA_Artifact_NavoriFlickerblade']:
        cnt = u.state.get('navori_hits', 0) + 1
        u.state['navori_hits'] = cnt
        u.bonus_as += 0.04 * u.items['DA_Artifact_NavoriFlickerblade']
        if cnt % 3 == 0:
            u.ad += u.star_base_ad * 0.02 * u.items['DA_Artifact_NavoriFlickerblade']
            u.ap += 2.0 * u.items['DA_Artifact_NavoriFlickerblade']
    if u.items['DA_Artifact_StatikkShiv']:
        cnt = u.state.get('shiv_hits', 0) + 1
        u.state['shiv_hits'] = cnt
        if cnt % 3 == 0:
            dmg = 15.0 + u.ap * 0.35
            for e in ctx.nearest(target.pos, ctx.alive(1 - u.side), 6):
                ctx.hit(u, e, dmg)
                ctx.mark('item_zap', u, e)
    if u.items['DA_Artifact_TitanicHydra']:
        dmg = u.max_hp * 0.02 + u.ad * 0.04
        ctx.mark('item_thorns', u, target, radius=1)
        for e in ctx.nearby(target.pos, 1 - u.side, 1):
            ctx.hit(u, e, dmg, 'physical', attack=False)
    if u.items['DA_Artifact_TheIndomitable']:
        ctx.pull_toward(target, u.pos)


def on_shield_gained(f, amount, ctx):
    if f.items['DA_Artifact_ForbiddenIdol'] and amount > 0:
        ctx.add_max_hp(f, amount * 0.40)


def on_damage_resolved(source, target, dealt, kind, attack, meta, ctx):
    # Radiant Red Buff / Morello 2% Burn
    if source.items['DA_RedBuffRadiant'] and not target.state.get('mittens'):
        dur = round(ctx.now + 5.0, 6)
        target.burn_until = max(target.burn_until, dur)
        target.wound_until = max(target.wound_until, dur)
        target.state['burn_pct'] = max(target.state.get('burn_pct', 0.01), 0.02)
        target.burn_source = source
        ctx.mark('item_burn', source, target)
    if source.items['DA_MorellonomiconRadiant'] and not target.state.get('mittens'):
        dur = round(ctx.now + 10.0, 6)
        target.burn_until = max(target.burn_until, dur)
        target.wound_until = max(target.wound_until, dur)
        target.state['burn_pct'] = max(target.state.get('burn_pct', 0.01), 0.02)
        target.burn_source = source
        ctx.mark('item_burn', source, target)
    if source.items['DA_VoidStaffRadiant']:
        target.mr_shred_until = max(target.mr_shred_until, round(ctx.now + 120.0, 6))
    if source.items['DA_LastWhisperRadiant']:
        target.armor_shred_until = max(target.armor_shred_until, round(ctx.now + 120.0, 6))
    # Radiant Gunblade 40% ally heal
    if source.items['DA_HextechGunbladeRadiant'] and dealt > 0:
        ally = ctx.lowest_hp_ratio(ctx.alive(source.side))
        if ally:
            ctx.heal(ally, dealt * 0.40 * source.items['DA_HextechGunbladeRadiant'])
            ctx.mark('item_heal', source, ally)
    # Wit's End: heal 25% of magic damage dealt
    if source.items['DA_Artifact_WitsEnd'] and kind == 'magic' and dealt > 0:
        ctx.heal(source, dealt * 0.25)
    # Blighting Jewel: magic dmg reduces MR by 3; if MR <= 0 gain 2 mana
    if source.items['DA_Artifact_BlightingJewel'] and kind == 'magic':
        if (target.mr - target.flat_mr_shred) <= 0:
            ctx.gain_mana(source, 2.0, ignore_lock=True)
        else:
            target.flat_mr_shred += 3.0
    # Horizon Focus: stun -> lightning 30% target max HP magic dmg
    if source.items['DA_Artifact_HorizonFocus'] and meta.get('stun') and not target.unstoppable:
        ctx.hit(source, target, target.max_hp * 0.30, 'magic', attack=False, td_bonus=True)
        ctx.mark('item_zap', source, target)
    # Mogul's Mail: +1 armor/MR, +3 max HP per hit taken (max 35)
    if target.items['DA_Artifact_MogulsMail'] and target.hp > 0:
        ms = target.state.get('mogul_stacks', 0)
        if ms < 35:
            target.state['mogul_stacks'] = ms + 1
            target.armor += 1.0
            target.mr += 1.0
            ctx.add_max_hp(target, 3.0)
    # Radiant Titan's Resolve stack on hit taken
    _tick_rad_titan(target, ctx)
    # Radiant Bramble Vest 200 AoE thorns
    if attack and target.items['DA_BrambleVestRadiant'] and ctx.now + EPS >= target.state.get('rad_bramble_cd', 0.0):
        target.state['rad_bramble_cd'] = round(ctx.now + 2.0, 6)
        ctx.mark('item_thorns', target, radius=1)
        for e in ctx.nearby(target.pos, 1 - target.side, 1):
            ctx.hit(target, e, 200.0 * target.items['DA_BrambleVestRadiant'])

    # Radiant & Artifact HP-threshold triggers
    if target.hp > 0:
        ratio = target.hp / max(1.0, target.max_hp)
        if target.items['DA_SteraksGageRadiant'] and ratio <= 0.60 and not target.state.get('rad_sterak_used'):
            target.state['rad_sterak_used'] = True
            ctx.shield(target, target.max_hp * 0.80 * target.items['DA_SteraksGageRadiant'], 6.0, target)
            ctx.mark('item_shield', target)
        if target.items['DA_BloodthirsterRadiant'] and ratio <= 0.50 and not target.state.get('rad_bt_used'):
            target.state['rad_bt_used'] = True
            ctx.shield(target, target.max_hp * 0.50 * target.items['DA_BloodthirsterRadiant'], 5.0, target)
            target.omnivamp += 0.30 * target.items['DA_BloodthirsterRadiant']
            ctx.mark('item_shield', target)
        if target.items['DA_EdgeOfNightRadiant'] and ratio <= 0.40 and not target.state.get('rad_eon_used'):
            target.state['rad_eon_used'] = True
            target.untargetable_until = max(target.untargetable_until, round(ctx.now + 1.2, 6))
            target.burn_until = target.wound_until = target.chill_until = target.weaken_until = target.stunned_until = 0.0
            ctx.heal(target, target.max_hp - target.hp)
            ctx.mark('item_stasis', target)
        if target.items['DA_ProtectorsVowRadiant'] and ratio <= 0.40 and not target.state.get('rad_vow_used'):
            target.state['rad_vow_used'] = True
            ctx.gain_mana(target, 30.0 * target.items['DA_ProtectorsVowRadiant'], ignore_lock=True)
            ctx.shield(target, target.max_hp * 0.50 * target.items['DA_ProtectorsVowRadiant'], 5.0, target)
            ctx.mark('item_shield', target)
        if target.items['DA_Artifact_ZhonyasParadox'] and ratio <= 0.40 and not target.state.get('zhonya_used'):
            target.state['zhonya_used'] = True
            until = round(ctx.now + 3.0, 6)
            target.state['invuln_until'] = until
            target.untargetable_until = max(target.untargetable_until, until)
            target.locked_until = max(target.locked_until, until)
            ctx.mark('item_stasis', target)
        # Gold Collector: execute enemies below 12% HP
        if source.items['DA_Artifact_GoldCollector'] and ratio < 0.12 and not meta.get('td_bonus'):
            ctx.hit(source, target, target.hp * 2.0, 'true', attack=False, td_bonus=True)
            ctx.mark('item_execute', source, target)


def _tick_rad_titan(unit, ctx):
    cnt = unit.items['DA_TitansResolve_Radiant']
    if not cnt:
        return
    stacks = unit.state.get('rad_titan_stacks', 0)
    if stacks < 25:
        stacks += 1
        unit.state['rad_titan_stacks'] = stacks
        unit.ad += unit.star_base_ad * 0.04 * cnt
        unit.ap += 4.0 * cnt
        if stacks == 25:
            ctx.add_max_hp(unit, unit.max_hp * 0.30 * cnt)
            unit.unstoppable = True


def on_kill(source, victim, overkill, ctx):
    if source.items['DA_Artifact_LudensTempest']:
        dmg = max(0.0, overkill) + 130.0
        for e in ctx.nearest(victim.pos, ctx.alive(1 - source.side), 2):
            ctx.hit(source, e, dmg, 'magic', attack=False, td_bonus=True)
            ctx.mark('item_zap', victim.pos, e)
    if source.items['DA_Artifact_CappaJuice']:
        source.ad += source.star_base_ad * 0.01
        source.ap += 1.0
    if source.items['DA_Artifact_RapidFireCannon']:
        source.attack_range += 1
    if source.items['DA_Artifact_SeekersArmguard']:
        source.ap += 20.0
        source.armor += 20.0
        source.mr += 20.0


def on_death(victim, ctx):
    if victim.items['DA_Artifact_VoidGauntlet']:
        stored = victim.state.get('void_stored', victim.max_hp * 0.30)
        ctx.mark('item_thorns', victim, radius=4)
        for e in ctx.nearby(victim.pos, 1 - victim.side, 4):
            ctx.hit(victim, e, stored)
    if victim.items['DA_Artifact_LightshieldCrest']:
        sh = (victim.armor + victim.mr) * 0.70
        for ally in ctx.alive(victim.side):
            ctx.shield(ally, sh, 5.0, victim)
            ctx.mark('item_shield', victim, ally)
    for ally in ctx.alive(victim.side):
        if ally.items['DA_Artifact_EternalPact'] and ally.state.get('pact_ally') == victim.id:
            ally.mana_regen += 10.0
            ally.ap += 40.0
