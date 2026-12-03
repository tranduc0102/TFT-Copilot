"""Experimental S19 skill & passive handlers for all Cost 1 (15) and Cost 2 (18) champions."""
from simulation.season19 import EPS, distance


def _idx(u):
    return min(2, u.star - 1)


# =========================== COST 1 (15) ===========================

def _elise_cast(u, target, ctx):
    if u.casts == 1:
        ctx.add_max_hp(u, ctx.ap(u, 0))
    else:
        ctx.heal(u, ctx.ap(u, 2))
    enemies = ctx.enemies(u)
    aim = ctx.highest_damage(enemies) or target
    dmg = ctx.ap(u, 1)

    def _web_hit(c, hit_t):
        c.mark('web', u, hit_t)
        c.hit(u, hit_t, dmg, stun=1.5)

    ctx.fire_projectile(u, aim, _web_hit, speed=8.0, intercept=True, vfx_kind='web')


def _zoe_cast(u, target, ctx):
    enemies = ctx.enemies(u)
    aim = ctx.farthest(u, enemies) or target
    dmg = ctx.ap(u, 0)

    def _star_hit(c, hit_t):
        c.mark('web', u, hit_t)
        c.hit(u, hit_t, dmg, bounce=True)

    ctx.fire_projectile(u, aim, _star_hit, speed=8.0, intercept=True, vfx_kind='projectile')


def _zoe_kill(source, victim, attack, meta, ctx):
    if meta.get('bounce') and meta.get('overkill', 0) > 0:
        overkill = meta['overkill']
        vpos = victim.pos

        def _bounce(c):
            if source.hp <= 0:
                return
            avail = c.enemies(source)
            if not avail:
                return
            nxt = c.nearest(vpos, avail, 1)[0]
            c.mark('web', vpos, nxt)
            c.hit(source, nxt, overkill, bounce=True)

        ctx.schedule(0.2, _bounce)


def _kennen_second(u, ctx):
    ctx.mark('pulse', u, radius=1)
    for e in ctx.nearby(u.pos, 1 - u.side, 1):
        ctx.hit(u, e, ctx.ap(u, 1))


def _kennen_dr(target, source, amount, kind, ctx):
    return max(0.0, amount - 7.0 - ctx.ap(target, 0))


def _kayn_cast(u, target, ctx):
    cells = ctx.ray(u.pos, target.pos, 2)
    ctx.mark('line', u, target, cells=cells)
    dmg = ctx.ad(u, 0) + ctx.ap(u, 1)
    hit_any = False
    for e in ctx.enemies(u):
        if e.pos in set(cells):
            ctx.hit(u, e, dmg, 'physical')
            hit_any = True
    if not hit_any:
        ctx.hit(u, target, dmg, 'physical')


def _katarina_cast(u, target, ctx):
    ctx.mark('swing', u, u, radius=1)
    spin = ctx.ap(u, 0)
    for e in ctx.nearby(u.pos, 1 - u.side, 1):
        ctx.hit(u, e, spin, charm=8.0)
    ctx.hit(u, target, ctx.ap(u, 1), charm=8.0)


def _kobuko_cast(u, target, ctx):
    u.state['kobuko_until'] = round(ctx.now + 8.0, 6)
    ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))
    ctx.mark('heal', u, radius=0)


def _kobuko_second(u, ctx):
    if ctx.now + EPS < u.state.get('kobuko_until', 0.0):
        ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))
        ctx.mark('heal', u, radius=0)


def _ziggs_after_attack(u, target, crit, ctx):
    ctx.hit(u, target, ctx.ap(u, 0))


def _ziggs_cast(u, target, ctx):
    main = ctx.ap(u, 1)
    splash = ctx.ap(u, 2)

    def _boom(c, hit_t):
        c.mark('bomb', u, hit_t, radius=1)
        c.hit(u, hit_t, main)
        for e in c.nearby(hit_t.pos, 1 - u.side, 1):
            if e is not hit_t:
                c.hit(u, e, splash)

    ctx.fire_projectile(u, target, _boom, speed=7.0, vfx_kind='projectile', radius=1)


