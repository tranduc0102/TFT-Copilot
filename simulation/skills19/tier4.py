"""Experimental S19 skill & passive handlers for all Cost 4 (22) champions."""
from simulation.season19 import EPS, distance


def _idx(u):
    return min(2, u.star - 1)


def _yasuo_cast(u, target, ctx):
    if u.casts % 3 == 0:
        rad = int(ctx.raw(u, 2))
        ctx.mark('swing', u, target, radius=rad)
        ctx.hit(u, target, ctx.ad(u, 1), 'physical', stun=1.25)
        slam = ctx.ad(u, 3) + ctx.ap(u, 4)
        for e in ctx.nearby(target.pos, 1 - u.side, rad):
            ctx.hit(u, e, slam, 'physical')
    else:
        ctx.dash_near(u, target)
        cells = ctx.ray(u.pos, target.pos, 2)
        ctx.mark('line', u, target, cells=cells)
        dmg = ctx.ad(u, 0)
        hit_any = False
        for e in ctx.enemies(u):
            if e.pos in set(cells):
                ctx.hit(u, e, dmg, 'physical')
                hit_any = True
        if not hit_any:
            ctx.hit(u, target, dmg, 'physical')


def _kayle_after_attack(u, target, crit, ctx):
    ctx.hit(u, target, ctx.ap(u, 0))
    if ctx.now + EPS < u.state.get('kayle_until', 0.0):
        u.state['kayle_swords'] = u.state.get('kayle_swords', 0) + 1


def _kayle_cast(u, target, ctx):
    u.state['kayle_until'] = round(ctx.now + 4.0, 6)
    u.state['kayle_swords'] = 0
    u.temp_as.append((0.80, round(ctx.now + 4.0, 6)))
    u.temp_range_until = max(u.temp_range_until, round(ctx.now + 4.0, 6))
    ctx.mark('shield', u)

    def _rain(c):
        if u.hp <= 0:
            return
        avail = c.enemies(u)
        if not avail:
            return
        t = target if target.hp > 0 else c.nearest(u.pos, avail, 1)[0]
        swords = u.state.get('kayle_swords', 0)
        u.state['kayle_swords'] = 0
        c.mark('bomb', u, t, radius=2)
        aoe = c.ap(u, 1)
        for e in c.nearby(t.pos, 1 - u.side, 2):
            c.hit(u, e, aoe)
        if swords > 0:
            c.hit(u, t, c.ap(u, 2) * swords)

    ctx.schedule(4.0, _rain)


def _wukong_cast(u, target, ctx):
    ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))
    ctx.mark('aura', u, radius=2)
    dmg = ctx.ad(u, 2)
    stolen_ar = 0.0
    stolen_mr = 0.0
    for e in ctx.nearby(u.pos, 1 - u.side, 2):
        e.flat_armor_shred += 5.0
        e.flat_mr_shred += 5.0
        stolen_ar += 5.0
        stolen_mr += 5.0
        ctx.hit(u, e, dmg, 'physical')
    u.armor += stolen_ar
    u.mr += stolen_mr


def _shyvana_transform(u, ctx):
    if u.state.get('shyvana_dragon'):
        return
    u.state['shyvana_dragon'] = True
    ctx.add_max_hp(u, ctx.ap(u, 0))
    u.bonus_as += [1.50, 1.50, 2.50][_idx(u)]
    ctx.mark('aura', u, radius=1)


def _shyvana_damage_taken(target, source, amount, kind, ctx):
    thresh = [0.70, 0.70, 0.95][_idx(target)]
    if not target.state.get('shyvana_dragon') and (target.hp - amount) <= target.max_hp * thresh:
        _shyvana_transform(target, ctx)
    return amount


def _shyvana_after_attack(u, target, crit, ctx):
    if not u.state.get('shyvana_dragon'):
        return
    cnt = u.state.get('shyvana_hits', 0) + 1
    u.state['shyvana_hits'] = cnt
    if cnt % 3 == 0:
        ctx.mark('swing', u, target, radius=1)
        dmg = ctx.ap(u, 1)
        for e in ctx.nearby(target.pos, 1 - u.side, 1):
            ctx.hit(u, e, dmg)


