"""Experimental S19 skill & passive handlers for all Cost 5 (19) and Cost 7 (4) champions."""
from simulation.season19 import EPS, distance


def _idx(u):
    return min(2, u.star - 1)


# =========================== COST 5 (19) ===========================

def _nunu_start(u, ctx):
    u.mana_regen += ctx.raw(u, 0)
    u.state['nunu_mult'] = 1.0
    u.state['nunu_radius'] = 1
    u.state['disco_pos'] = u.pos


def _nunu_second(u, ctx):
    rad = u.state.get('nunu_radius', 1)
    dmg = ctx.ap(u, 1) * u.state.get('nunu_mult', 1.0)
    bpos = u.state.get('disco_pos', u.pos)
    enemies = ctx.enemies(u)
    if enemies:
        dest = ctx.best_cluster(enemies, rad) or enemies[0]
        # Roll Disco Ball 1 hex (or 2 hexes after casting) toward enemy cluster
        steps = 2 if u.casts > 0 else 1
        for _ in range(steps):
            if distance(bpos, dest.pos) > 0:
                ray = ctx.line(bpos, dest.pos)
                if len(ray) > 1:
                    bpos = ray[1]
        u.state['disco_pos'] = bpos
    ctx.mark('disco_ball', u, bpos, radius=rad, duration=1.0)
    for e in ctx.nearby(bpos, 1 - u.side, rad):
        ctx.hit(u, e, dmg)


