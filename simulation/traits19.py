"""Executable S19 trait & emblem combat engine (49 traits + 22 emblems)."""
from collections import Counter
from simulation.season19 import EPS, distance

# Band traits Sona (Producer) can adopt from her team
_BAND_TRAITS = {
    'DA_Heartsteel19', 'DA_KDA19', 'DA_Pentakill19', 'DA_TrueDamage19',
    'DA_OceanSong19', 'DA_IonicSpark19', 'DA_Virtuosos19', 'DA_GlitterBomb19',
    'DA_DemonVision19', 'DA_Heavenscale19', 'DA_Illbeats19', 'DA_Jazz19',
    'DA_EDM19', 'DA_RnB19',
}

# Concise Vietnamese combat-stat summary per breakpoint for every S19 trait (matches engine values)
TRAIT_TIER_SUMMARIES = {
    'DA_Arcanist19': {
        2: 'Đội +12 SMPT · Pháp Sư +25 SMPT',
        4: 'Đội +18 SMPT · Pháp Sư +50 SMPT',
        6: 'Đội +30 SMPT · Pháp Sư +75 SMPT',
    },
    'DA_Frontman19': {
        2: 'Đội +100 Máu · Hát Chính +15%→25% Máu',
        4: 'Đội +100 Máu · Hát Chính +22%→40% Máu',
        6: 'Đội +100 Máu · Hát Chính +35%→60% Máu',
    },
    'DA_Bodyguard19': {
        2: 'Đội +15 Giáp/KP · Vệ Sĩ +22 Giáp/KP',
        4: 'Đội +15 Giáp/KP · Vệ Sĩ +55 Giáp/KP',
        6: 'Đội +15 Giáp/KP · Vệ Sĩ +105 Giáp/KP',
    },
    'DA_Juggernaut19': {
        2: 'Dũng Sĩ +18%→25% Chống chịu theo Máu mất',
        4: 'Dũng Sĩ +28%→35% Chống chịu theo Máu mất',
        6: 'Dũng Sĩ +35%→48% Chống chịu theo Máu mất',
    },
    'DA_Mosher19': {
        2: 'Đồ Tể +20%→40% TĐĐ & 8%→16% Hút máu',
        4: 'Đồ Tể +35%→70% TĐĐ & 10%→20% Hút máu',
        6: 'Đồ Tể +55%→110% TĐĐ & 12%→24% Hút máu',
    },
    'DA_Swiftstriker19': {
        2: 'Đội +10% TĐĐ · Tốc Kích +5% TĐĐ/2s (tối đa 5)',
        3: 'Đội +10% TĐĐ · Tốc Kích +8% TĐĐ/2s (tối đa 5)',
        4: 'Đội +10% TĐĐ · Tốc Kích +15% TĐĐ/2s (tối đa 5)',
        5: 'Đội +10% TĐĐ · Tốc Kích +22% TĐĐ/2s (tối đa 5)',
    },
    'DA_Prodigy19': {
        2: 'Đội +1 Hồi Mana · Phi Thường +2 Hồi Mana',
        3: 'Đội +1 Hồi Mana · Phi Thường +3 Hồi Mana',
        4: 'Đội +1 Hồi Mana · Phi Thường +5 Hồi Mana',
        5: 'Đội +1 Hồi Mana · Phi Thường +6 Hồi Mana & hồi 10% ST chiêu',
    },
    'DA_Renegade19': {
        2: 'Chuẩn Xác · +15% Chí mạng, +12% ST Chí mạng',
        3: 'Chuẩn Xác · +20% Chí mạng, +16% ST Chí mạng',
        4: 'Chuẩn Xác · +25% Chí mạng, +20% ST Chí mạng',
        5: 'Chuẩn Xác · +35% CM, +22% ST CM, +10% Chống chịu',
    },
    'DA_Choreographer19': {
        2: '2 hàng đầu +150 Khiên · 2 hàng sau +6% KĐST (Biên Đạo x2)',
        3: '2 hàng đầu +225 Khiên · 2 hàng sau +10% KĐST (Biên Đạo x2)',
        4: '2 hàng đầu +375 Khiên · 2 hàng sau +15% KĐST (Biên Đạo x2)',
        5: '2 hàng đầu +550 Khiên · 2 hàng sau +20% KĐST (Biên Đạo x2)',
    },
    'DA_Hitmaker19': {
        2: 'Hitmaker +12% SMCK · 1 tướng nhiều đồ nhất +20% SMCK',
        4: 'Hitmaker +12% SMCK · 2 tướng nhiều đồ nhất +40% SMCK',
    },
    'DA_Trickshot19': {
        2: 'Đòn đánh & chiêu nảy 1 lần (22% ST)',
        3: 'Đòn đánh & chiêu nảy 1 lần (33% ST)',
        4: 'Đòn đánh & chiêu nảy 2 lần (33% ST)',
    },
    'DA_Encore19': {
        2: 'Tái phát đạn kỹ năng (25% hiệu quả)',
        4: 'Tái phát đạn kỹ năng (50% hiệu quả)',
    },
    'DA_Collab19': {
        3: 'Mỗi 8 đòn gây/nhận: +12% SMCK & +12 SMPT',
        5: 'Mỗi 8 đòn gây/nhận: +22% SMCK & +22 SMPT',
    },
    'DA_Manager19': {
        2: 'Ô Tiêu Điểm: +6% KĐST đầu trận & mỗi 5s',
        3: 'Ô Tiêu Điểm: +6% KĐST & +8 Mana đầu trận & mỗi 5s',
        4: 'Ô Tiêu Điểm: +6% KĐST & +8 Mana mỗi 5s (cường hóa mạnh)',
    },
    'DA_Heartsteel19': {
        1: 'Cộng chỉ số thành viên (Sett +75 Máu, Kayn +7% SMCK, Ez +10% CM...)',
        3: 'Chỉ số thành viên + 1 Bias Heartsteel nâng cấp',
        5: 'Chỉ số thành viên + 2 Bias Heartsteel nâng cấp',
        7: 'Tướng Heartsteel nhận +120% hiệu ứng + 2 Bias nâng cấp',
    },
    'DA_KDA19': {
        3: 'Tướng K/DA -10% Mana tối đa',
        5: '-10% Mana · Lá chắn 12% Máu (đầu trận & giây 8)',
        7: '-10% Mana · Khiên 12% Máu · +45% TĐĐ (8s)',
        10: 'Hiệu ứng các bài hát K/DA tăng +25%',
        13: 'Tăng +25% · Làm choáng toàn bộ địch 1s (đầu trận & 8s)',
        15: 'Tăng +25% · Đốt 12.5% Máu toàn địch trong 8s',
        21: 'K/DA Kim Cương: Toàn bộ thành viên K/DA thăng lên 4★ + toàn bộ bài hát (+25%)',
    },
    'DA_Pentakill19': {
        3: '+15% SMCK/SMPT · Hành quyết 2 địch <10% Máu + nổ 140 ST',
        5: '+30% SMCK/SMPT · Hành quyết 3 địch <10% Máu + nổ 140 ST',
        7: '+35% SMCK/SMPT · Hành quyết 4 địch <10% Máu + nổ 260 ST',
    },
    'DA_TrueDamage19': {
        3: 'Gây thêm +18% Sát Thương Chuẩn',
        5: 'Gây thêm +30% Sát Thương Chuẩn (mốc 7: +67%)',
    },
    'DA_OceanSong19': {
        3: 'Beach Pop +25% TĐĐ · Mỗi 3s: Đội hồi 2% Máu, BP +5 Mana',
        5: 'Beach Pop +45% TĐĐ · Mỗi 3s: Đội hồi 2% Máu, BP +9 Mana',
        7: '+45% TĐĐ · Mỗi 10s: BP hồi 20% Máu & +30 Mana',
    },
    'DA_IonicSpark19': {
        3: '+100 Máu · Mỗi 4s: hồi 2% Máu & +7% TĐĐ',
        5: '+225 Máu · Mỗi 4s: hồi 2% Máu, +7% TĐĐ, +11% SMCK/SMPT',
        7: '+400 Máu · Mỗi 4s: hồi 2% Máu, +7% TĐĐ, +11% SMCK/SMPT',
        10: '+600 Máu · Mỗi 4s: giật 8% Máu toàn bộ địch + quà người hâm mộ',
    },
    'DA_GlitterBomb19': {
        2: 'Hyperpop +100 Máu & +10% Tốc đánh',
        3: 'Hyperpop +150 Máu & +15% Tốc đánh',
        4: 'Hyperpop +200 Máu & +20% Tốc đánh',
        5: 'Hyperpop +350 Máu & +33% Tốc đánh',
    },
    'DA_Virtuosos19': {
        2: '+8% KĐST · Địch Mê Hoặc gây -10% ST (+1% KĐST/6s)',
        4: '+20% KĐST · Địch Mê Hoặc chết hồi 10% Máu Cổ Điển',
        6: '+35% KĐST · Hồi 10% Máu & cộng dồn KĐST từ Mê Hoặc',
    },
    'DA_DemonVision19': {
        3: 'Thần Tượng Hỏa Ngục bắn cầu lửa mỗi 3s theo tổng sao Rock',
        4: 'Cầu lửa mỗi 3s · Tướng Rock hồi máu 10% sát thương gây ra',
        5: 'Bắn tia lửa xuyên mục tiêu (+40% ST) & hồi máu 10%',
        7: 'Bắn tia lửa & xả thêm 18% tổng sát thương Rock mỗi 3s',
    },
    'DA_Heavenscale19': {
        2: '+2% SMCK/SMPT & +2 Giáp/KP mỗi cấp đội hình',
        3: '+2% Máu/SMCK/SMPT & +2 Giáp/KP mỗi cấp đội hình',
        4: '+2.5% Máu/SMCK/SMPT & +2.5 Giáp/KP mỗi cấp đội hình',
    },
    'DA_Illbeats19': {
        2: 'Illbeats +120 Máu, +10% SMCK/SMPT/TĐĐ, +10 Giáp/KP (Đội 50%)',
        3: 'Illbeats +180 Máu, +15% SMCK/SMPT/TĐĐ, +15 Giáp/KP (Đội 50%)',
        4: 'Illbeats +356 Máu, +30% SMCK/SMPT/TĐĐ, +30 Giáp/KP (Đội 50%)',
    },
    'DA_Jazz19': {
        2: 'Đội +1.5% Máu & +1% KĐST mỗi tộc/hệ kích hoạt',
        3: 'Đội +2.5% Máu & +1.5% KĐST mỗi tộc/hệ kích hoạt',
        4: 'Đội +3% Máu & +2% KĐST mỗi tộc/hệ kích hoạt',
    },
    'DA_EDM19': {
        2: 'Jax bắn thêm tia năng lượng · Vi đánh thêm đòn hút 15% Máu',
    },
    'DA_RnB19': {
        1: 'Cả đội giảm 6% sát thương nhận từ kỹ năng',
        2: 'Giảm 6% ST chiêu · Mel chuyển 70% ST sang Rell, Rell hồi 25% ST Mel',
    },
    # Unique traits
    'DA_MissFortune19_UniqueTrait': {1: 'Miss Fortune nhận thưởng 8-Bit (tăng sát thương theo điểm số)'},
    'DA_Rakan19_UniqueTrait': {1: '2 bản sao Boy Band tấn công cùng Rakan (+60% / 3★ +90% ST)'},
    'DA_Nunu19_UniqueTrait': {1: 'Đội hồi 0.8% Máu/s · Sau 6 lần tung chiêu cả đội +125% TĐĐ'},
    'DA_Gwen19_UniqueTrait': {1: '12s đầu không thể bị chọn làm mục tiêu · Đồng minh kề +10% Chống chịu'},
    'DA_Amumu19_UniqueTrait': {1: 'Đứng 1 mình không kề đồng minh: +25/40/55 Giáp & Kháng phép'},
    'DA_Akali_TrueDamage19_UniqueTrait': {1: 'Akali chuyển đổi linh hoạt giữa K/DA & True Damage'},
    'DA_Zeri19_UniqueTrait': {1: 'Đánh cắp 8% SMCK ở đòn đầu tiên lên mỗi kẻ địch'},
    'DA_DrMundo19_UniqueTrait': {1: 'Nghệ sĩ mạnh nhất +5% KĐST · Mỗi mạng hạ gục cho Mundo +25 Máu'},
    'DA_Seraphine19_IndieTrait': {1: 'Seraphine Indie nhận kỹ năng & chỉ số dạng độc lập'},
    'DA_Teemo19_UniqueTrait': {1: 'Teemo Khuấy Động tung nấm gây sát thương phép diện rộng'},
    'DA_Nidalee19_UniqueTrait': {1: 'Dưới 50% Máu: Nhảy lùi tránh xa kẻ địch'},
    'DA_Sona19_UniqueTrait': {1: 'Tự động gia nhập Ban Nhạc có nhiều thành viên nhất trên bàn'},
    'DA_Malzahar19_UniqueTrait': {1: 'Malzahar Nhạc Sĩ khuếch đại sát thương phép theo mục tiêu'},
    'DA_Rell19_UniqueTrait': {1: 'Rell Phối Nhịp gia tăng chống chịu và liên kết R&B'},
    'DA_BaronNashor19_UniqueTrait': {1: 'Sau chiêu đầu: đánh cắp 5%/30%/30% SMCK, SMPT, TĐĐ, Chí mạng toàn địch'},
    'DA_Seraphine19_SuperstarTrait': {1: 'Seraphine Siêu Sao nhận kỹ năng hỗ trợ & sát thương diện rộng'},
    'DA_Garen19_UniqueTrait': {1: 'Ở 35% Máu: Nhận lá chắn 6s bằng 50% tổng hồi máu & khiên đã nhận'},
    'DA_TwistedFate19_UniqueTrait': {1: 'TF và đồng minh gần nhất +15% TĐĐ, đòn đánh gây Thiêu đốt & Vết thương'},
    'DA_Seraphine19_RisingStarTrait': {1: 'Seraphine Tân Binh nhận kỹ năng dạng khởi đầu'},
    'DA_Janna19_UniqueTrait': {1: 'Đầu trận: Thổi lốc xuyên tuyến làm choáng địch 1.25/1.75/99s'},
    'DA_Alistar19_UniqueTrait': {1: 'Nếu có >450 Máu cộng thêm: nhận +15% Chống chịu'},
}