def _taric_cast(u, target, ctx):
    ctx.mark('shield', u)
    val = ctx.ap(u, 0)
    ctx.shield(u, val, 4.0, u)
    allies = [a for a in ctx.nearby(u.pos, u.side, 2) if a is not u and a.hp < a.max_hp]
    if allies:
        ally = ctx.lowest_hp_ratio(allies)
        ctx.shield(ally, val, 4.0, u)
        ctx.mark('shield', u, ally)


def _olaf_after_attack(u, target, crit, ctx):
    ctx.heal(u, ctx.hp(u, 0) + ctx.ap(u, 1))


def _olaf_lethal(target, source, ctx):
    if not target.state.get('olaf_revived'):
        target.state['olaf_revived'] = True
        target.state['olaf_undying'] = True
        target.hp = target.max_hp
        target.healing += target.max_hp
        target.bonus_as += 1.0
        ctx.mark('shield', target)
        return True
    return False


def _olaf_second(u, ctx):
    if u.state.get('olaf_undying') and u.hp > 0:
        u.hp = max(0.0, u.hp - u.max_hp * 0.22)


def _neeko_cast(u, target, ctx):
    ctx.mark('confetti', u, target)
    dmg = ctx.ap(u, 0)
    for _ in range(3):
        ctx.hit(u, target, dmg)


def _neeko_kill(source, victim, attack, meta, ctx):
    if not attack:
        source.ap += 1.0


def _sett_cast(u, target, ctx):
    ctx.heal(u, ctx.ap(u, 0) + ctx.hp(u, 1))
    ctx.mark('swing', u, target, radius=0)
    strike = ctx.hp(u, 2)
    ctx.hit(u, target, strike, 'physical')
    ctx.hit(u, target, strike, 'physical')


def _gnar_attack(u, target, ctx):
    if u.mana + 1 >= u.max_mana:
        u.mana = 0.0
        u.casts += 1
        u.bonus_as += 0.09
        ctx.mark('web', u, target)
        ctx.hit(u, target, ctx.ad(u, 0), 'physical', attack=False)
    else:
        u.mana += 1.0
        crit = ctx.rng.random() < u.crit
        ctx.hit(u, target, u.ad * (u.crit_multiplier if crit else 1.0), 'physical', attack=True, is_crit=crit)
    return True


def _yunara_cast(u, target, ctx):
    u.state['yunara_orbs'] = u.state.get('yunara_orbs', 0) + 1
    ctx.mark('shield', u, radius=0)


def _yunara_after_attack(u, target, crit, ctx):
    orbs = u.state.get('yunara_orbs', 0)
    if orbs > 0:
        dmg = ctx.ad(u, 0) + ctx.ap(u, 1)
        for _ in range(orbs):
            ctx.hit(u, target, dmg, 'physical')


def _lillia_cast(u, target, ctx):
    ctx.mark('swing', u, target, radius=1)
    ctx.heal(u, ctx.ap(u, 0))
    for e in ctx.nearby(target.pos, 1 - u.side, 1):
        ctx.hit(u, e, ctx.ap(u, 1), weaken=5.0)


def _varus_cast(u, target, ctx):
    main = ctx.ad(u, 0) + ctx.ap(u, 1)
    splash = ctx.ad(u, 2) + ctx.ap(u, 3)

    def _arrow_hit(c, hit_t):
        c.mark('bomb', u, hit_t, radius=1)
        c.hit(u, hit_t, main, 'physical', chill=4.0)
        for e in c.nearby(hit_t.pos, 1 - u.side, 1):
            if e is not hit_t:
                c.hit(u, e, splash, 'physical', chill=4.0)

    ctx.fire_projectile(u, target, _arrow_hit, speed=8.5, vfx_kind='projectile', radius=1)


# =========================== COST 2 (18) ===========================