def _shyvana_cast(u, target, ctx):
    ctx.shield(u, u.max_hp * 0.10 + ctx.ap(u, 2), 4.0, u)
    ctx.mark('shield', u)


def _yuumi_cast(u, target, ctx):
    dmg = ctx.ap(u, 0)
    ctx.mark('confetti', u, target)
    ctx.hit(u, target, dmg)
    discs = target.state.setdefault('yuumi_discs', [])
    discs.append((u, dmg))
    if len(discs) >= 5:
        total = sum(d for _, d in discs)
        target.state['yuumi_discs'] = []
        ctx.mark('bomb', u, target, radius=2)
        ctx.hit(u, target, total * 0.40)
        others = [e for e in ctx.enemies(u) if e is not target]
        near4 = ctx.nearest(target.pos, others, 4)
        if near4:
            share = (total * 0.40) / len(near4)
            for e in near4:
                ctx.hit(u, e, share)


def _yuumi_second(u, ctx):
    for e in ctx.enemies(u):
        discs = e.state.get('yuumi_discs')
        if discs:
            mine = sum(1 for owner, _ in discs if owner is u)
            if mine > 0:
                e.flat_mr_shred += mine


def _yuumi_enemy_death(yuumi, victim, ctx):
    discs = victim.state.get('yuumi_discs')
    if not discs:
        return
    mine = [(o, d) for o, d in discs if o is yuumi]
    if not mine:
        return
    victim.state['yuumi_discs'] = [(o, d) for o, d in discs if o is not yuumi]
    avail = ctx.enemies(yuumi)
    if avail:
        nxt = ctx.nearest(victim.pos, avail, 1)[0]
        nxt.state.setdefault('yuumi_discs', []).extend(mine)


def _zac_cast(u, target, ctx):
    chan = ctx.raw(u, 0)
    dr = [0.15, 0.15, 0.50][_idx(u)]
    u.temp_dr.append((dr, round(ctx.now + chan, 6)))
    u.locked_until = max(u.locked_until, round(ctx.now + chan, 6))
    ctx.heal(u, ctx.ap(u, 1) + ctx.hp(u, 2))
    ctx.mark('heal', u)
    dmg = ctx.ap(u, 3)

    def _slam(c):
        if u.hp <= 0:
            return
        avail = c.enemies(u)
        if not avail:
            return
        t = target if target.hp > 0 else c.nearest(u.pos, avail, 1)[0]
        c.teleport_near(u, t)
        c.mark('swing', u, t, radius=1)
        for e in c.nearby(t.pos, 1 - u.side, 1):
            c.hit(u, e, dmg, stun=1.0)

    ctx.schedule(chan, _slam)


def _alune_cast(u, target, ctx):
    ctx.channel(u, 0.5)
    main_dmg = ctx.ap(u, 0)
    splash_pool = ctx.ap(u, 1)

    def _impact(c, hit_t):
        c.mark('bomb', u, hit_t, radius=2)
        c.hit(u, hit_t, main_dmg, alune_overflow=True)
        victims = c.nearby(hit_t.pos, 1 - u.side, 2)
        if victims:
            share = splash_pool / len(victims)
            for e in victims:
                c.hit(u, e, share)

    ctx.fire_projectile(u, target, _impact, speed=8.0, vfx_kind='projectile', radius=2)


def _alune_kill(source, victim, attack, meta, ctx):
    if meta.get('alune_overflow') and meta.get('overkill', 0) > 0:
        over = meta['overkill']
        vpos = victim.pos

        def _spill(c):
            if source.hp <= 0:
                return
            near2 = c.nearest(vpos, c.enemies(source), 2)
            if near2:
                share = over / len(near2)
                for e in near2:
                    c.mark('confetti', vpos, e)
                    c.hit(source, e, share)

        ctx.schedule(0.1, _spill)


def _graves_cast(u, target, ctx):
    u.state['graves_shells'] = u.state.get('graves_shells', 0) + 2
    ctx.mark('shield', u)