def trait_effect_summary(api, active_bp, thresholds=None):
    tiers = TRAIT_TIER_SUMMARIES.get(api, {})
    if active_bp and active_bp in tiers:
        return tiers[active_bp]
    if active_bp:
        best = max((t for t in tiers if t <= active_bp), default=None)
        if best is not None:
            return tiers[best]
    if thresholds:
        nxt = thresholds[0]
        if nxt in tiers:
            return f'Mốc {nxt}: {tiers[nxt]}'
    return ''


def _active_bp(count, thresholds):
    act = 0
    for t in sorted(thresholds):
        if count >= t:
            act = t
    return act


def compute_traits(engine, units):
    """Compute trait counts, active breakpoints, and per-unit trait sets per side."""
    cn_to_api = {meta['name']: api for api, meta in engine.rules.get('traits', {}).items()}
    result = {}
    for side in (0, 1):
        side_units = [u for u in units if u.side == side]
        unit_traits = {}
        for u in side_units:
            ts = set()
            for cn in engine.units[u.api].get('traits', []):
                api = cn_to_api.get(cn)
                if api:
                    ts.add(api)
            for item_api in u.items:
                et = engine.rules['items'].get(item_api, {}).get('emblem_trait')
                if et:
                    ts.add(et)
            unit_traits[u.id] = ts

        # Sona (Producer): adopts the highest-count band trait on her team
        for u in side_units:
            if u.api == 'DA_Sona19':
                band_counts = Counter()
                for other in side_units:
                    if other is u:
                        continue
                    for t in unit_traits[other.id]:
                        if t in _BAND_TRAITS:
                            band_counts[t] += (other.star if t == 'DA_KDA19' else 1)
                if band_counts:
                    best_band = band_counts.most_common(1)[0][0]
                    unit_traits[u.id].add(best_band)

        counts = Counter()
        for u in side_units:
            for t in unit_traits[u.id]:
                if t == 'DA_KDA19':
                    counts[t] += u.star
                else:
                    counts[t] += 1

        active = {}
        rows = []
        trait_rules = engine.rules.get('traits', {})
        for api, cnt in counts.items():
            meta = trait_rules.get(api, {'display': api, 'name': api, 'thresholds': [1], 'unique': True, 'count_mode': 'units'})
            bp = _active_bp(cnt, meta['thresholds'])
            if bp > 0:
                active[api] = bp
            rows.append({
                'apiName': api,
                'name': meta['name'],
                'display': meta['display'],
                'count': cnt,
                'active': bp,
                'thresholds': meta['thresholds'],
                'unique': meta['unique'],
                'count_mode': meta.get('count_mode', 'units'),
                'effect_vi': trait_effect_summary(api, bp, meta['thresholds']),
            })
        rows.sort(key=lambda r: (0 if r['active'] > 0 else 1, 1 if r['unique'] else 0, -r['active'], -r['count'], r['display']))
        result[side] = {
            'counts': dict(counts),
            'active': active,
            'list': rows,
            'unit_traits': unit_traits,
            'state': {},
        }
    return result


