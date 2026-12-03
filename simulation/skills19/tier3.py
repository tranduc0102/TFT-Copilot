"""Experimental S19 skill & passive handlers for all Cost 3 (16) champions."""
from simulation.season19 import EPS, distance


def _evelynn_start(u, ctx):
    # Teleport behind current/nearest enemy and enter 15s stealth (untargetable + 50% DR while >=3 other allies alive)
    enemies = ctx.enemies(u)
    if enemies:
        near = ctx.nearest(u.pos, enemies, 1)[0]
        ctx.teleport_near(u, near, backline_bias=True)
    u.state['eve_stealth_until'] = round(ctx.now + 15.0, 6)


def _evelynn_second(u, ctx):
    if ctx.now + EPS < u.state.get('eve_stealth_until', 0.0):
        other_allies = len([a for a in ctx.allies(u, include_self=False)])
        if other_allies >= 3:
            u.untargetable_until = max(u.untargetable_until, round(ctx.now + 1.1, 6))
            u.temp_dr.append((0.50, round(ctx.now + 1.0, 6)))


def _evelynn_cast(u, target, ctx):
    cells = ctx.cone(u.pos, target.pos, 2)
    ctx.mark('cone', u, target, cells=cells)
    ctx.hit(u, target, ctx.ap(u, 0), ignore_mr=0.40)
    sec = ctx.ap(u, 1)
    for e in ctx.enemies(u):
        if e is not target and e.pos in set(cells):
            ctx.hit(u, e, sec, ignore_mr=0.40)


def _viego_cast(u, target, ctx):
    ctx.channel(u, 0.5)
    swords = 10 + u.state.get('viego_bonus_swords', 0)
    per = ctx.ad(u, 0) + ctx.ap(u, 1)

    def _impale(c):
        if u.hp <= 0:
            return
        t = target if target.hp > 0 else (c.nearest(u.pos, c.enemies(u), 1)[0] if c.enemies(u) else None)
        if not t:
            return
        c.mark('blast', u, t)
        for _ in range(swords):
            c.hit(u, t, per, 'physical')

    ctx.schedule(0.4, _impale)


def _galio_cast(u, target, ctx):
    ctx.shield(u, ctx.hp(u, 0) + ctx.ap(u, 1), 4.0, u)
    aim = ctx.highest_damage(ctx.enemies(u)) or target
    ctx.mark('blast', u, aim)
    ctx.hit(u, aim, ctx.ap(u, 2), stun=1.0)


def _kaisa_after_attack(u, target, crit, ctx):
    cnt = u.state.get('kaisa_hits', 0) + 1
    u.state['kaisa_hits'] = cnt
    if cnt % 3 == 0:
        dmg = ctx.ad(u, 0) + ctx.ap(u, 1)
        ctx.mark('confetti', u, target)
        for _ in range(3):
            ctx.hit(u, target, dmg, 'physical')


def _kaisa_cast(u, target, ctx):
    u.bonus_as += 0.15
    ctx.mark('shield', u, radius=0)


def _ksante_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 0), 4.0, u)
    cells = ctx.ray(u.pos, target.pos, 2)
    ctx.mark('line', u, target, cells=cells)
    dmg = ctx.ad(u, 1)
    hit_any = False
    for e in ctx.enemies(u):
        if e.pos in set(cells) or e is target:
            ctx.hit(u, e, dmg, 'physical', stun=1.25)
            hit_any = True
    if not hit_any:
        ctx.hit(u, target, dmg, 'physical', stun=1.25)
    # Taunt nearby enemies
    for e in ctx.nearby(u.pos, 1 - u.side, 2):
        e.target = u


def _bard_after_attack(u, target, crit, ctx):
    # Traveler's Horn passive: bonus mana on attack
    ctx.gain_mana(u, 4.0)


def _bard_cast(u, target, ctx):
    cells = ctx.ray(u.pos, target.pos, 5)
    ctx.mark('line', u, target, cells=cells)
    base = ctx.ap(u, 0)
    hit_list = [e for e in ctx.enemies(u) if e.pos in set(cells)]
    if target not in hit_list and target.hp > 0:
        hit_list.insert(0, target)
    hit_list.sort(key=lambda e: distance(u.pos, e.pos))
    mult = 1.0
    for e in hit_list:
        ctx.hit(u, e, base * mult)
        mult = max(0.3, mult * 0.7)