def _ezreal_cast(u, target, ctx):
    main = ctx.ad(u, 0) + ctx.ap(u, 1)
    splash = ctx.ad(u, 2) + ctx.ap(u, 3)

    def _bolt_hit(c, hit_t):
        c.mark('bomb', u, hit_t, radius=1)
        c.hit(u, hit_t, main, 'physical')
        for e in c.nearby(hit_t.pos, 1 - u.side, 1):
            if e is not hit_t:
                c.hit(u, e, splash, 'physical')

    ctx.fire_projectile(u, target, _bolt_hit, speed=8.5, vfx_kind='projectile', radius=1)


def _illaoi_cast(u, target, ctx):
    ctx.heal(u, ctx.ap(u, 0))
    cells = ctx.ray(u.pos, target.pos, 2)
    ctx.mark('line', u, target, cells=cells)
    dmg = ctx.ap(u, 1)
    hit_any = False
    for e in ctx.enemies(u):
        if e.pos in set(cells):
            ctx.hit(u, e, dmg)
            hit_any = True
    if not hit_any:
        ctx.hit(u, target, dmg)


def _nasus_pulse(u, ctx):
    ctx.mark('aura', u, radius=2)
    ctx.heal(u, ctx.ap(u, 0))
    for ally in ctx.nearby(u.pos, u.side, 2):
        if ally is not u:
            ctx.heal(ally, ctx.ap(u, 1))
    for e in ctx.nearby(u.pos, 1 - u.side, 2):
        ctx.hit(u, e, ctx.ap(u, 2), charm=(4.0 if e.max_hp < u.max_hp else 0.0))


def _nasus_cast(u, target, ctx):
    u.state['nasus_until'] = round(ctx.now + 5.0, 6)
    _nasus_pulse(u, ctx)


def _nasus_second(u, ctx):
    if ctx.now + EPS < u.state.get('nasus_until', 0.0):
        _nasus_pulse(u, ctx)


def _karthus_cast(u, target, ctx):
    dmg = ctx.ap(u, 0)

    def _blast(c):
        if u.hp <= 0:
            return
        t = target
        if t.hp <= 0:
            avail = c.enemies(u)
            if not avail:
                return
            t = c.rng.choice(avail)
        c.hit(u, t, dmg, chain=True)
        c.mark('blast', u, t)

    ctx.schedule(0.5, _blast)


def _karthus_kill(source, victim, attack, meta, ctx):
    if meta.get('chain'):
        raw_amount = meta.get('raw_amount', 0.0) * 0.7

        def _recast(c):
            if source.hp <= 0:
                return
            avail = c.enemies(source)
            if not avail:
                return
            t = c.rng.choice(avail)
            c.hit(source, t, raw_amount, chain=True)
            c.mark('blast', source, t)

        ctx.schedule(0.5, _recast)


def _camille_cast(u, target, ctx):
    cells = ctx.cone(u.pos, target.pos, 2)
    ctx.mark('cone', u, target, cells=cells)
    sweep = ctx.ad(u, 1) + ctx.ap(u, 2)
    for e in ctx.enemies(u):
        if e.pos in set(cells):
            ctx.hit(u, e, sweep, 'physical')


def _camille_on_enemy_death(camille, victim, ctx):
    if camille.target is victim:
        dmg = ctx.ad(camille, 0)

        def _hook(c):
            if camille.hp <= 0:
                return
            avail = c.enemies(camille)
            if not avail:
                return
            nxt = c.nearest(camille.pos, avail, 1)[0]
            camille.target = nxt
            c.mark('web', camille, nxt)
            c.hit(camille, nxt, dmg, 'physical')

        ctx.schedule(0.1, _hook)


def _lucian_cast(u, target, ctx):
    ctx.dash_open(u, target)
    ctx.mark('confetti', u, target)
    shot = ctx.ad(u, 0) + ctx.ap(u, 1)
    ctx.hit(u, target, shot, 'physical')
    ctx.hit(u, target, shot, 'physical')