def has_trait(u, trait_api, info):
    return trait_api in info['unit_traits'].get(u.id, ())


def _add_trait_hp(u, amount):
    if amount <= 0:
        return
    u.max_hp += amount
    u.hp += amount
    u.trait_bonus_hp += amount


def _is_front_two_rows(u):
    # Own side rows 0-1 are canvas rows 4-5; enemy side rows 0-1 are canvas rows 2-3
    return u.pos[1] in (4, 5) if u.side == 0 else u.pos[1] in (2, 3)


def _trigger_kda_songs(side_units, info, ctx, bp):
    kda_units = [u for u in side_units if has_trait(u, 'DA_KDA19', info) and u.hp > 0]
    if not kda_units:
        return
    amp = 1.25 if bp >= 10 else 1.0
    for u in kda_units:
        if bp >= 3 and not u.state.get('kda_popstars_applied'):
            u.state['kda_popstars_applied'] = True
            if u.max_mana > 0:
                u.max_mana = max(10.0, round(u.max_mana * (1.0 - 0.10 * amp), 1))
                u.mana = min(u.mana, u.max_mana)
        if bp >= 5:
            ctx.shield(u, u.max_hp * 0.12 * amp, 8.0, u)
        if bp >= 7:
            u.temp_as.append((0.45 * amp, round(ctx.now + 8.0, 6)))
        if bp >= 21 and not u.state.get('kda_girls_applied'):
            u.state['kda_girls_applied'] = True
            delta = max(0, 4 - u.star)
            if delta > 0:
                hp_mult = ctx.engine.a['hp_per_star'] ** delta
                ad_mult = ctx.engine.a['ad_per_star'] ** delta
                _add_trait_hp(u, u.max_hp * (hp_mult - 1.0))
                u.ad *= ad_mult
                u.star_base_ad *= ad_mult
                u.star = 4
            else:
                _add_trait_hp(u, u.base_max_hp * 0.50)
                u.ad *= 1.5
            u.ap *= 1.35
    if bp >= 13:
        enemies = ctx.alive(1 - kda_units[0].side)
        for e in enemies:
            if not e.unstoppable:
                e.stunned_until = max(e.stunned_until, round(ctx.now + 0.8 * amp, 6))
        ctx.mark('aura', kda_units[0], radius=5)
    if bp >= 15:
        enemies = ctx.alive(1 - kda_units[0].side)
        for e in enemies:
            e.state['kda_firestarter'] = (kda_units[0], e.max_hp * 0.10 * amp / 8.0, round(ctx.now + 8.0, 6))