def _graves_attack(u, target, ctx):
    if u.state.get('graves_shells', 0) <= 0:
        return False
    u.state['graves_shells'] -= 1
    ctx.dash_near(u, target)
    cells = ctx.cone(u.pos, target.pos, 2)
    ctx.mark('cone', u, target, cells=cells)
    pellet = ctx.ad(u, 0) + ctx.ap(u, 1)
    hit_units = [e for e in ctx.enemies(u) if e.pos in set(cells)]
    if target not in hit_units and target.hp > 0:
        hit_units.append(target)
    crit_any = False
    for _ in range(5):
        for e in hit_units:
            crit = ctx.rng.random() < u.crit
            crit_any = crit_any or crit
            ctx.hit(u, e, pellet * (u.crit_multiplier if crit else 1.0), 'physical', attack=True, is_crit=crit, graves_shell=True)
    mana = 10 + 5 * u.items['DA_SpearOfShojin'] + (4 if crit_any else 2) * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _graves_kill(source, victim, attack, meta, ctx):
    source.state['graves_shells'] = source.state.get('graves_shells', 0) + 1


def _mel_cast(u, target, ctx):
    bolts = int(ctx.raw(u, 0))
    per = ctx.ap(u, 1)
    chosen = ctx.nearest(u.pos, ctx.enemies(u), 3)
    if not chosen:
        return
    for i in range(bolts):
        e = chosen[i % len(chosen)]
        blues = e.state.get('mel_blues', 0)
        mult = 1.0 + 0.05 * (blues // 3)
        e.state['mel_blues'] = blues + 1
        ctx.hit(u, e, per * mult)
    for e in chosen:
        ctx.mark('confetti', u, e)


def _yone_scale(u, idx, ctx):
    base = ctx.raw(u, idx)
    ad_ratio = u.ad / u.star_base_ad if u.star_base_ad > 0 else 1.0
    ap_ratio = u.ap / 100.0
    return base * max(ad_ratio, ap_ratio)


def _yone_cast(u, target, ctx):
    slashes = int(ctx.raw(u, 1))
    waves = min(slashes, 10)
    ctx.channel(u, min(1.1, waves * 0.1 + 0.1))
    per = _yone_scale(u, 2, ctx)
    finisher = _yone_scale(u, 3, ctx)
    extra_mult = max(1.0, slashes / max(1, waves))
    for i in range(waves):
        def _slash(c, idx=i):
            if u.hp <= 0:
                return
            enemies = c.enemies(u)
            if not enemies:
                return
            t = target if target.hp > 0 else c.nearest(u.pos, enemies, 1)[0]
            others = [e for e in enemies if e is not t]
            pool = [t] + c.nearest(t.pos, others, 2)
            c.mark('swing', u, t, radius=1, duration=0.25)
            c.hit(u, pool[idx % len(pool)], per * extra_mult, 'physical')

        if i == 0:
            _slash(ctx)
        else:
            ctx.schedule(round(i * 0.1, 2), _slash)

    def _finish(c):
        if u.hp <= 0:
            return
        enemies = c.enemies(u)
        if not enemies:
            return
        t = target if target.hp > 0 else c.nearest(u.pos, enemies, 1)[0]
        c.mark('blast', u, t)
        c.hit(u, t, finisher, 'physical')

    ctx.schedule(round(waves * 0.1, 2), _finish)


def _locke_after_attack(u, target, crit, ctx):
    marks = target.state.get('locke_marks', 0)
    amp = 1.0 + 0.15 * marks
    ctx.hit(u, target, ctx.ap(u, 0) * amp)


def _locke_cast(u, target, ctx):
    in4 = [e for e in ctx.enemies(u) if distance(u.pos, e.pos) <= 4]
    aim = ctx.farthest(u, in4) or target
    ray = ctx.line(u.pos, aim.pos)[1:]
    ctx.mark('line', u, aim, cells=ray)
    nail = ctx.ap(u, 1)
    hit_enemies = [e for e in ctx.enemies(u) if e.pos in set(ray)]
    if aim not in hit_enemies and aim.hp > 0:
        hit_enemies.append(aim)
    for _ in range(3):
        for e in hit_enemies:
            e.state['locke_marks'] = e.state.get('locke_marks', 0) + 1
            amp = 1.0 + 0.15 * e.state['locke_marks']
            ctx.hit(u, e, nail * amp)
    ctx.teleport_near(u, aim)
    u.target = aim
    amp = 1.0 + 0.15 * aim.state.get('locke_marks', 0)
    ctx.mark('blast', u, aim)
    ctx.hit(u, aim, ctx.ap(u, 2) * amp)


def _jhin_start(u, ctx):
    # Convert 1% bonus AS to 0.8% bonus AD
    bonus_as_pct = u.item_as_pct * 100.0
    if bonus_as_pct > 0:
        u.ad *= (1.0 + 0.008 * bonus_as_pct)
        u.item_as_pct = 0.0
        u.attack_speed = u.base_attack_speed
    u.mana = 0.0
    u.start_mana = 0.0
    u.state['jhin_seq'] = 0


def _jhin_attack(u, target, ctx):
    shot = int(u.mana) + 1
    seq = u.state.get('jhin_seq', 0)
    crit = ctx.rng.random() < u.crit
    c_mult = u.crit_multiplier if crit else 1.0
    violins = 4 if seq >= 4 else shot
    violin_dmg = ctx.ad(u, 0) * violins * c_mult
    if shot >= 4:
        u.mana = 0.0
        u.casts += 1
        seq += 1
        u.state['jhin_seq'] = seq
        if seq >= 4:
            u.attack_range = 10
        dmg = (ctx.ad(u, 1) + ctx.ap(u, 2)) * c_mult + violin_dmg
        if seq >= 4:
            cells = ctx.ray(u.pos, target.pos, 7)
            ctx.mark('line', u, target, cells=cells)
            victims = [e for e in ctx.enemies(u) if e.pos in set(cells)]
            if target not in victims and target.hp > 0:
                victims.insert(0, target)
            victims.sort(key=lambda e: distance(u.pos, e.pos))
            m = 1.0
            for e in victims:
                ctx.hit(u, e, dmg * m, 'physical', attack=True, is_crit=crit, charm=4.0)
                m *= 0.4
        else:
            ctx.mark('projectile', u, target)
            ctx.hit(u, target, dmg, 'physical', attack=True, is_crit=crit, charm=4.0)
    else:
        u.mana = float(shot)
        base_dmg = u.ad * c_mult
        if seq >= 4:
            cells = ctx.ray(u.pos, target.pos, 7)
            victims = [e for e in ctx.enemies(u) if e.pos in set(cells)]
            if target not in victims and target.hp > 0:
                victims.insert(0, target)
            victims.sort(key=lambda e: distance(u.pos, e.pos))
            m = 1.0
            for e in victims:
                ctx.hit(u, e, (base_dmg + violin_dmg) * m, 'physical', attack=True, is_crit=crit, charm=4.0)
                m *= 0.4
        else:
            ctx.hit(u, target, base_dmg, 'physical', attack=True, is_crit=crit, charm=4.0)
            ctx.hit(u, target, violin_dmg, 'physical', attack=False, charm=4.0)
    return True


def _garen_cast(u, target, ctx):
    ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))
    cells = ctx.ray(u.pos, target.pos, 4)
    ctx.mark('line', u, target, cells=cells)
    dmg = ctx.ad(u, 2)

    def _wave(c):
        if u.hp <= 0:
            return
        hit_any = False
        for e in c.enemies(u):
            if e.pos in set(cells):
                c.hit(u, e, dmg, 'physical', weaken=4.0)
                hit_any = True
        if not hit_any and target.hp > 0:
            c.hit(u, target, dmg, 'physical', weaken=4.0)

    ctx.schedule(0.2, _wave)