def _braum_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 0) + ctx.hp(u, 1), 4.0, u)
    ctx.mark('swing', u, u, radius=1)
    dmg = ctx.ap(u, 2)
    for e in ctx.nearby(u.pos, 1 - u.side, 1):
        ctx.hit(u, e, dmg, stun=1.5)


def _draven_cast(u, target, ctx):
    ctx.mark('bomb', u, target, radius=1)
    ctx.hit(u, target, ctx.ad(u, 0), 'physical')
    vpos = target.pos
    dps = ctx.ad(u, 1) + ctx.ap(u, 2)
    vortexes = u.state.setdefault('draven_vortexes', [])
    vortexes.append((vpos, dps, round(ctx.now + 3.0, 6)))


def _draven_second(u, ctx):
    vortexes = u.state.get('draven_vortexes')
    if not vortexes:
        return
    active = []
    for vpos, dps, exp in vortexes:
        if exp > ctx.now + EPS:
            active.append((vpos, dps, exp))
            ctx.mark('aura', u, vpos, radius=1)
            victims = ctx.nearby(vpos, 1 - u.side, 1)
            if victims:
                share = dps / len(victims)
                for e in victims:
                    ctx.hit(u, e, share, 'physical')
    u.state['draven_vortexes'] = active


def _tibbers_enrage(u, ctx):
    if u.state.get('tibbers_enraged'):
        return
    u.state['tibbers_enraged'] = True
    ctx.add_max_hp(u, ctx.ap(u, 0))
    u.ad *= 2.0
    u.state['tibbers_as_start'] = ctx.now
    u.temp_as.append((2.0, round(ctx.now + 6.0, 6)))
    ctx.mark('aura', u, radius=1)


def _tibbers_damage_taken(target, source, amount, kind, ctx):
    if not target.state.get('tibbers_enraged') and (target.hp - amount) <= target.max_hp * 0.30:
        _tibbers_enrage(target, ctx)
    return amount


def _tibbers_ally_death(tibbers, victim, ctx):
    if victim.api == 'DA_Annie19':
        _tibbers_enrage(tibbers, ctx)


def _tibbers_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 1), 4.0, u)
    if u.state.get('tibbers_enraged'):
        u.temp_as = [(a, e) for a, e in u.temp_as if a != 2.0]
        u.temp_as.append((2.0, round(ctx.now + 6.0, 6)))
    ctx.mark('shield', u)


def _swain_cast(u, target, ctx):
    if u.casts == 1:
        ctx.add_max_hp(u, ctx.ap(u, 0))
        u.state['swain_demon'] = True
        u.state['swain_bonus_ticks'] = 0
    else:
        ctx.heal(u, ctx.ap(u, 2))
        u.state['swain_bonus_ticks'] = u.state.get('swain_bonus_ticks', 0) + 1
    ctx.mark('aura', u, radius=1)


def _swain_second(u, ctx):
    if u.state.get('swain_demon'):
        ctx.mark('pulse', u, radius=1)
        dmg = ctx.ap(u, 1) + ctx.ap(u, 3) * u.state.get('swain_bonus_ticks', 0)
        for e in ctx.nearby(u.pos, 1 - u.side, 1):
            ctx.hit(u, e, dmg)


def _malzahar_cast(u, target, ctx):
    # 2s beam (260/390/625 split across 4 pulses) + 4 radius-1 explosions (36/54/86 + 30% Shred 4s)
    ctx.channel(u, 1.6)
    beam_tick = ctx.ap(u, 0) / 4.0
    boom = ctx.ap(u, 1)
    for step in range(4):
        def _pulse(c):
            if u.hp <= 0:
                return
            t = target if target.hp > 0 else (c.nearest(u.pos, c.enemies(u), 1)[0] if c.enemies(u) else None)
            if not t:
                return
            c.mark('bomb', u, t, radius=1)
            c.hit(u, t, beam_tick, mr_shred=4.0)
            for e in c.nearby(t.pos, 1 - u.side, 1):
                c.hit(u, e, boom, mr_shred=4.0)
        if step == 0:
            _pulse(ctx)
        else:
            ctx.schedule(step * 0.5, _pulse)


def _ekko_damage_taken(target, source, amount, kind, ctx):
    hist = target.state.setdefault('ekko_hist', [])
    hist.append((ctx.now, amount * 0.30))
    return amount


def _ekko_cast(u, target, ctx):
    hist = u.state.get('ekko_hist', [])
    stored = sum(dmg for ts, dmg in hist if ctx.now - ts <= 4.0 + EPS)
    u.state['ekko_hist'] = []
    ctx.heal(u, stored + ctx.ap(u, 0))
    ctx.mark('blast', u, target)
    ctx.hit(u, target, ctx.ap(u, 1))