def on_combat_start(side_units, info, ctx):
    if not side_units:
        return
    active = info['active']
    st = info['state']
    trait_rules = ctx.engine.rules.get('traits', {})

    # 1. Arcanist (2/4/6)
    if 'DA_Arcanist19' in active:
        bp = active['DA_Arcanist19']
        team_ap = {2: 12.0, 4: 18.0, 6: 30.0}[bp]
        arc_ap = {2: 25.0, 4: 50.0, 6: 75.0}[bp]
        for u in side_units:
            u.ap += arc_ap if has_trait(u, 'DA_Arcanist19', info) else team_ap

    # 2. Frontman (2/4/6) - Team +100 HP, Frontman +15/22/35% HP (upgrades after 1st cast)
    if 'DA_Frontman19' in active:
        bp = active['DA_Frontman19']
        pct = {2: 0.15, 4: 0.22, 6: 0.35}[bp]
        for u in side_units:
            _add_trait_hp(u, 100.0)
            if has_trait(u, 'DA_Frontman19', info):
                _add_trait_hp(u, u.max_hp * pct)
                u.state['frontman_base_pct'] = pct
                u.state['frontman_up_pct'] = {2: 0.25, 4: 0.40, 6: 0.60}[bp]

    # 3. Swiftstriker (2/3/4/5) - Team +10% AS
    if 'DA_Swiftstriker19' in active:
        for u in side_units:
            u.bonus_as += 0.10

    # 4. Prodigy (2/3/4/5) - Team +1 mana regen, Prodigies +2/3/5/6
    if 'DA_Prodigy19' in active:
        bp = active['DA_Prodigy19']
        pro_reg = {2: 2.0, 3: 3.0, 4: 5.0, 5: 6.0}[bp]
        for u in side_units:
            if u.max_mana > 0 and u.api not in ('DA_Gnar19', 'DA_Jhin19', 'DA_Smeech19'):
                u.mana_regen += pro_reg if has_trait(u, 'DA_Prodigy19', info) else 1.0

    # 5. Renegade (2/3/4/5) - Precision + Crit% + CritDmg% (+10% DR at 5)
    if 'DA_Renegade19' in active:
        bp = active['DA_Renegade19']
        cc = {2: 0.15, 3: 0.20, 4: 0.25, 5: 0.35}[bp]
        cd = {2: 0.12, 3: 0.16, 4: 0.20, 5: 0.22}[bp]
        for u in side_units:
            if has_trait(u, 'DA_Renegade19', info):
                u.state['trait_precision'] = True
                u.crit = min(1.0, u.crit + cc)
                u.crit_multiplier += cd
                if bp >= 5:
                    u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * 0.90)

    # 6. Choreographer (2/3/4/5) - Front 2 rows shield, back 2 rows amp (2x for Choreographers)
    if 'DA_Choreographer19' in active:
        bp = active['DA_Choreographer19']
        sh = {2: 150.0, 3: 225.0, 4: 375.0, 5: 550.0}[bp]
        amp = {2: 0.06, 3: 0.10, 4: 0.15, 5: 0.20}[bp]
        for u in side_units:
            mult = 2.0 if has_trait(u, 'DA_Choreographer19', info) else 1.0
            if _is_front_two_rows(u):
                ctx.shield(u, sh * mult, 15.0, u)
            else:
                u.dmg_amp += amp * mult

    # 7. Hitmaker (2/4) - +12% AD; top 1/2 most itemized (+Emblem holders) get extra +20/40% AD
    if 'DA_Hitmaker19' in active:
        bp = active['DA_Hitmaker19']
        hm = [u for u in side_units if has_trait(u, 'DA_Hitmaker19', info)]
        for u in hm:
            u.ad *= 1.12
        hm_sorted = sorted(hm, key=lambda x: (sum(x.items.values()), x.star, x.ad), reverse=True)
        headliners = set(u.id for u in hm_sorted[:(1 if bp < 4 else 2)])
        for u in hm:
            if u.items['DA_Hitmaker19_Emblem']:
                headliners.add(u.id)
        bonus_ad = 0.20 if bp < 4 else 0.40
        for u in hm:
            if u.id in headliners:
                u.ad *= (1.0 + bonus_ad)

    # 8. Hyperpop (2/3/4/5) - HP & AS
    if 'DA_GlitterBomb19' in active:
        bp = active['DA_GlitterBomb19']
        hp_g = {2: 100.0, 3: 150.0, 4: 200.0, 5: 350.0}[bp]
        as_g = {2: 0.10, 3: 0.15, 4: 0.20, 5: 0.33}[bp]
        for u in side_units:
            if has_trait(u, 'DA_GlitterBomb19', info):
                _add_trait_hp(u, hp_g)
                u.bonus_as += as_g

    # 9. Ionic Spark (3/5/7/10) - HP
    if 'DA_IonicSpark19' in active:
        bp = active['DA_IonicSpark19']
        hp_g = {3: 100.0, 5: 225.0, 7: 400.0, 10: 600.0}[bp]
        for u in side_units:
            if has_trait(u, 'DA_IonicSpark19', info):
                _add_trait_hp(u, hp_g)

    # 10. Ocean Song / Beach Pop (3/5/7) - AS for empowered Beach Pop units
    if 'DA_OceanSong19' in active:
        bp = active['DA_OceanSong19']
        as_g = 0.25 if bp < 5 else 0.45
        for u in side_units:
            if has_trait(u, 'DA_OceanSong19', info):
                u.bonus_as += as_g

    # 11. Pentakill (3/5/7) - AD & AP + execute counter
    if 'DA_Pentakill19' in active:
        bp = active['DA_Pentakill19']
        bonus = {3: 0.15, 5: 0.30, 7: 0.35}[bp]
        st['pentakill_executes_left'] = {3: 2, 5: 3, 7: 4}[bp]
        for u in side_units:
            if has_trait(u, 'DA_Pentakill19', info):
                u.ad *= (1.0 + bonus)
                u.ap += bonus * 100.0

    # 12. Classical / Virtuosos (2/4/6) - Base Damage Amp
    if 'DA_Virtuosos19' in active:
        bp = active['DA_Virtuosos19']
        amp = {2: 0.08, 4: 0.20, 6: 0.35}[bp]
        for u in side_units:
            if has_trait(u, 'DA_Virtuosos19', info):
                u.dmg_amp += amp

    # 13. Gu Feng / Heavenscale (2/3/4) - Level-scaled stats
    if 'DA_Heavenscale19' in active:
        bp = active['DA_Heavenscale19']
        level = max(5, min(10, len(side_units)))
        mult = 1.25 if bp >= 4 else 1.0
        for u in side_units:
            if has_trait(u, 'DA_Heavenscale19', info):
                u.ad *= (1.0 + 0.02 * level * mult)
                u.ap += 2.0 * level * mult
                u.armor += 2.0 * level * mult
                u.mr += 2.0 * level * mult
                if bp >= 3:
                    _add_trait_hp(u, u.max_hp * 0.02 * level * mult)

    # 14. Illbeats (2/3/4) - Balanced Decibel mix (team gets 50%)
    if 'DA_Illbeats19' in active:
        bp = active['DA_Illbeats19']
        db = {2: 10.0, 3: 15.0, 4: 18.0 * 1.65}[bp]
        for u in side_units:
            m = 1.0 if has_trait(u, 'DA_Illbeats19', info) else 0.5
            _add_trait_hp(u, db * 12.0 * m)
            u.ad *= (1.0 + 0.01 * db * m)
            u.ap += db * 1.0 * m
            u.bonus_as += 0.01 * db * m
            u.armor += db * 1.0 * m
            u.mr += db * 1.0 * m

    # 15. Heartsteel (1/3/5/7) - Member bonuses + Bias upgrades
    if 'DA_Heartsteel19' in active:
        bp = active['DA_Heartsteel19']
        hs_units = [u for u in side_units if has_trait(u, 'DA_Heartsteel19', info)]
        hs_apis = {u.api for u in hs_units}
        emb_count = sum(u.items['DA_Heartsteel19_Emblem'] for u in hs_units)
        # Select Bias units (top 1 at 3, top 2 at 5+)
        bias_n = 2 if bp >= 5 else (1 if bp >= 3 else 0)
        bias_sorted = sorted(hs_units, key=lambda x: (x.star, sum(x.items.values()), ctx.engine.units[x.api]['cost']), reverse=True)
        bias_ids = {u.id for u in bias_sorted[:bias_n]}
        st['heartsteel_bias'] = bias_ids
        for u in hs_units:
            if u.id in bias_ids:
                u.state['heartsteel_bias'] = True
                if u.api == 'DA_KSante19':
                    u.armor += 25.0
                    u.mr += 25.0
                elif u.api == 'DA_Aphelios19':
                    u.state['aph_chakrams'] = u.state.get('aph_chakrams', 0) + 5

        def _apply_hs_bonus(target, scale):
            if 'DA_Sett19' in hs_apis:
                _add_trait_hp(target, 75.0 * scale)
            if 'DA_Kayn19' in hs_apis:
                target.ad *= (1.0 + 0.07 * scale)
            if 'DA_Ezreal19' in hs_apis:
                target.crit = min(1.0, target.crit + 0.10 * scale)
            if 'DA_KSante19' in hs_apis:
                target.armor += 8.0 * scale
                target.mr += 8.0 * scale
            if 'DA_Alune19' in hs_apis:
                target.ap += 7.0 * scale
            if 'DA_Yone19' in hs_apis:
                target.omnivamp += 0.05 * scale
            if 'DA_Aphelios19' in hs_apis:
                target.bonus_as += 0.06 * scale
            if emb_count > 0:
                target.damage_reduction = min(0.85, 1.0 - (1.0 - target.damage_reduction) * (1.0 - 0.03 * emb_count * scale))
            if 'DA_Sona19' in hs_apis:
                target.state['heal_shield_amp'] = target.state.get('heal_shield_amp', 0.0) + 0.05 * scale

        for u in side_units:
            scale = 1.0
            if has_trait(u, 'DA_Heartsteel19', info):
                if bp >= 7:
                    scale += 1.20
                if u.id in bias_ids and u.items['DA_Heartsteel19_Emblem']:
                    scale += 1.25
            _apply_hs_bonus(u, scale)

    # 16. Jazz (2/3/4) - HP & Amp per active non-unique trait
    if 'DA_Jazz19' in active:
        bp = active['DA_Jazz19']
        non_unique = sum(1 for api in active if not trait_rules.get(api, {}).get('unique', False))
        hp_per = {2: 0.015, 3: 0.025, 4: 0.03}[bp]
        amp_per = {2: 0.01, 3: 0.015, 4: 0.02}[bp]
        for u in side_units:
            _add_trait_hp(u, u.max_hp * hp_per * non_unique)
            u.dmg_amp += amp_per * non_unique

    # 17. Manager (2/3/4) - Pick strongest ally for Spotlight
    if 'DA_Manager19' in active:
        bp = active['DA_Manager19']
        spot = max(side_units, key=lambda x: (sum(x.items.values()), ctx.engine.units[x.api]['cost'], x.star))
        st['manager_spot'] = spot.id
        spot.dmg_amp += 0.06
        if bp >= 3:
            ctx.gain_mana(spot, 8.0, ignore_lock=True)

    # 18. R&B (2) - Soul link strongest Mel & Rell
    if active.get('DA_RnB19', 0) >= 2:
        mel = next((u for u in side_units if u.api == 'DA_Mel19'), None)
        rell = next((u for u in side_units if u.api == 'DA_Rell19'), None)
        if mel and rell:
            st['rnb_mel'] = mel.id
            st['rnb_rell'] = rell.id

    # 19. K/DA (3..21 stars) - Combat Start songs
    if 'DA_KDA19' in active:
        _trigger_kda_songs(side_units, info, ctx, active['DA_KDA19'])

    # 19b. Rock / DemonVision (3/4/5/7) - Spawn real Hellfire Idol unit scaling with Rock star levels
    if 'DA_DemonVision19' in active:
        rock_units = [u for u in side_units if has_trait(u, 'DA_DemonVision19', info)]
        stars = sum(u.star for u in rock_units)
        idol_star = 3 if stars >= 9 else (2 if stars >= 5 else 1)
        idol = ctx.spawn_summon(
            side_units[0].side, 'Thần Tượng Hỏa Ngục', 'DA_Summon_HellfireIdol',
            hp=1100.0 + 220.0 * stars, ad=55.0 + 12.0 * stars,
            armor=45.0 + 4.5 * stars, mr=45.0 + 4.5 * stars,
            star=idol_star, attack_speed=0.75, role='tank',
        )
        if idol is not None:
            st['rock_idol_id'] = idol.id
            st['rock_stars'] = stars
            info['unit_traits'][idol.id] = {'DA_DemonVision19'}

    # 20. Unique Champion Traits
    for u in side_units:
        if u.api == 'DA_Alistar19' and (u.max_hp - u.base_max_hp) > 450.0:
            u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * 0.85)
        elif u.api == 'DA_Amumu19':
            if not any(a is not u and distance(u.pos, a.pos) == 1 for a in side_units):
                bonus = [25.0, 40.0, 55.0][u.star - 1]
                u.armor += bonus
                u.mr += bonus
        elif u.api == 'DA_Gwen19':
            u.untargetable_until = max(u.untargetable_until, 12.0)
            u.state['gwen_mist_until'] = 12.0
        elif u.api == 'DA_TwistedFate19':
            others = [a for a in side_units if a is not u]
            partner = ctx.nearest(u.pos, others, 1)[0] if others else None
            u.bonus_as += 0.15
            u.state['tango_active'] = True
            if partner:
                partner.bonus_as += 0.15
                partner.state['tango_active'] = True
        elif u.api == 'DA_Janna19':
            enemies = ctx.alive(1 - u.side)
            if enemies:
                near = ctx.nearest(u.pos, enemies, 1)[0]
                cells = ctx.ray(u.pos, near.pos, 6)
                stun = [1.25, 1.75, 99.0][u.star - 1]
                ctx.mark('line', u, near, cells=cells)
                for e in enemies:
                    if e.pos in set(cells) and not e.unstoppable:
                        e.stunned_until = max(e.stunned_until, stun)
        elif u.api == 'DA_DrMundo19':
            others = [a for a in side_units if a is not u]
            if others:
                artist = max(others, key=lambda x: (sum(x.items.values()), x.star, x.ad))
                artist.dmg_amp += 0.05
                artist.state['mundo_artist_owner'] = u.id

        # Emblem combat-start passives
        if u.items['DA_Bodyguard19_Emblem']:
            u.ad += u.armor * 0.20 * u.items['DA_Bodyguard19_Emblem']
            u.ap += u.mr * 0.20 * u.items['DA_Bodyguard19_Emblem']
        if u.items['DA_Juggernaut19_Emblem']:
            u.unstoppable = True
        if u.items['DA_Choreographer19_Emblem']:
            if _is_front_two_rows(u):
                u.state['heal_shield_amp'] = u.state.get('heal_shield_amp', 0.0) + 0.25 * u.items['DA_Choreographer19_Emblem']
            else:
                u.bonus_as += 0.15 * u.items['DA_Choreographer19_Emblem']