def _yorick_cast(u, target, ctx):
    ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))
    u.state['yorick_until'] = round(ctx.now + 4.0, 6)
    ctx.mark('aura', u, radius=2)
    finale = ctx.ap(u, 3)

    def _final_note(c):
        if u.hp <= 0:
            return
        c.mark('bomb', u, u, radius=2)
        for e in c.nearby(u.pos, 1 - u.side, 2):
            c.hit(u, e, finale, chill=4.0)

    ctx.schedule(4.0, _final_note)


def _yorick_second(u, ctx):
    if ctx.now + EPS < u.state.get('yorick_until', 0.0):
        ctx.mark('pulse', u, radius=2)
        dmg = ctx.ap(u, 2)
        for e in ctx.nearby(u.pos, 1 - u.side, 2):
            ctx.hit(u, e, dmg)


def _leona_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 0), 4.0, u)
    rays = int(ctx.raw(u, 1))
    dmg = ctx.ap(u, 2)
    pool = ctx.nearby(u.pos, 1 - u.side, 2) or ctx.enemies(u)
    if not pool:
        return
    ctx.mark('aura', u, radius=2)
    for i in range(rays):
        e = pool[i % len(pool)]
        e.flat_mr_shred += 4.0
        ctx.hit(u, e, dmg)


def _vayne_tumble(u, ctx):
    if ctx.now + EPS >= u.state.get('vayne_cd', 0.0):
        u.state['vayne_cd'] = round(ctx.now + 4.0, 6)
        ctx.dash_open(u, u.target)
        u.temp_dr.append((0.50, round(ctx.now + 2.0, 6)))