def _gragas_mult(u, ctx):
    # +12% per 3-star K/DA ally on board
    kda_3 = sum(
        1 for a in ctx.allies(u, include_self=True)
        if a.star >= 3 and 'K/DA' in ctx.unit_traits(a.api)
    )
    return 1.0 + 0.12 * kda_3


def _gragas_cast(u, target, ctx):
    u.state['gragas_until'] = round(ctx.now + 5.0, 6)
    ctx.heal(u, (ctx.hp(u, 0) + ctx.ap(u, 1)) * _gragas_mult(u, ctx))
    ctx.mark('heal', u, radius=0)


def _gragas_second(u, ctx):
    if ctx.now + EPS < u.state.get('gragas_until', 0.0):
        ctx.heal(u, (ctx.hp(u, 0) + ctx.ap(u, 1)) * _gragas_mult(u, ctx))


def _gragas_after_attack(u, target, crit, ctx):
    if ctx.now + EPS < u.state.get('gragas_until', 0.0):
        ctx.hit(u, target, (ctx.hp(u, 2) + ctx.ap(u, 3)) * _gragas_mult(u, ctx))


def _qiyana_cast(u, target, ctx):
    colors = ['red', 'green', 'blue', 'gold']
    idx = u.state.get('qiyana_idx', 0)
    color = colors[idx % 4]
    u.state['qiyana_idx'] = idx + 1
    if color == 'gold':
        color = ctx.rng.choice(['red', 'green', 'blue'])
    ctx.dash_near(u, target)
    cells = ctx.ray(u.pos, target.pos, 2)
    ctx.mark('line', u, target, cells=cells)
    mult = 1.2 if color == 'red' else 1.0
    vamp = 0.2 if color == 'green' else 0.0
    primary = (ctx.ad(u, 0) + ctx.ap(u, 1)) * mult
    secondary = (ctx.ad(u, 2) + ctx.ap(u, 3)) * mult
    ctx.hit(u, target, primary, 'physical', vamp=vamp)
    for e in ctx.enemies(u):
        if e is not target and e.pos in set(cells):
            ctx.hit(u, e, secondary, 'physical', vamp=vamp)
    if color == 'blue':
        ctx.gain_mana(u, 10.0, ignore_lock=True)


def _annie_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 0), 4.0, u)
    cells = ctx.cone(u.pos, target.pos, 2)
    ctx.mark('cone', u, target, cells=cells)
    for e in ctx.enemies(u):
        if e.pos in set(cells):
            ctx.hit(u, e, ctx.ap(u, 1), burn_wound=4.0)


def _tristana_cast(u, target, ctx):
    chosen = ctx.nearest(u.pos, ctx.enemies(u), 3)
    base_b = ctx.ad(u, 0) + ctx.ap(u, 1)
    final_b = ctx.ad(u, 2) + ctx.ap(u, 3)
    for i, e in enumerate(chosen):
        ctx.mark('bomb', u, e, radius=0)
        ctx.hit(u, e, final_b if i == len(chosen) - 1 else base_b, 'physical')


def _lux_cast(u, target, ctx):
    ctx.mark('confetti', u, target)
    ctx.hit(u, target, ctx.ap(u, 0), lux_refund=True)
    others = [e for e in ctx.enemies(u) if e is not target]
    if others:
        sec = ctx.nearest(target.pos, others, 1)[0]
        ctx.mark('confetti', target, sec)
        ctx.hit(u, sec, ctx.ap(u, 1), lux_refund=True)


def _lux_kill(source, victim, attack, meta, ctx):
    if meta.get('lux_refund'):
        ctx.gain_mana(source, 8.0, ignore_lock=True)


def _renata_cast(u, target, ctx):
    # Apply 2 poison stacks to target and 1 stack to 2 nearby enemies (prioritizing unpoisoned)
    dps = ctx.ap(u, 0) / 15.0
    ctx.mark('confetti', u, target)

    def _apply_poison(enemy, stacks):
        enemy.state['renata_poison'] = enemy.state.get('renata_poison', [])
        for _ in range(stacks):
            enemy.state['renata_poison'].append((u, dps, round(ctx.now + 15.0, 6)))
        charm = 6.0 if enemy.star < u.star else 3.0
        enemy.charmed_until = max(enemy.charmed_until, round(ctx.now + charm, 6))

    _apply_poison(target, 2)
    others = [e for e in ctx.enemies(u) if e is not target]
    others.sort(key=lambda e: (1 if e.state.get('renata_poison') else 0, distance(target.pos, e.pos), ctx.rng.random()))
    for e in others[:2]:
        ctx.mark('confetti', target, e)
        _apply_poison(e, 1)