def on_second(side_units, info, ctx):
    living = [u for u in side_units if u.hp > 0]
    if not living:
        return
    active = info['active']
    st = info['state']
    sec = int(round(ctx.now))

    # K/DA 8-second re-trigger & Firestarter tick
    if 'DA_KDA19' in active and sec == 8:
        _trigger_kda_songs(living, info, ctx, active['DA_KDA19'])
    for e in ctx.alive(1 - living[0].side):
        fs = e.state.get('kda_firestarter')
        if fs and fs[0].side == living[0].side and fs[2] > ctx.now + EPS:
            ctx.hit(fs[0], e, fs[1])

    # Swiftstriker: +stack every 2s up to 5 stacks
    if 'DA_Swiftstriker19' in active and sec % 2 == 0:
        bp = active['DA_Swiftstriker19']
        per = {2: 0.05, 3: 0.08, 4: 0.15, 5: 0.22}[bp]
        for u in living:
            if has_trait(u, 'DA_Swiftstriker19', info):
                stacks = u.state.get('swift_stacks', 0)
                if stacks < 5:
                    u.state['swift_stacks'] = stacks + 1
                    u.bonus_as += per

    # Beach Pop / Ocean Song: every 3s heal 2% & Beach Pop +5/9 mana; at 7 every 10s heal 20% + 30 mana
    if 'DA_OceanSong19' in active:
        bp = active['DA_OceanSong19']
        if sec % 3 == 0:
            mana_g = 5.0 if bp < 5 else 9.0
            for u in living:
                ctx.heal(u, u.max_hp * 0.02)
                if has_trait(u, 'DA_OceanSong19', info):
                    ctx.gain_mana(u, mana_g)
        if bp >= 7 and sec % 10 == 0:
            for u in living:
                if has_trait(u, 'DA_OceanSong19', info):
                    ctx.heal(u, u.max_hp * 0.20)
                    ctx.gain_mana(u, 30.0)

    # Ionic Spark: every 4s fan gifts
    if 'DA_IonicSpark19' in active and sec % 4 == 0:
        bp = active['DA_IonicSpark19']
        for u in living:
            if has_trait(u, 'DA_IonicSpark19', info):
                ctx.heal(u, u.max_hp * 0.02)
                u.bonus_as += 0.07
                if bp >= 5:
                    u.ad *= 1.11
                    u.ap += 11.0
        if bp >= 10:
            leader = living[0]
            for e in ctx.alive(1 - leader.side):
                ctx.hit(leader, e, e.max_hp * 0.08)

    # Manager: every 5s spotlight buff
    if 'DA_Manager19' in active and sec % 5 == 0:
        bp = active['DA_Manager19']
        spot_id = st.get('manager_spot')
        spot = next((u for u in living if u.id == spot_id), None)
        if spot:
            spot.dmg_amp += 0.06
            if bp >= 3:
                ctx.gain_mana(spot, 8.0, ignore_lock=True)

    # Nunu Disco: team heals 0.8% max HP/sec
    if 'DA_Nunu19_UniqueTrait' in active:
        for u in living:
            ctx.heal(u, u.max_hp * 0.008)

    # Rock / DemonVision (3/4/5/7): Living Hellfire Idol casts every 3s
    if 'DA_DemonVision19' in active and sec % 3 == 0:
        bp = active['DA_DemonVision19']
        idol_id = st.get('rock_idol_id')
        idol = next((u for u in living if u.id == idol_id), None)
        if idol is not None:
            stars = st.get('rock_stars', 3)
            enemies = ctx.alive(1 - idol.side)
            if enemies:
                base_idol = 90.0 + 38.0 * stars
                if bp >= 5:
                    aim = ctx.best_cluster(enemies, 2) or enemies[0]
                    cells = ctx.ray(idol.pos, aim.pos, 5)
                    ctx.mark('line', idol, aim, cells=cells)
                    for e in enemies:
                        if e.pos in set(cells) or e is aim:
                            ctx.hit(idol, e, base_idol * 1.45)
                else:
                    t = ctx.nearest(idol.pos, enemies, 1)[0]
                    ctx.mark('blast', idol, t)
                    ctx.hit(idol, t, base_idol)
                if bp >= 7:
                    stored = st.get('rock_dmg_window', 0.0)
                    st['rock_dmg_window'] = 0.0
                    if stored > 0:
                        for e in ctx.nearest(idol.pos, enemies, 2):
                            ctx.mark('projectile', idol, e)
                            ctx.hit(idol, e, stored * 0.18)

    # Classical (2+): +1% Damage Amp every 6s if any enemy is Charmed
    if 'DA_Virtuosos19' in active and sec % 6 == 0:
        enemies = ctx.alive(1 - living[0].side)
        charmed_cnt = sum(1 for e in enemies if ctx.now + EPS < e.charmed_until)
        if charmed_cnt > 0:
            for u in living:
                if has_trait(u, 'DA_Virtuosos19', info):
                    u.dmg_amp += 0.01 * charmed_cnt

    # Sett Heartsteel Bias: every 4s heal 4% max HP (up to 2x by missing HP)
    if sec % 4 == 0:
        for u in living:
            if u.api == 'DA_Sett19' and u.state.get('heartsteel_bias'):
                miss = max(0.0, (u.max_hp - u.hp) / max(1.0, u.max_hp))
                ctx.heal(u, u.max_hp * 0.04 * (1.0 + miss))