def _nunu_cast(u, target, ctx):
    inc = [0.30, 0.30, 2.00][_idx(u)]
    u.state['nunu_mult'] = u.state.get('nunu_mult', 1.0) + inc
    u.state['nunu_radius'] = min(3, 1 + u.casts // 2)
    bpos = u.state.get('disco_pos', u.pos)
    ctx.mark('disco_ball', u, bpos, radius=u.state['nunu_radius'], duration=1.0)


def _aphelios_after_attack(u, target, crit, ctx):
    cnt = u.state.get('aph_hits', 0) + 1
    u.state['aph_hits'] = cnt
    chakrams = u.state.get('aph_chakrams', 0)
    if cnt % 4 == 0 and chakrams < 15:
        chakrams += 1
        u.state['aph_chakrams'] = chakrams
        if chakrams == 15 and not u.state.get('aph_maxed'):
            u.state['aph_maxed'] = True
            u.ad *= (1.0 + [0.30, 0.30, 5.00][_idx(u)])
            u.attack_range = 10
    if chakrams > 0:
        ctx.hit(u, target, ctx.ad(u, 0) * chakrams, 'physical')


def _aphelios_cast(u, target, ctx):
    ctx.channel(u, 0.9)
    near3 = ctx.nearest(u.pos, ctx.enemies(u), 3)
    main = ctx.ad(u, 1) + ctx.ap(u, 2)
    split = ctx.ad(u, 3) + ctx.ap(u, 4)
    u.temp_as.append((0.75, round(ctx.now + 4.0, 6)))
    for e in near3:
        def _hit_main(c, hit_t, dmg=main):
            c.hit(u, hit_t, dmg, 'physical')
        ctx.fire_projectile(u, e, _hit_main, speed=9.0, intercept=True, vfx_kind='projectile')

    # Split into 16 directional bolts over 2 waves; frontline units intercept bolts along each ray
    def _split_wave(c):
        if u.hp <= 0:
            return
        all_e = c.enemies(u)
        if not all_e:
            return
        front_pool = c.nearest(u.pos, all_e, min(len(all_e), 5))
        for i in range(8):
            aim = all_e[i % len(all_e)]
            # Frontline units in the path can intercept split bolts
            hit_t = c.intercept(u.pos, aim, all_e) if (i % 3 != 0) else front_pool[i % len(front_pool)]
            c.hit(u, hit_t, split, 'physical')
        c.mark('confetti', u, front_pool[0])

    ctx.schedule(0.4, _split_wave)
    ctx.schedule(0.7, _split_wave)


def _mf_cast(u, target, ctx):
    ctx.channel(u, 1.2)
    base = ctx.ad(u, 0) + ctx.ap(u, 1)
    state = {'cur': target, 'mult': 1.0}
    for step in range(12):
        def _bounce(c, st=state):
            if u.hp <= 0:
                return
            enemies = c.enemies(u)
            if not enemies:
                return
            cur = st['cur'] if (st['cur'] and st['cur'].hp > 0) else c.nearest(u.pos, enemies, 1)[0]
            c.mark('projectile', u, cur, duration=0.25)
            c.hit(u, cur, base * st['mult'], 'physical')
            st['mult'] = max(0.20, st['mult'] * 0.70)
            others = [e for e in enemies if e is not cur]
            st['cur'] = c.nearest(cur.pos, others, 1)[0] if others else cur
        if step == 0:
            _bounce(ctx)
        else:
            ctx.schedule(round(step * 0.1, 2), _bounce)


def _taliyah_cast(u, target, ctx):
    every = int(ctx.raw(u, 1))
    if u.casts % every == 0:
        ctx.dash_open(u, target)
        cells = ctx.ray(u.pos, target.pos, 5)
        ctx.mark('line', u, target, cells=cells)
        base = ctx.ap(u, 2)
        pct = [0.03, 0.04, 0.50][_idx(u)]
        hit_any = False
        for e in ctx.enemies(u):
            if e.pos in set(cells):
                ctx.hit(u, e, base + e.max_hp * pct, stun=1.0)
                hit_any = True
        if not hit_any:
            ctx.hit(u, target, base + target.max_hp * pct, stun=1.0)
    else:
        ctx.mark('confetti', u, target)
        rock = ctx.ap(u, 0)
        for _ in range(3):
            ctx.hit(u, target, rock)


def _nidalee_cast(u, target, ctx):
    # Above 75% HP -> Cougar Form (Pounce Party); else Human Form (Dance of Life)
    if u.hp / max(1.0, u.max_hp) >= 0.75:
        pounces = int(ctx.raw(u, 0))
        base = ctx.ap(u, 1)
        step_inc = [0.40, 0.40, 0.75][_idx(u)]
        enemies = ctx.enemies(u)
        if not enemies:
            return
        for i in range(min(pounces, 12)):
            e = enemies[i % len(enemies)]
            ctx.teleport_near(u, e)
            ctx.mark('swing', u, e, radius=0)
            ctx.hit(u, e, base * (1.0 + step_inc * i))
        if pounces > 12:
            # 3-star 99 pounces: apply remaining bursts cleanly without infinite loop overhead
            ctx.hit(u, target, base * (pounces - 12))
    else:
        ctx.heal(u, ctx.ap(u, 2))
        ctx.mark('web', u, target)
        ctx.hit(u, target, ctx.ap(u, 3))
        tpos = target.pos
        flower = ctx.ap(u, 4)

        def _bloom(c):
            if u.hp <= 0:
                return
            c.mark('bomb', u, tpos, radius=1)
            for _ in range(3):
                for e in c.nearby(tpos, 1 - u.side, 1):
                    c.hit(u, e, flower)

        ctx.schedule(0.6, _bloom)


def _tf_cast(u, target, ctx):
    u.state['tf_cards'] = 5
    ctx.mark('shield', u)


def _tf_attack(u, target, ctx):
    if u.state.get('tf_cards', 0) <= 0:
        return False
    u.state['tf_cards'] -= 1
    ctx.mark('confetti', u, target)
    ctx.hit(u, target, ctx.ap(u, 1))
    others = [e for e in ctx.enemies(u) if e is not target]
    for e in ctx.nearest(target.pos, others, 2):
        ctx.hit(u, e, ctx.ap(u, 2))
    mana = 7 + 5 * u.items['DA_SpearOfShojin'] + 2 * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _vlad_start(u, ctx):
    u.omnivamp += [0.30, 0.30, 1.00][_idx(u)]


def _vlad_second(u, ctx):
    # Official passive: enemies afflicted with any debuff become Charmed!
    for e in ctx.enemies(u):
        if ctx.has_debuff(e):
            e.charmed_until = max(e.charmed_until, round(ctx.now + 3.0, 6))


def _vlad_cast(u, target, ctx):
    every = int(ctx.raw(u, 1))
    if u.casts % every == 0:
        # Chandelier drop on entire board after 0.5s windup, -10% per hex from center
        ctx.channel(u, 0.7)
        center = (ctx.best_cluster(ctx.enemies(u), 2) or target).pos
        base = ctx.ap(u, 2)
        ctx.mark('chandelier', u, center, radius=4, duration=1.0)

        def _drop_chandelier(c):
            if u.hp <= 0:
                return
            c.mark('chandelier', u, center, radius=4, duration=0.8)
            for e in c.enemies(u):
                d = distance(center, e.pos)
                mult = max(0.30, 1.0 - 0.10 * d)
                c.hit(u, e, base * mult, charm=3.0)

        ctx.schedule(0.4, _drop_chandelier)
    else:
        chosen = ctx.nearest(u.pos, ctx.enemies(u), 3)
        dmg = ctx.ap(u, 0)
        for e in chosen:
            ctx.mark('confetti', u, e)
            ctx.hit(u, e, dmg, charm=3.0)


def _teemo_infect(u, target, ctx):
    dps = ctx.ap(u, 0) / 15.0
    target.state['teemo_contagion'] = (u, dps, round(ctx.now + 15.0, 6))


def _teemo_after_attack(u, target, crit, ctx):
    _teemo_infect(u, target, ctx)


def _teemo_cast(u, target, ctx):
    ctx.mark('bomb', u, target, radius=3)
    base = ctx.ap(u, 2)
    for e in ctx.nearby(target.pos, 1 - u.side, 3):
        d = distance(target.pos, e.pos)
        mult = max(0.20, 1.0 - 0.20 * d)
        _teemo_infect(u, e, ctx)
        ctx.hit(u, e, base * mult)


def _teemo_second(u, ctx):
    for e in ctx.enemies(u):
        inf = e.state.get('teemo_contagion')
        if inf and inf[0] is u and inf[2] > ctx.now + EPS:
            ctx.hit(u, e, inf[1])


def _teemo_enemy_death(teemo, victim, ctx):
    inf = victim.state.get('teemo_contagion')
    if not inf or inf[0] is not teemo:
        return
    boom = ctx.ap(teemo, 1)
    vpos = victim.pos

    def _zombie(c):
        if teemo.hp <= 0:
            return
        avail = c.enemies(teemo)
        if not avail:
            return
        uninfected = [e for e in avail if not e.state.get('teemo_contagion')]
        dest = c.nearest(vpos, uninfected or avail, 1)[0]
        c.mark('bomb', vpos, dest, radius=1)
        for e in c.nearby(dest.pos, 1 - teemo.side, 1):
            _teemo_infect(teemo, e, c)
            c.hit(teemo, e, boom)

    ctx.schedule(0.3, _zombie)


def _leesin_cast(u, target, ctx):
    combo_len = int(ctx.raw(u, 0)) + (u.casts - 1)
    combo_len = min(combo_len, 9) if u.star < 3 else 12
    ctx.channel(u, min(2.4, combo_len * 0.25))
    steps = ['dragon', 'tempest', 'heaven']
    for i in range(combo_len):
        move = steps[i % 3]

        def _step(c, mv=move):
            if u.hp <= 0:
                return
            enemies = c.enemies(u)
            if not enemies:
                return
            t = target if target.hp > 0 else c.nearest(u.pos, enemies, 1)[0]
            if mv == 'dragon':
                dmg = c.ad(u, 1) + c.ap(u, 2)
                c.mark('swing', u, t, radius=2)
                c.hit(u, t, dmg, 'physical')
                for e in c.nearby(t.pos, 1 - u.side, 2):
                    if e is not t:
                        c.hit(u, e, dmg * 0.40, 'physical')
            elif mv == 'tempest':
                dmg = c.ad(u, 3) + c.ap(u, 4)
                stun = c.raw(u, 5)
                c.mark('swing', u, t, radius=1)
                c.hit(u, t, dmg, 'physical', stun=stun)
                for e in c.nearby(t.pos, 1 - u.side, 1):
                    if e is not t:
                        c.hit(u, e, dmg * 0.50, 'physical')
            else:
                dmg = c.ad(u, 6) + c.ap(u, 7)
                c.mark('blast', u, t)
                if t.state.get('leesin_marked'):
                    c.hit(u, t, dmg, 'physical')
                    c.hit(u, t, dmg * 4.0, 'true')
                else:
                    t.state['leesin_marked'] = True
                    c.hit(u, t, dmg, 'physical')

        if i == 0:
            _step(ctx)
        else:
            ctx.schedule(round(i * 0.25, 2), _step)


def _gwen_after_attack(u, target, crit, ctx):
    ctx.hit(u, target, ctx.ap(u, 0))
    cells = ctx.cone(u.pos, target.pos, 2)
    sec = ctx.ap(u, 1)
    for e in ctx.enemies(u):
        if e is not target and e.pos in set(cells):
            ctx.hit(u, e, sec)


def _gwen_cast(u, target, ctx):
    flat = ctx.ap(u, 2)
    split = ctx.ap(u, 3)
    refund = ctx.raw(u, 4)

    def _snip(c):
        if u.hp <= 0:
            return
        avail = c.enemies(u)
        if not avail:
            return
        t = target if target.hp > 0 else c.nearest(u.pos, avail, 1)[0]
        cells = c.ray(u.pos, t.pos, 3)
        c.mark('line', u, t, cells=cells)
        victims = [e for e in avail if e.pos in set(cells)]
        if t not in victims:
            victims.append(t)
        share = split / len(victims)
        for e in victims:
            c.hit(u, e, flat + share)
        if len(victims) <= 1:
            c.gain_mana(u, refund, ignore_lock=True)

    ctx.schedule(0.4, _snip)


def _zeri_cast(u, target, ctx):
    ctx.channel(u, 1.2)
    per = ctx.ad(u, 0) + ctx.ap(u, 1)
    for shot in range(6):
        def _laser(c, idx=shot):
            if u.hp <= 0:
                return
            enemies = c.enemies(u)
            if not enemies:
                return
            t = target if target.hp > 0 else c.nearest(u.pos, enemies, 1)[0]
            if idx % 2 == 0:
                c.dash_open(u, t)
            hit_t = c.intercept(u.pos, t, enemies)
            c.mark('projectile', u, hit_t, duration=0.3)
            c.hit(u, hit_t, per, 'physical', ignore_armor=0.40)

        if shot == 0:
            _laser(ctx)
        else:
            ctx.schedule(round(shot * 0.2, 2), _laser)


def _pyke_thresh(u):
    return 0.08 + [0.02, 0.02, 0.85][_idx(u)] * (u.ap / 100.0)


def _pyke_strike(u, victim, ctx):
    thresh = _pyke_thresh(u)
    ctx.mark('swing', u, victim, radius=1)
    if victim.hp <= victim.max_hp * thresh:
        ctx.hit(u, victim, victim.max_hp * 2.0, 'true')
    else:
        ctx.hit(u, victim, ctx.ad(u, 0), 'physical')
    sec = ctx.ad(u, 1)
    for e in ctx.nearby(victim.pos, 1 - u.side, 1):
        if e is not victim:
            if e.hp <= e.max_hp * thresh:
                ctx.hit(u, e, e.max_hp * 2.0, 'true')
            else:
                ctx.hit(u, e, sec, 'physical')


def _pyke_cast(u, target, ctx):
    _pyke_strike(u, target, ctx)


def _pyke_second(u, ctx):
    # Passive: execute any enemy below threshold immediately
    thresh = _pyke_thresh(u)
    for e in ctx.enemies(u):
        if 0 < e.hp <= e.max_hp * thresh:
            _pyke_strike(u, e, ctx)
            break


def _rell_mount(u, ctx):
    if u.state.get('rell_mounted'):
        return
    u.state['rell_mounted'] = True
    u.max_mana = max(20.0, u.max_mana - 40.0)
    ctx.heal(u, u.max_hp)
    ctx.mark('aura', u, radius=1)


def _rell_damage_taken(target, source, amount, kind, ctx):
    if not target.state.get('rell_mounted') and (target.hp - amount) <= target.max_hp * 0.50:
        _rell_mount(target, ctx)
    return amount


def _rell_after_attack(u, target, crit, ctx):
    if not u.state.get('rell_mounted'):
        return
    cnt = u.state.get('rell_hits', 0) + 1
    u.state['rell_hits'] = cnt
    if cnt % 3 == 0:
        pct = [0.70, 1.05, 5.00][_idx(u)]
        dmg = (u.armor + u.mr) * pct * (u.ap / 100.0)
        cells = ctx.ray(u.pos, target.pos, 3)
        ctx.mark('line', u, target, cells=cells)
        for e in ctx.enemies(u):
            if e.pos in set(cells) or e is target:
                ctx.hit(u, e, dmg)


def _rell_cast(u, target, ctx):
    if u.state.get('rell_mounted'):
        # Kim Ma Chien: dive cluster, armor+mr magic dmg
        center = ctx.best_cluster(ctx.enemies(u), 2) or target
        ctx.teleport_near(u, center)
        ctx.mark('bomb', u, center, radius=2)
        c_dmg = (u.armor * ctx.raw(u, 3) + u.mr * ctx.raw(u, 4)) * (u.ap / 100.0)
        ctx.hit(u, center, c_dmg)
        victims = ctx.nearby(center.pos, 1 - u.side, 2)
        if victims:
            s_dmg = (u.armor * ctx.raw(u, 5) + u.mr * ctx.raw(u, 6)) * (u.ap / 100.0) / len(victims)
            for e in victims:
                ctx.hit(u, e, s_dmg)
    else:
        # Phao Nhip Dieu: 4s shield + 3 speakers pulsing 1/s
        ctx.shield(u, ctx.ap(u, 0), 4.0, u)
        u.state['rell_speakers_until'] = round(ctx.now + 4.0, 6)
        ctx.mark('aura', u, radius=2)


def _rell_second(u, ctx):
    if ctx.now + EPS < u.state.get('rell_speakers_until', 0.0):
        dmg = (u.armor * ctx.raw(u, 1) + u.mr * ctx.raw(u, 2)) * (u.ap / 100.0)
        ctx.mark('pulse', u, radius=2)
        for e in ctx.nearby(u.pos, 1 - u.side, 2):
            ctx.hit(u, e, dmg)


def _morde_cast(u, target, ctx):
    u.temp_dr.append((0.40, round(ctx.now + 2.0, 6)))
    cells = ctx.cone(u.pos, target.pos, 3)
    ctx.mark('cone', u, target, cells=cells)
    claw = ctx.ap(u, 0)
    near4 = {e.id for e in ctx.nearest(u.pos, ctx.enemies(u), 4)}
    for e in ctx.enemies(u):
        if e.pos in set(cells) or e.id in near4:
            mult = 1.25 if e.id in near4 else 1.0
            ctx.hit(u, e, claw * mult)
            if e.id in near4:
                ctx.pull_toward(e, u.pos)
    if not u.state.get('morde_empowered'):
        u.state['morde_empowered'] = True
        u.omnivamp += 0.20
        u.attack_range += 1


def _morde_attack(u, target, ctx):
    if not u.state.get('morde_empowered'):
        return False
    ctx.mark('swing', u, target, radius=2)
    ctx.hit(u, target, ctx.ap(u, 1))
    splash = ctx.ap(u, 2)
    for e in ctx.nearby(target.pos, 1 - u.side, 2):
        if e is not target:
            ctx.hit(u, e, splash)
    mana = 5 + 5 * u.items['DA_SpearOfShojin'] + 2 * u.items['DA_NashorsTooth']
    ctx.gain_mana(u, mana)
    return True


def _mundo_check(u, ctx):
    if not u.state.get('mundo_frenzy') and u.max_hp >= 3000.0:
        u.state['mundo_frenzy'] = True
        pct = [0.25, 0.25, 3.00][_idx(u)]
        ctx.add_max_hp(u, u.max_hp * pct)


def _mundo_start(u, ctx):
    _mundo_check(u, ctx)


def _mundo_after_attack(u, target, crit, ctx):
    _mundo_check(u, ctx)
    if u.state.get('mundo_frenzy'):
        ctx.hit(u, target, ctx.hp(u, 0) + ctx.ap(u, 1))


def _mundo_cast(u, target, ctx):
    _mundo_check(u, ctx)
    dur = ctx.raw(u, 2)
    u.state['mundo_until'] = round(ctx.now + dur, 6)
    u.state['mundo_heal_ps'] = (ctx.hp(u, 3) + ctx.ap(u, 4)) / max(1.0, dur)
    ctx.mark('aura', u, radius=int(ctx.raw(u, 5)))


def _mundo_second(u, ctx):
    if ctx.now + EPS < u.state.get('mundo_until', 0.0):
        rad = int(ctx.raw(u, 5))
        ctx.heal(u, u.state.get('mundo_heal_ps', 0.0))
        ctx.mark('pulse', u, radius=rad)
        dmg = ctx.hp(u, 6) + ctx.ap(u, 7)
        for e in ctx.nearby(u.pos, 1 - u.side, rad):
            ctx.hit(u, e, dmg)


def _vi_cast(u, target, ctx):
    ctx.shield(u, ctx.ap(u, 0), 2.0, u)
    ally_cnt = int(ctx.raw(u, 1))
    ally_sh = ctx.ap(u, 2)
    for ally in ctx.nearest(u.pos, ctx.allies(u, include_self=False), ally_cnt):
        ctx.shield(ally, ally_sh, 2.0, u)
    total_slams = int(ctx.raw(u, 3))
    slams = min(total_slams, 10)
    ctx.channel(u, min(2.0, slams * 0.2))
    main = ctx.ad(u, 4)
    splash = ctx.ad(u, 5)
    for i in range(slams):
        def _slam(c, last=(i == slams - 1)):
            if u.hp <= 0:
                return
            enemies = c.enemies(u)
            if not enemies:
                return
            t = target if target.hp > 0 else c.nearest(u.pos, enemies, 1)[0]
            c.mark('swing', u, t, radius=2)
            mult = (1 + max(0, total_slams - slams)) if last else 1
            c.hit(u, t, main * mult, 'physical')
            for e in c.nearby(t.pos, 1 - u.side, 2):
                if e is not t:
                    c.hit(u, e, splash, 'physical')

        if i == 0:
            _slam(ctx)
        else:
            ctx.schedule(round(i * 0.2, 2), _slam)


def _janna_cast(u, target, ctx):
    dmg = ctx.ap(u, 0)
    for e in ctx.nearest(u.pos, ctx.enemies(u), 3):
        ctx.mark('confetti', u, e)
        ctx.hit(u, e, dmg)
    need = int(ctx.raw(u, 1))
    if u.casts >= need and not u.state.get('janna_storm'):
        u.state['janna_storm'] = True
        u.state['janna_storm_until'] = round(ctx.now + 45.0, 6)
        ctx.mark('aura', u, radius=5)


def _janna_second(u, ctx):
    if u.state.get('janna_storm') and ctx.now + EPS < u.state.get('janna_storm_until', 0.0):
        dps = ctx.ap(u, 2) / 45.0
        for e in ctx.enemies(u):
            ctx.hit(u, e, dps)


def _akali_kda_cast(u, target, ctx):
    enemies = ctx.enemies(u)
    unpainted = [e for e in enemies if not e.state.get('akali_painted')]
    aim = ctx.farthest(u, unpainted or enemies) or target
    cells = ctx.line(u.pos, aim.pos)[1:]
    ctx.mark('line', u, aim, cells=cells)
    dmg = ctx.ad(u, 0) + ctx.ap(u, 1)
    painted_cells = u.state.setdefault('painted_cells', set())
    for cell in cells:
        painted_cells.add(cell)
    for e in enemies:
        if e.pos in set(cells) or e is aim:
            e.state['akali_painted'] = True
            e.vulnerable_until = max(e.vulnerable_until, round(ctx.now + 6.0, 6))
            ctx.hit(u, e, dmg, 'physical')
    ctx.teleport_near(u, aim)
    if u.casts % 3 == 0:
        ignite = ctx.ad(u, 2) + ctx.ap(u, 3)
        ctx.mark('bomb', u, aim, radius=2)
        for e in enemies:
            if e.state.get('akali_painted') or e.pos in painted_cells:
                ctx.hit(u, e, ignite, 'physical')


def _akali_td_cast(u, target, ctx):
    u.temp_dr.append((0.25, round(ctx.now + 1.0, 6)))
    u.untargetable_until = max(u.untargetable_until, round(ctx.now + 0.6, 6))
    main = ctx.ap(u, 1) * (1.5 if target.role == 'tank' else 1.0)
    ctx.mark('blast', u, target)
    ctx.hit(u, target, main)
    ctx.teleport_near(u, target, backline_bias=True)
    rad = int(ctx.raw(u, 3))
    victims = ctx.nearby(target.pos, 1 - u.side, rad)
    if victims:
        share = ctx.ap(u, 2) / len(victims)
        ctx.mark('bomb', u, target, radius=rad)
        for e in victims:
            ctx.hit(u, e, share)


# =========================== COST 7 (4) ===========================

def _smeech_start(u, ctx):
    u.mana = 0.0
    u.start_mana = 0.0
    u.mana_regen = 0.0
    u.state['smeech_beats'] = 0


def _smeech_after_attack(u, target, crit, ctx):
    lo = int(ctx.raw(u, 0))
    hi = int(ctx.raw(u, 1))
    u.state['smeech_beats'] = u.state.get('smeech_beats', 0) + ctx.rng.randint(lo, hi)


def _smeech_second(u, ctx):
    u.mana = min(u.max_mana, u.mana + 1.0)
    if u.mana + EPS >= u.max_mana:
        u.mana = 0.0
        u.casts += 1
        enemies = ctx.enemies(u)
        if not enemies:
            return
        t = u.target if u.target in enemies else ctx.nearest(u.pos, enemies, 1)[0]
        ctx.shield(u, ctx.ap(u, 3), ctx.raw(u, 2), u)
        ctx.mark('swing', u, u, radius=2)
        aoe = ctx.ad(u, 4)
        for e in ctx.nearby(u.pos, 1 - u.side, 2):
            ctx.hit(u, e, aoe, 'physical')
        beats = u.state.get('smeech_beats', 0)
        u.state['smeech_beats'] = 0
        per = ctx.ad(u, 5) + ctx.ad(u, 6) * beats
        for _ in range(4):
            ctx.hit(u, t, per, 'physical')


def _sona_start(u, ctx):
    u.unstoppable = True
    # Convert bonus AD% and AS% into AP
    bonus_ap = (u.item_as_pct * 100.0) + max(0.0, u.ad)
    u.ap += bonus_ap
    u.state['sona_ticks'] = 0


def _sona_attack(u, target, ctx):
    # Sona cannot basic attack
    return True


def _sona_second(u, ctx):
    t = u.state.get('sona_ticks', 0) + 1
    u.state['sona_ticks'] = t
    if t % 3 == 0:
        mana_per_atk = 1.0 + 5.0 * u.items['DA_SpearOfShojin'] + 2.0 * u.items['DA_NashorsTooth']
        ctx.gain_mana(u, ctx.raw(u, 0) + mana_per_atk, ignore_lock=True)
        e_cnt = int(ctx.raw(u, 1))
        dmg = ctx.ap(u, 2)
        for e in ctx.nearest(u.pos, ctx.enemies(u), e_cnt):
            ctx.mark('confetti', u, e)
            ctx.hit(u, e, dmg)
        a_cnt = int(ctx.raw(u, 3))
        sh_dur = ctx.raw(u, 4)
        sh_val = ctx.ap(u, 5)
        for a in ctx.nearest(u.pos, ctx.allies(u, include_self=True), a_cnt):
            ctx.shield(a, sh_val, sh_dur, u)


def _sona_cast(u, target, ctx):
    ctx.channel(u, 0.8)
    stun = ctx.raw(u, 7)
    sh_dur = ctx.raw(u, 8)
    dmg_pool = ctx.ap(u, 6)
    sh_pool = ctx.ap(u, 9)
    ctx.mark('sona_wave', u, u, radius=6, duration=0.9)

    def _wave_hit(c):
        if u.hp <= 0:
            return
        enemies = c.enemies(u)
        if enemies:
            share = dmg_pool / len(enemies)
            for e in enemies:
                c.hit(u, e, share, stun=stun)
        allies = c.allies(u, include_self=True)
        if allies:
            sh_share = sh_pool / len(allies)
            for a in allies:
                c.shield(a, sh_share, sh_dur, u)

    ctx.schedule(0.3, _wave_hit)


def _rakan_cast(u, target, ctx):
    center = ctx.best_cluster(ctx.enemies(u), 2) or target
    ctx.teleport_near(u, center)
    ctx.mark('bomb', u, center, radius=2)
    feathers = int(ctx.raw(u, 0))
    per = ctx.ap(u, 1)
    victims = ctx.nearby(center.pos, 1 - u.side, 2) or [center]
    for e in victims:
        ctx.hit(u, e, 0.0, stun=1.0)
    for i in range(feathers):
        ctx.hit(u, victims[i % len(victims)], per)


def _baron_start(u, ctx):
    u.unstoppable = True


def _baron_cast(u, target, ctx):
    enemies = ctx.enemies(u)
    if not enemies:
        return
    ctx.mark('aura', u, radius=5)
    phys = ctx.ad(u, 0) / len(enemies)
    mag = ctx.ap(u, 1) / len(enemies)
    for e in enemies:
        ctx.hit(u, e, phys, 'physical', stun=1.0)
        ctx.hit(u, e, mag, 'magic')
    # 9 ensemble minions (8-man orchestra + Riff Herald) each attack 4 times (36 hits over 2s)
    minion_hit = ctx.ad(u, 2)
    for wave in range(4):
        def _orchestra(c):
            if u.hp <= 0:
                return
            avail = c.enemies(u)
            if not avail:
                return
            for i in range(9):
                c.hit(u, avail[i % len(avail)], minion_hit, 'physical')
        ctx.schedule(0.4 * (wave + 1), _orchestra)


HANDLERS = {
    'DA_Nunu19': {'on_start': _nunu_start, 'on_second': _nunu_second, 'on_cast': _nunu_cast},
    'DA_Aphelios19': {'after_attack': _aphelios_after_attack, 'on_cast': _aphelios_cast},
    'DA_MissFortune19': {'on_cast': _mf_cast},
    'DA_Taliyah19': {'on_cast': _taliyah_cast},
    'DA_Nidalee19': {'on_cast': _nidalee_cast},
    'DA_TwistedFate19': {'on_cast': _tf_cast, 'on_attack': _tf_attack},
    'DA_Vladimir19': {'on_start': _vlad_start, 'on_second': _vlad_second, 'on_cast': _vlad_cast},
    'DA_Teemo19': {'after_attack': _teemo_after_attack, 'on_cast': _teemo_cast, 'on_second': _teemo_second, 'on_enemy_death': _teemo_enemy_death},
    'DA_LeeSin19': {'on_cast': _leesin_cast},
    'DA_Gwen19': {'after_attack': _gwen_after_attack, 'on_cast': _gwen_cast},
    'DA_Zeri19': {'on_cast': _zeri_cast},
    'DA_Pyke19': {'on_cast': _pyke_cast, 'on_second': _pyke_second},
    'DA_Rell19': {'on_damage_taken': _rell_damage_taken, 'after_attack': _rell_after_attack, 'on_cast': _rell_cast, 'on_second': _rell_second},
    'DA_Mordekaiser19': {'on_cast': _morde_cast, 'on_attack': _morde_attack},
    'DA_DrMundo19': {'on_start': _mundo_start, 'after_attack': _mundo_after_attack, 'on_cast': _mundo_cast, 'on_second': _mundo_second},
    'DA_Vi19': {'on_cast': _vi_cast},
    'DA_Janna19': {'on_cast': _janna_cast, 'on_second': _janna_second},
    'DA_AkaliKDA19': {'on_cast': _akali_kda_cast},
    'DA_Akali_TrueDamage19': {'on_cast': _akali_td_cast},
    'DA_Smeech19': {'on_start': _smeech_start, 'after_attack': _smeech_after_attack, 'on_second': _smeech_second},
    'DA_Sona19': {'on_start': _sona_start, 'on_attack': _sona_attack, 'on_second': _sona_second, 'on_cast': _sona_cast},
    'DA_Rakan19': {'on_cast': _rakan_cast},
    'DA_BaronNashor19': {'on_start': _baron_start, 'on_cast': _baron_cast},
}