def _renata_second(u, ctx):
    # Tick Renata's active poison stacks on all living enemies
    for e in ctx.enemies(u):
        stacks = e.state.get('renata_poison')
        if not stacks:
            continue
        active = []
        dmg = 0.0
        for owner, dps, exp in stacks:
            if exp > ctx.now + EPS:
                active.append((owner, dps, exp))
                if owner is u:
                    dmg += dps
        e.state['renata_poison'] = active
        if dmg > 0:
            ctx.hit(u, e, dmg)


def _lulu_cast(u, target, ctx):
    allies = ctx.allies(u, include_self=True)
    if u.casts % 2 == 1:
        # Whimsy!: AS buff (45/55/65% + 35%*AP) + bonus magic on-hit for 5s
        ally = max(allies, key=lambda a: (a.base_attack_speed * a.ad, ctx.rng.random()))
        as_bonus = [0.45, 0.55, 0.65][_idx(u)] + 0.35 * (u.ap / 100.0)
        ally.temp_as.append((as_bonus, round(ctx.now + 5.0, 6)))
        ally.state['lulu_onhit'] = (u, ctx.ap(u, 0), round(ctx.now + 5.0, 6))
        ctx.mark('shield', u, ally)
    else:
        # Giantize: +175/260/395 temp max HP for 5s + adjacent magic DPS
        front = min(allies, key=lambda a: (a.attack_range, a.hp / max(1.0, a.max_hp)))
        ctx.add_max_hp(front, ctx.ap(u, 1), temp_duration=5.0)
        front.state['lulu_giant'] = (u, ctx.ap(u, 2), round(ctx.now + 5.0, 6))
        ctx.mark('aura', front, radius=1)


def _lulu_second(u, ctx):
    for ally in ctx.allies(u, include_self=True):
        g = ally.state.get('lulu_giant')
        if g and g[0] is u and g[2] > ctx.now + EPS:
            ctx.mark('pulse', ally, radius=1)
            for e in ctx.nearby(ally.pos, 1 - u.side, 1):
                ctx.hit(u, e, g[1])


def _ashe_cast(u, target, ctx):
    u.state['ashe_empowered'] = 6
    u.state['ashe_bonus_as'] = 0.30 + 0.20 * (u.ap / 100.0)
    ctx.mark('shield', u, radius=0)


def _ashe_attack(u, target, ctx):
    if u.state.get('ashe_empowered', 0) <= 0:
        return False
    u.state['ashe_empowered'] -= 1
    ctx.mark('confetti', u, target)
    arrow = ctx.ad(u, 0)
    crit_any = False
    for _ in range(3):
        crit = ctx.rng.random() < u.crit
        crit_any = crit_any or crit
        ctx.hit(u, target, arrow * (u.crit_multiplier if crit else 1.0), 'physical', attack=True, is_crit=crit)
    mana = 10 + 5 * u.items['DA_SpearOfShojin'] + (4 if crit_any else 2) * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _samira_after_attack(u, target, crit, ctx):
    if crit:
        target.charmed_until = max(target.charmed_until, round(ctx.now + 7.0, 6))


def _samira_cast(u, target, ctx):
    ctx.mark('confetti', u, target)
    bullet = ctx.ad(u, 0) + ctx.ap(u, 1)
    for _ in range(10):
        ctx.hit(u, target, bullet, 'physical')