def on_cast(u, target, spent_mana, info, ctx):
    active = info['active']
    st = info['state']

    # Frontman: first cast upgrades bonus max HP
    if 'DA_Frontman19' in active and has_trait(u, 'DA_Frontman19', info) and u.casts == 1:
        diff = u.state.get('frontman_up_pct', 0.0) - u.state.get('frontman_base_pct', 0.0)
        if diff > 0:
            _add_trait_hp(u, u.base_max_hp * diff)

    # Nunu Disco: after 6 team casts -> Disco Fever +125% AS
    if 'DA_Nunu19_UniqueTrait' in active and not st.get('disco_fever'):
        st['disco_casts'] = st.get('disco_casts', 0) + 1
        if st['disco_casts'] >= 6:
            st['disco_fever'] = True
            for ally in ctx.alive(u.side):
                ally.bonus_as += 1.25
            ctx.mark('aura', u, radius=5)

    # Baron Nashor unique trait: after first cast steal 5%/30%/30% AD, AP, AS, Crit from all enemies
    if u.api == 'DA_BaronNashor19' and u.casts == 1:
        pct = [0.05, 0.30, 0.30][u.star - 1]
        for e in ctx.alive(1 - u.side):
            s_ad = e.ad * pct
            s_ap = e.ap * pct
            s_as = e.base_attack_speed * pct
            s_cr = e.crit * pct
            e.ad = max(1.0, e.ad - s_ad)
            e.ap = max(10.0, e.ap - s_ap)
            e.bonus_as -= pct
            e.crit = max(0.0, e.crit - s_cr)
            u.ad += s_ad
            u.ap += s_ap
            u.bonus_as += pct
            u.crit = min(1.0, u.crit + s_cr)

    # Encore (2/4): fire echoed projectile burst at 25% / 50% effectiveness
    if 'DA_Encore19' in active and has_trait(u, 'DA_Encore19', info) and target and target.hp > 0:
        eff = 0.25 if active['DA_Encore19'] < 4 else 0.50
        echo_dmg = (ctx.ap(u, 0) if u.api in ('DA_Neeko19', 'DA_Yuumi19', 'DA_Taliyah19') else ctx.ad(u, 0)) * eff
        kind = 'magic' if u.api in ('DA_Neeko19', 'DA_Yuumi19', 'DA_Taliyah19') else 'physical'
        ctx.hit(u, target, echo_dmg, kind, attack=False)

    # Heartsteel Bias cast upgrades
    if u.state.get('heartsteel_bias'):
        if u.api == 'DA_Ezreal19':
            # +25% bonus detonation, every 3rd cast radius 2
            rad = 2 if u.casts % 3 == 0 else 1
            extra = (ctx.ad(u, 0) + ctx.ap(u, 1)) * 0.25
            ctx.hit(u, target, extra, 'physical')
            if rad == 2:
                splash = ctx.ad(u, 2) + ctx.ap(u, 3)
                for e in ctx.nearby(target.pos, 1 - u.side, 2):
                    if distance(target.pos, e.pos) == 2:
                        ctx.hit(u, e, splash, 'physical')
        elif u.api == 'DA_Alune19':
            bolt = ctx.ap(u, 2)
            for _ in range(5):
                ctx.hit(u, target, bolt)
        elif u.api == 'DA_Yone19':
            per = max(u.ad / max(1.0, u.star_base_ad), u.ap / 100.0) * ctx.raw(u, 2)
            for _ in range(2):
                ctx.hit(u, target, per, 'physical', ignore_armor=0.25)

    # EDM (2) upgrades for Jax & Vi
    if active.get('DA_EDM19', 0) >= 2:
        if u.api == 'DA_Jax19':
            beam = ctx.ap(u, 1)
            for i, e in enumerate(ctx.nearest(u.pos, ctx.alive(1 - u.side), 2)):
                ctx.hit(u, e, beam * (0.6 ** i))
        elif u.api == 'DA_Vi19':
            ctx.hit(u, target, ctx.ad(u, 4), 'physical', vamp=0.15)

    # Emblem cast passives
    if u.items['TFT_Emblem_CHANGEME'] and spent_mana > 0:
        pct = (spent_mana / 10.0) * 0.01 * u.items['TFT_Emblem_CHANGEME']
        ctx.add_max_hp(u, u.max_hp * pct)
    if u.items['DA_Manager19_Emblem'] and spent_mana > 0:
        spot_id = st.get('manager_spot')
        spot = next((a for a in ctx.alive(u.side) if a.id == spot_id), None)
        if spot and spot is not u:
            ctx.gain_mana(spot, spent_mana * 0.20, ignore_lock=True)