def _briar_cast(u, target, ctx):
    ctx.heal(u, ctx.ap(u, 0))
    in_range = [e for e in ctx.enemies(u) if distance(u.pos, e.pos) <= 3]
    aim = ctx.farthest(u, in_range) or target
    ctx.teleport_near(u, aim)
    ctx.mark('swing', u, aim, radius=1)
    splash = ctx.ad(u, 1)
    for e in ctx.nearby(aim.pos, 1 - u.side, 1):
        ctx.hit(u, e, splash, 'physical')
    u.target = aim
    u.state['briar_frenzy'] = 3


def _briar_attack(u, target, ctx):
    if u.state.get('briar_frenzy', 0) <= 0:
        return False
    u.state['briar_frenzy'] -= 1
    ctx.mark('swing', u, target, radius=0)
    crit = ctx.rng.random() < u.crit
    dmg = ctx.ad(u, 2) * (u.crit_multiplier if crit else 1.0)
    ctx.hit(u, target, dmg, 'physical', attack=True, is_crit=crit)
    mana = 10 + 5 * u.items['DA_SpearOfShojin'] + (4 if crit else 2) * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _senna_cast(u, target, ctx):
    marked = target.state.setdefault('senna_marks', set())
    ctx.mark('confetti', u, target)
    if u.id in marked:
        marked.remove(u.id)
        ctx.hit(u, target, ctx.ad(u, 2) + ctx.ap(u, 3), 'physical')
        u.dmg_amp += 0.08
    else:
        marked.add(u.id)
        ctx.hit(u, target, ctx.ad(u, 0) + ctx.ap(u, 1), 'physical')


def _senna_on_enemy_death(senna, victim, ctx):
    marked = victim.state.get('senna_marks')
    if marked and senna.id in marked:
        marked.discard(senna.id)
        senna.dmg_amp += 0.08


def _syndra_cast(u, target, ctx):
    ctx.mark('web', u, target)
    ctx.hit(u, target, ctx.ap(u, 0))
    others = [e for e in ctx.enemies(u) if e is not target]
    if others:
        # Fewest items behind target
        sec = min(others, key=lambda e: (sum(e.items.values()), -distance(u.pos, e.pos), ctx.rng.random()))
        ctx.mark('web', target, sec)
        ctx.hit(u, sec, ctx.ap(u, 1))


def _amumu_cast(u, target, ctx):
    ctx.heal(u, ctx.ap(u, 0))
    stun_dur = ctx.raw(u, 2)
    dmg = ctx.ap(u, 1)
    chosen = ctx.nearest(u.pos, ctx.enemies(u), 4)
    ctx.mark('aura', u, radius=2)
    for e in chosen:
        ctx.hit(u, e, dmg, stun=stun_dur)


HANDLERS = {
    'DA_Evelynn19': {'on_start': _evelynn_start, 'on_second': _evelynn_second, 'on_cast': _evelynn_cast},
    'DA_Viego19': {'on_cast': _viego_cast},
    'DA_Galio19': {'on_cast': _galio_cast},
    'DA_KaiSa19': {'after_attack': _kaisa_after_attack, 'on_cast': _kaisa_cast},
    'DA_KSante19': {'on_cast': _ksante_cast},
    'DA_Bard19': {'after_attack': _bard_after_attack, 'on_cast': _bard_cast},
    'DA_Braum19': {'on_cast': _braum_cast},
    'DA_Draven19': {'on_cast': _draven_cast, 'on_second': _draven_second},
    'DA_Tibbers19': {'on_cast': _tibbers_cast, 'on_damage_taken': _tibbers_damage_taken, 'on_ally_death': _tibbers_ally_death},
    'DA_Swain19': {'on_cast': _swain_cast, 'on_second': _swain_second},
    'DA_Malzahar19': {'on_cast': _malzahar_cast},
    'DA_Ekko19': {'on_cast': _ekko_cast, 'on_damage_taken': _ekko_damage_taken},
    'DA_Briar19': {'on_cast': _briar_cast, 'on_attack': _briar_attack},
    'DA_Senna19': {'on_cast': _senna_cast, 'on_enemy_death': _senna_on_enemy_death},
    'DA_Syndra19': {'on_cast': _syndra_cast},
    'DA_Amumu19': {'on_cast': _amumu_cast},
}