def _seraphine_cast(u, target, ctx):
    # Indie: stream of notes dealing 550/825/1240 magic dmg over 2.5s (5 pulses every 0.5s)
    pulse = ctx.ap(u, 0) / 5.0
    for step in range(5):
        def _note(c, s=step):
            if u.hp <= 0:
                return
            t = target if target.hp > 0 else (c.nearest(u.pos, c.enemies(u), 1)[0] if c.enemies(u) else None)
            if t:
                c.mark('confetti', u, t)
                c.hit(u, t, pulse)
        if step == 0:
            _note(ctx)
        else:
            ctx.schedule(step * 0.5, _note)


def _jax_cast(u, target, ctx):
    ctx.mark('blast', u, target)
    ctx.hit(u, target, ctx.ap(u, 0), vamp=0.20)
    u.bonus_as += 0.15


def _renekton_cast(u, target, ctx):
    ctx.add_max_hp(u, ctx.ap(u, 0))
    ctx.mark('swing', u, u, radius=1)
    spin = ctx.hp(u, 1) + ctx.ap(u, 2)
    for e in ctx.nearby(u.pos, 1 - u.side, 1):
        ctx.hit(u, e, spin, 'physical')


HANDLERS = {
    'DA_Elise19': {'on_cast': _elise_cast},
    'DA_Zoe19': {'on_cast': _zoe_cast, 'on_kill': _zoe_kill},
    'DA_Kennen19': {'on_second': _kennen_second, 'on_damage_taken': _kennen_dr},
    'DA_Kayn19': {'on_cast': _kayn_cast},
    'DA_Katarina19': {'on_cast': _katarina_cast},
    'DA_Kobuko19': {'on_cast': _kobuko_cast, 'on_second': _kobuko_second},
    'DA_Ziggs19': {'after_attack': _ziggs_after_attack, 'on_cast': _ziggs_cast},
    'DA_Taric19': {'on_cast': _taric_cast},
    'DA_Olaf19': {'after_attack': _olaf_after_attack, 'on_lethal': _olaf_lethal, 'on_second': _olaf_second},
    'DA_Neeko19': {'on_cast': _neeko_cast, 'on_kill': _neeko_kill},
    'DA_Sett19': {'on_cast': _sett_cast},
    'DA_Gnar19': {'on_attack': _gnar_attack},
    'DA_Yunara19': {'on_cast': _yunara_cast, 'after_attack': _yunara_after_attack},
    'DA_Lillia19': {'on_cast': _lillia_cast},
    'DA_Varus19': {'on_cast': _varus_cast},
    'DA_Ezreal19': {'on_cast': _ezreal_cast},
    'DA_Illaoi19': {'on_cast': _illaoi_cast},
    'DA_Nasus19': {'on_cast': _nasus_cast, 'on_second': _nasus_second},
    'DA_Karthus19': {'on_cast': _karthus_cast, 'on_kill': _karthus_kill},
    'DA_Camille19': {'on_cast': _camille_cast, 'on_enemy_death': _camille_on_enemy_death},
    'DA_Lucian19': {'on_cast': _lucian_cast},
    'DA_Gragas19': {'on_cast': _gragas_cast, 'on_second': _gragas_second, 'after_attack': _gragas_after_attack},
    'DA_Qiyana19': {'on_cast': _qiyana_cast},
    'DA_Annie19': {'on_cast': _annie_cast},
    'DA_Tristana19': {'on_cast': _tristana_cast},
    'DA_Lux19': {'on_cast': _lux_cast, 'on_kill': _lux_kill},
    'DA_RenataGlasc19': {'on_cast': _renata_cast, 'on_second': _renata_second},
    'DA_Lulu19': {'on_cast': _lulu_cast, 'on_second': _lulu_second},
    'DA_Ashe19': {'on_cast': _ashe_cast, 'on_attack': _ashe_attack},
    'DA_Samira19': {'on_cast': _samira_cast, 'after_attack': _samira_after_attack},
    'DA_Seraphine19_Indie': {'on_cast': _seraphine_cast},
    'DA_Jax19': {'on_cast': _jax_cast},
    'DA_Renekton19': {'on_cast': _renekton_cast},
}