def on_attack(u, target, crit, info, ctx):
    active = info['active']
    # Trickshot (2/3/4): bounce basic attack to nearby enemies
    if 'DA_Trickshot19' in active and has_trait(u, 'DA_Trickshot19', info):
        bp = active['DA_Trickshot19']
        bounces = 2 if bp >= 4 else 1
        ratio = 0.22 if bp == 2 else 0.33
        others = [e for e in ctx.alive(1 - u.side) if e is not target]
        cur = target
        dmg = u.ad * (u.crit_multiplier if crit else 1.0)
        for _ in range(bounces):
            if not others:
                break
            nxt = ctx.nearest(cur.pos, others, 1)[0]
            others.remove(nxt)
            dmg *= ratio
            ctx.hit(u, nxt, dmg, 'physical', attack=False, trickshot_bounce=True)
            cur = nxt

    # Rakan Boy Band clones echo attacks (2 clones at 30% dmg = +60%, 3* = +90%)
    if u.api == 'DA_Rakan19':
        clone_mult = 0.90 if u.star >= 3 else 0.60
        ctx.hit(u, target, u.ad * clone_mult, 'physical', attack=False)

    # K'Sante Heartsteel Bias on-hit
    if u.api == 'DA_KSante19' and u.state.get('heartsteel_bias'):
        bonus = (u.armor * ctx.raw(u, 2) + u.mr * ctx.raw(u, 3)) / 100.0
        ctx.hit(u, target, bonus, 'physical', attack=False)

    # Swiftstriker Emblem: +33 bonus true damage on attack
    if u.items['DA_Swiftstriker19_Emblem']:
        ctx.hit(u, target, 33.0 * u.items['DA_Swiftstriker19_Emblem'], 'true', attack=False)

    # Frontman Emblem: every 5s next attack deals 12% max HP magic dmg
    if u.items['DA_Frontman19_Emblem'] and ctx.now + EPS >= u.state.get('frontman_emb_cd', 0.0):
        u.state['frontman_emb_cd'] = round(ctx.now + 5.0, 6)
        ctx.hit(u, target, u.max_hp * 0.12 * u.items['DA_Frontman19_Emblem'], 'magic', attack=False)


def dynamic_as_bonus(u, info):
    """Extra Attack Speed from Mosher missing-HP scaling."""
    active = info['active']
    if 'DA_Mosher19' in active and has_trait(u, 'DA_Mosher19', info):
        bp = active['DA_Mosher19']
        base_as = {2: 0.20, 4: 0.35, 6: 0.55}[bp]
        miss = max(0.0, (u.max_hp - u.hp) / max(1.0, u.max_hp))
        return base_as * (1.0 + miss)
    return 0.0


def dynamic_omnivamp(u, info):
    active = info['active']
    if 'DA_Mosher19' in active and has_trait(u, 'DA_Mosher19', info):
        bp = active['DA_Mosher19']
        base_v = {2: 0.08, 4: 0.10, 6: 0.12}[bp]
        miss = max(0.0, (u.max_hp - u.hp) / max(1.0, u.max_hp))
        return base_v * (1.0 + miss)
    return 0.0


def dynamic_resists(target, info, side_living):
    """Bodyguard armor & MR while >=1 Bodyguard is alive."""
    active = info['active']
    if 'DA_Bodyguard19' not in active:
        return 0.0
    if not any(has_trait(a, 'DA_Bodyguard19', info) for a in side_living):
        return 0.0
    bp = active['DA_Bodyguard19']
    if has_trait(target, 'DA_Bodyguard19', info):
        return {2: 22.0, 4: 55.0, 6: 105.0}[bp]
    return 15.0


def dynamic_dr(target, info, side_living, ctx):
    mult = 1.0
    active = info['active']
    if 'DA_Juggernaut19' in active and has_trait(target, 'DA_Juggernaut19', info):
        bp = active['DA_Juggernaut19']
        lo, hi = {2: (0.18, 0.25), 4: (0.28, 0.35), 6: (0.35, 0.48)}[bp]
        miss = max(0.0, (target.max_hp - target.hp) / max(1.0, target.max_hp))
        mult *= (1.0 - (lo + (hi - lo) * miss))
    # Gwen Mist: adjacent allies gain 10% DR for first 12s
    for ally in side_living:
        if ally.api == 'DA_Gwen19' and ctx.now + EPS < ally.state.get('gwen_mist_until', 0.0):
            if ally is not target and distance(ally.pos, target.pos) <= 1:
                mult *= 0.90
    return 1.0 - mult


def damage_multiplier(source, target, kind, attack, meta, src_info, tgt_info, ctx):
    mult = 1.0
    # Classical (2+): Charmed enemies deal 10% less damage
    if 'DA_Virtuosos19' in tgt_info['active'] and ctx.now + EPS < source.charmed_until:
        mult *= 0.90
    # R&B (1+): team takes 6% less damage from abilities
    if 'DA_RnB19' in tgt_info['active'] and not attack:
        mult *= 0.94
    # Juggernaut Emblem: +5% Damage Amp per 1000 Max HP
    if source.items['DA_Juggernaut19_Emblem']:
        mult *= (1.0 + 0.05 * (source.max_hp / 1000.0) * source.items['DA_Juggernaut19_Emblem'])
    # Mosher Emblem: up to +40% damage based on target missing HP
    if source.items['DA_Mosher19_Emblem']:
        miss = max(0.0, (target.max_hp - target.hp) / max(1.0, target.max_hp))
        mult *= (1.0 + 0.40 * miss * source.items['DA_Mosher19_Emblem'])
    # Renegade Emblem: crits have 50% chance for +40% bonus crit dmg
    if meta.get('is_crit') and source.items['DA_Renegade19_Emblem'] and ctx.rng.random() < 0.50:
        mult *= 1.40
    # Heartsteel Kayn Bias transformed: +35% bonus damage
    if source.state.get('kayn_shadow'):
        mult *= 1.35
    return mult


def redirect_rnb_target(target, amount, tgt_info, ctx):
    """R&B (2): redirect 70% of damage Mel would take to living linked Rell."""
    if target.id != tgt_info['state'].get('rnb_mel'):
        return target, amount, None, 0.0
    rell_id = tgt_info['state'].get('rnb_rell')
    rell = next((u for u in ctx.alive(target.side) if u.id == rell_id), None)
    if not rell or rell.hp <= 0:
        return target, amount, None, 0.0
    return target, amount * 0.30, rell, amount * 0.70