def _vayne_damage_taken(target, source, amount, kind, ctx):
    _vayne_tumble(target, ctx)
    return amount


def _vayne_cast(u, target, ctx):
    _vayne_tumble(u, ctx)
    u.state['vayne_bolts'] = 3
    ctx.mark('shield', u)


def _vayne_attack(u, target, ctx):
    if u.state.get('vayne_bolts', 0) <= 0:
        return False
    u.state['vayne_bolts'] -= 1
    crit = ctx.rng.random() < u.crit
    c_mult = u.crit_multiplier if crit else 1.0
    ctx.mark('web', u, target)
    ctx.hit(u, target, ctx.ad(u, 0) * c_mult, 'physical', attack=True, is_crit=crit)
    pct = [0.015, 0.025, 0.20][_idx(u)] * (u.ap / 100.0)
    ctx.hit(u, target, target.max_hp * pct, 'true', attack=False)
    mana = 10 + 5 * u.items['DA_SpearOfShojin'] + (4 if crit else 2) * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _jinx_cast(u, target, ctx):
    ctx.channel(u, 1.2)
    per = ctx.ad(u, 0) + ctx.ap(u, 1)
    for wave in range(4):
        def _barrage(c):
            if u.hp <= 0:
                return
            pool = c.nearest(u.pos, c.enemies(u), 4)
            if not pool:
                return
            for i in range(4):
                e = pool[i % len(pool)]
                c.mark('projectile', u, e, duration=0.25)
                c.hit(u, e, per, 'physical')

        if wave == 0:
            _barrage(ctx)
        else:
            ctx.schedule(round(wave * 0.3, 2), _barrage)


def _thresh_second(u, ctx):
    if int(ctx.now) > 0 and int(ctx.now) % 6 == 0:
        uncharmed = [e for e in ctx.enemies(u) if ctx.now + EPS >= e.charmed_until]
        far = ctx.farthest(u, uncharmed)
        if far:
            far.charmed_until = round(ctx.now + 12.0, 6)
            ctx.mark('web', u, far)
    if ctx.now + EPS < u.state.get('thresh_until', 0.0):
        drain = ctx.ap(u, 1) / 3.0
        victims = ctx.nearest(u.pos, ctx.nearby(u.pos, 1 - u.side, 2), 3)
        for e in victims:
            ctx.mark('web', u, e)
            ctx.hit(u, e, drain)
            ctx.add_max_hp(u, drain)


def _thresh_cast(u, target, ctx):
    ctx.heal(u, ctx.ap(u, 0))
    u.state['thresh_until'] = round(ctx.now + 3.0, 6)
    u.temp_dr.append((0.15, round(ctx.now + 3.0, 6)))
    ctx.mark('aura', u, radius=2)


def _alistar_cast(u, target, ctx):
    missing_ratio = max(0.0, (u.max_hp - u.hp) / max(1.0, u.max_hp))
    ctx.heal(u, ctx.ap(u, 0) * (1.0 + missing_ratio))
    stun = ctx.raw(u, 1)
    dmg = ctx.ap(u, 2)
    ctx.mark('swing', u, target, radius=3)
    for e in ctx.nearby(target.pos, 1 - u.side, 3):
        ctx.hit(u, e, dmg, stun=stun)


def _ahri_start(u, ctx):
    u.state['ahri_flames'] = 6
    u.state['ahri_flow'] = False