def on_damage_resolved(source, target, dealt, kind, attack, meta, src_info, tgt_info, ctx):
    if dealt <= 0:
        return
    src_active = src_info['active']
    tgt_active = tgt_info['active']

    # True Damage (3/5/7+): bonus true damage (skip recursive true-dmg procs)
    if 'DA_TrueDamage19' in src_active and has_trait(source, 'DA_TrueDamage19', src_info) and not meta.get('td_bonus') and target.hp > 0:
        cnt = src_info['counts'].get('DA_TrueDamage19', 0)
        pct = 0.67 if cnt >= 7 else (0.30 if cnt >= 5 else 0.18)
        ctx.hit(source, target, dealt * pct, 'true', attack=False, td_bonus=True)

    # Trickshot ability bounce
    if 'DA_Trickshot19' in src_active and has_trait(source, 'DA_Trickshot19', src_info) and not attack and not meta.get('trickshot_bounce') and not meta.get('td_bonus'):
        bp = src_active['DA_Trickshot19']
        ratio = 0.22 if bp == 2 else 0.33
        others = [e for e in ctx.alive(1 - source.side) if e is not target]
        if others:
            nxt = ctx.nearest(target.pos, others, 1)[0]
            ctx.hit(source, nxt, dealt * ratio, kind, attack=False, trickshot_bounce=True)

    # Collab (3/5): Inspired after 8 hits dealt or taken
    for unit, uinfo in ((source, src_info), (target, tgt_info)):
        if 'DA_Collab19' in uinfo['active'] and has_trait(unit, 'DA_Collab19', uinfo):
            hits = unit.state.get('collab_hits', 0) + 1
            unit.state['collab_hits'] = hits
            if hits % 8 == 0:
                bonus = 0.12 if uinfo['active']['DA_Collab19'] < 5 else 0.22
                unit.ad *= (1.0 + bonus)
                unit.ap += bonus * 100.0

    # Prodigy (5): lowest HP ally heals 10% of ability damage
    if src_active.get('DA_Prodigy19', 0) >= 5 and has_trait(source, 'DA_Prodigy19', src_info) and not attack:
        ally = ctx.lowest_hp_ratio(ctx.alive(source.side))
        if ally:
            ctx.heal(ally, dealt * 0.10)

    # R&B (2): Rell heals 25% of Mel's damage dealt
    if source.id == src_info['state'].get('rnb_mel'):
        rell_id = src_info['state'].get('rnb_rell')
        rell = next((u for u in ctx.alive(source.side) if u.id == rell_id), None)
        if rell:
            ctx.heal(rell, dealt * 0.25)

    # Rock (4/7): Hellfire Idol heals for 10% of Rock damage dealt & accumulates 3s window
    if 'DA_DemonVision19' in src_active and has_trait(source, 'DA_DemonVision19', src_info):
        src_info['state']['rock_dmg_window'] = src_info['state'].get('rock_dmg_window', 0.0) + dealt
        if src_active['DA_DemonVision19'] >= 4:
            idol_id = src_info['state'].get('rock_idol_id')
            idol = next((a for a in ctx.alive(source.side) if a.id == idol_id), None)
            if idol is not None:
                ctx.heal(idol, dealt * 0.10)

    # Zeri Goth: steal 8% AD on first hit against each enemy
    if source.api == 'DA_Zeri19':
        stolen = source.state.setdefault('zeri_stolen', set())
        if target.id not in stolen:
            stolen.add(target.id)
            s_ad = target.ad * 0.08
            target.ad = max(1.0, target.ad - s_ad)
            source.ad += s_ad

    # Twisted Fate Tango: apply 3s 1% Burn & 33% Wound
    if source.state.get('tango_active'):
        dur = round(ctx.now + 3.0, 6)
        target.burn_until = max(target.burn_until, dur)
        target.wound_until = max(target.wound_until, dur)
        target.burn_source = source

    # Virtuosos Emblem: ability damage Charms enemy for 3s
    if source.items['DA_Virtuosos19_Emblem'] and not attack:
        target.charmed_until = max(target.charmed_until, round(ctx.now + 3.0, 6))

    # Garen Synthwave: at 35% HP gain 6s shield = 50% of healing + shielding received
    if target.api == 'DA_Garen19' and target.hp > 0 and target.hp <= target.max_hp * 0.35 and not target.state.get('garen_synth'):
        target.state['garen_synth'] = True
        ctx.shield(target, (target.healing + target.shielding) * 0.50, 6.0, target)

    # Kayn Heartsteel Bias: at 70% HP transform to Shadow Assassin
    if target.api == 'DA_Kayn19' and target.state.get('heartsteel_bias') and not target.state.get('kayn_shadow') and target.hp > 0 and target.hp <= target.max_hp * 0.70:
        target.state['kayn_shadow'] = True
        target.untargetable_until = max(target.untargetable_until, round(ctx.now + 0.5, 6))

    # Nidalee Mariachi: below 50% HP leap away
    if target.api == 'DA_Nidalee19' and not target.state.get('nidalee_leaped') and target.hp > 0 and target.hp <= target.max_hp * 0.50:
        target.state['nidalee_leaped'] = True
        ctx.dash_away(target)

    # Pentakill (3/5/7): execute first 2/3/4 enemies dropping below 10% HP (or killed) & spawn real Ghoul / Iron Maiden
    if 'DA_Pentakill19' in src_active and has_trait(source, 'DA_Pentakill19', src_info) and not meta.get('td_bonus'):
        left_ex = src_info['state'].get('pentakill_executes_left', 0)
        if left_ex > 0 and target.hp <= target.max_hp * 0.10 and not target.state.get('pk_executed'):
            target.state['pk_executed'] = True
            src_info['state']['pentakill_executes_left'] = left_ex - 1
            if target.hp > 0:
                ctx.hit(source, target, target.hp * 2.0, 'true', attack=False, td_bonus=True)
                ctx.mark('item_execute', source, target)
            bp = src_active['DA_Pentakill19']
            if bp >= 7 and not src_info['state'].get('iron_maiden_spawned'):
                src_info['state']['iron_maiden_spawned'] = True
                ctx.spawn_summon(
                    source.side, 'Nữ Kỵ Sĩ Thép', 'DA_Summon_IronMaiden',
                    hp=2200.0, ad=145.0, armor=65.0, mr=65.0,
                    star=2, attack_speed=0.85, role='tank', near_pos=target.pos,
                )
            else:
                ctx.spawn_summon(
                    source.side, 'Ma Sương', 'DA_Summon_Ghoul',
                    hp=750.0, ad=85.0, armor=35.0, mr=35.0,
                    star=1, attack_speed=0.90, role='fighter', near_pos=target.pos,
                )


def on_kill(source, victim, src_info, tgt_info, ctx):
    # Classical (4+): Charmed enemies throw roses healing a Classical ally for 10% max HP
    if src_info['active'].get('DA_Virtuosos19', 0) >= 4 and ctx.now + EPS < victim.charmed_until:
        classicals = [a for a in ctx.alive(source.side) if has_trait(a, 'DA_Virtuosos19', src_info)]
        if classicals:
            ally = ctx.lowest_hp_ratio(classicals)
            ctx.heal(ally, ally.max_hp * 0.10)
            ctx.mark('item_heal', victim, ally)

    # Arcanist Emblem: +10 mana on takedown (killer + Arcanist Emblem holders who participated)
    for ally in ctx.alive(source.side):
        if ally.items['DA_Arcanist19_Emblem']:
            ctx.gain_mana(ally, 10.0 * ally.items['DA_Arcanist19_Emblem'], ignore_lock=True)

    # Dr. Mundo Record Label: contracted artist kills give Mundo +25 max HP
    owner_id = source.state.get('mundo_artist_owner')
    if owner_id is not None:
        mundo = next((a for a in ctx.alive(source.side) if a.id == owner_id), None)
        if mundo:
            ctx.add_max_hp(mundo, 25.0)