def _ahri_cast(u, target, ctx):
    flames = u.state.get('ahri_flames', 6)
    per = ctx.ap(u, 1)
    if u.state.get('ahri_flow'):
        ctx.mark('bomb', u, target, radius=2)
        ctx.hit(u, target, ctx.ap(u, 2))
        victims = ctx.nearby(target.pos, 1 - u.side, 2) or [target]
        for i in range(flames):
            ctx.hit(u, victims[i % len(victims)], per)
    else:
        ctx.mark('confetti', u, target)
        for _ in range(flames):
            ctx.hit(u, target, per)
    gain = int(ctx.raw(u, 0))
    flames = min(14, flames + gain)
    u.state['ahri_flames'] = flames
    if flames >= 14:
        u.state['ahri_flow'] = True


def _aurora_cast(u, target, ctx):
    origin = u.pos
    ctx.dash_away(u)
    enemies = ctx.enemies(u)
    if not enemies:
        return
    # Best line through enemies
    best_cells = []
    best_hits = []
    for e in enemies:
        cells = ctx.ray(u.pos, e.pos, 6)
        hits = [x for x in enemies if x.pos in set(cells)]
        if len(hits) > len(best_hits):
            best_hits = hits
            best_cells = cells
    if not best_hits:
        best_hits = [target]
        best_cells = ctx.ray(u.pos, target.pos, 6)
    ctx.mark('line', u, best_hits[0], cells=best_cells)
    best_hits.sort(key=lambda x: x.hp, reverse=True)
    hi = ctx.ap(u, 0)
    lo = ctx.ap(u, 1)
    for i, e in enumerate(best_hits):
        ctx.hit(u, e, hi if i < 2 else lo)
    # Teleport back if origin still free
    if origin not in {f.pos for f in ctx.alive() if f is not u}:
        u.pos = origin


def _xayah_cast(u, target, ctx):
    feathers = int(ctx.raw(u, 0))
    per = ctx.ad(u, 1) + ctx.ap(u, 2)
    ctx.mark('confetti', u, target)
    for _ in range(feathers):
        target.flat_armor_shred += 1.0
        ctx.hit(u, target, per, 'physical')


HANDLERS = {
    'DA_Yasuo19': {'on_cast': _yasuo_cast},
    'DA_Kayle19': {'after_attack': _kayle_after_attack, 'on_cast': _kayle_cast},
    'DA_Wukong19': {'on_cast': _wukong_cast},
    'DA_Shyvana19': {'on_damage_taken': _shyvana_damage_taken, 'after_attack': _shyvana_after_attack, 'on_cast': _shyvana_cast},
    'DA_Yuumi19': {'on_cast': _yuumi_cast, 'on_second': _yuumi_second, 'on_enemy_death': _yuumi_enemy_death},
    'DA_Zac19': {'on_cast': _zac_cast},
    'DA_Alune19': {'on_cast': _alune_cast, 'on_kill': _alune_kill},
    'DA_Graves19': {'on_cast': _graves_cast, 'on_attack': _graves_attack, 'on_kill': _graves_kill},
    'DA_Mel19': {'on_cast': _mel_cast},
    'DA_Yone19': {'on_cast': _yone_cast},
    'DA_Locke19': {'after_attack': _locke_after_attack, 'on_cast': _locke_cast},
    'DA_Jhin19': {'on_start': _jhin_start, 'on_attack': _jhin_attack},
    'DA_Garen19': {'on_cast': _garen_cast},
    'DA_Yorick19': {'on_cast': _yorick_cast, 'on_second': _yorick_second},
    'DA_Leona19': {'on_cast': _leona_cast},
    'DA_Vayne19': {'on_damage_taken': _vayne_damage_taken, 'on_cast': _vayne_cast, 'on_attack': _vayne_attack},
    'DA_Jinx19': {'on_cast': _jinx_cast},
    'DA_Thresh19': {'on_second': _thresh_second, 'on_cast': _thresh_cast},
    'DA_Alistar19': {'on_cast': _alistar_cast},
    'DA_19_Ahri': {'on_start': _ahri_start, 'on_cast': _ahri_cast},
    'DA_Aurora19': {'on_cast': _aurora_cast},
    'DA_Xayah19': {'on_cast': _xayah_cast},
}
