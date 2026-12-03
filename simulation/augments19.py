"""Executable S19 Augment combat engine (all 357 augments cataloged; combat augments active, economy/loot clearly marked)."""
from collections import Counter
from simulation.season19 import EPS, Fighter, distance

_BAND_TRAITS = {
    'DA_Heartsteel19', 'DA_KDA19', 'DA_Pentakill19', 'DA_TrueDamage19',
    'DA_OceanSong19', 'DA_IonicSpark19', 'DA_Virtuosos19', 'DA_GlitterBomb19',
    'DA_DemonVision19', 'DA_Heavenscale19', 'DA_Illbeats19', 'DA_Jazz19',
    'DA_EDM19', 'DA_RnB19',
}

_TIER_MAP = {'银': 'silver', '金': 'gold', '彩': 'prismatic'}

# Concise Vietnamese combat summaries for every executable combat augment.
# Any augment not listed here is classified as 'emblem_grant' or 'economy' (out of combat).
COMBAT_AUGMENT_SUMMARIES = {
    # --- Team & Conditional Stat Augments ---
    'da_18_fourcing': 'Đội +100 Máu mỗi trang bị trên tướng 4 vàng mạnh nhất',
    'da_19_rarecollection': 'Đội +40 Máu & +3% Tốc đánh mỗi tướng mở khóa khác nhau',
    'da_battleofthebands': '≥2 Ban Nhạc kích hoạt: Đội +18% SMCK & +18 SMPT',
    'da_bodyguardtraining': 'Đội +15 Giáp/KP (+2 mỗi cấp độ đội hình)',
    'da_boxinglessons': 'Đội +30 Máu với mỗi đồng minh ở 2 hàng đầu',
    'da_celestialblessingi': 'Đội +12% Hút máu; hồi dư → Lá chắn tối đa 200',
    'da_celestialblessingii': 'Đội +18% Hút máu; hồi dư → Lá chắn tối đa 400',
    'da_celestialblessingiii': 'Đội +25% Hút máu; hồi dư → Lá chắn tối đa 1000',
    'da_comebackstory': 'Đội +160 Máu & +16% Tốc đánh (ước tính mất 40 Máu Linh Thú)',
    'da_critquintessence': 'Đội +1% Tỉ lệ Chí mạng (+8 vàng ngoài trận)',
    'da_critquintessenceplus': 'Đội +1% Tỉ lệ Chí mạng (+14 vàng ngoài trận)',
    'da_crymeariver': 'Đội +1 Hồi Mana; sau 12s tăng lên +3 Hồi Mana',
    'da_cyberneticimplants_gold': 'Tướng mang đồ: +100 Máu & +15% SMCK',
    'da_cyberneticuplink_gold': 'Tướng mang đồ: +100 Máu & +2 Hồi Mana',
    'da_doubletrouble': 'Đúng 2 bản sao cùng tướng: +30% SMCK, +30 SMPT, +30 Giáp/KP',
    'da_earlylearnings': 'Đội +8% SMCK & +8 SMPT (ước tính 5 vòng; tướng 1v x2)',
    'da_fighterflight': 'Đấu sĩ/Sát thủ (tầm ≤2): +10% Tốc đánh (x2 khi <50% Máu)',
    'da_fighterflightii': 'Đấu sĩ/Sát thủ (tầm ≤2): +18% Tốc đánh (x2 khi <50% Máu)',
    'da_findyourcenter': 'Tướng giữa hàng đầu (hàng 0, cột 3): +25% Máu & +15% KĐST',
    'da_flexible': 'Đội +18 Máu với mỗi Ấn đang trang bị',
    'da_focusedfire': 'Đội +10% SMCK, thêm +4% SMCK mỗi 5s',
    'da_giantandmighty': 'Đội +225 Máu và +10% Máu tối đa',
    'da_gildedsteel': 'Có tướng 5v: các tướng 1–4v nhận +8% Chống chịu',
    'da_glasscannon_silver': 'Hàng sau cùng (hàng 3): khởi đầu 80% Máu, +16% KĐST',
    'da_glasscannon_gold': 'Hàng sau cùng (hàng 3): khởi đầu 80% Máu, +25% KĐST',
    'da_grouphugi': 'Đầu trận: mỗi đồng minh kề cạnh cho +7 Giáp/KP (cộng dồn)',
    'da_grouphugii': 'Đầu trận: mỗi đồng minh kề cạnh cho +10 Giáp/KP (cộng dồn)',
    'da_holdtheline': '2 hàng sau: +11% SMCK & +11 SMPT mỗi đồng minh ở hàng đầu',
    'da_investmentstrategyi': 'Đội +120 Máu tích lũy (ước tính 15 vàng lợi tức)',
    'da_investmentstrategy': 'Đội +150 Máu tích lũy (ước tính 15 vàng lợi tức)',
    'da_itsmebaby': 'Ô góc dưới phải (hàng 3, cột 6): +15% KĐST & +15% Tốc đánh',
    'da_jeweledlotus_i': 'Đội +15% Chí mạng & Chuẩn Xác (chiêu có thể chí mạng)',
    'da_jeweledlotus_ii': 'Đội +25% Chí mạng, +10% ST Chí mạng & Chuẩn Xác',
    'da_lategamescaling': 'Tướng 5 vàng nhận +12% Máu & +12% Tốc đánh',
    'da_legionofthrees': 'Tướng 3 vàng & tướng mang Ấn: +150 Máu & +12% Tốc đánh',
    'da_madscience': 'Ngẫu nhiên Khổng lồ (+12% Máu, +20% SMCK/SMPT) hoặc Tí hon (+11% DR, +20% TĐĐ)',
    'da_makeshiftarmori': 'Tướng không mang đồ nhận +30 Giáp & +30 Kháng phép',
    'da_makeshiftarmorii': 'Tướng không mang đồ nhận +50 Giáp & +50 Kháng phép',
    'da_noscoutnopivot': 'Đội +6% Máu, +6% SMCK & +6 SMPT (ước tính 6 vòng tích lũy)',
    'da_plotarmor': 'Đội +10 Giáp/KP; khi xuống <50% Máu tăng lên +40 Giáp/KP',
    'da_sololeveling': 'Triển khai đúng 1 tướng: +50% Máu/SMCK/SMPT, +35% TĐĐ, +25 Giáp/KP',
    'da_strangeduet': 'Đồng minh đứng tách theo cặp đôi: +3% Chống chịu & +5% KĐST',
    'da_strangeduetii': 'Đồng minh đứng tách theo cặp đôi: +5% Chống chịu & +8% KĐST',
    'da_strangeduetiii': 'Đồng minh đứng tách theo cặp đôi: +8% Chống chịu & +14% KĐST',
    'da_sweettreats': 'Đội +16 Máu với mỗi trang bị trên toàn đội',
    'da_thatsthatespresso': 'Đội +10% Tốc đánh; sau 12s tăng lên +30% Tốc đánh',
    'da_tonsofstatsi': 'Đội +44 Máu, +4% SMCK/SMPT/TĐĐ, +4 Giáp/KP/Mana khởi đầu',
    'da_tonsofstatsii': 'Đội +88 Máu, +8% SMCK/SMPT/TĐĐ, +8 Giáp/KP/Mana khởi đầu',
    'da_twinguardians': 'Đúng 2 đồng minh ở hàng đầu: cả hai +100 Máu, +35 Giáp/KP',
    'da_verticalityi': 'Mỗi đồng minh chung tộc/hệ: +1% SMCK/SMPT, +1.5 Giáp/KP',
    'da_verticalityii': 'Mỗi đồng minh chung tộc/hệ: +2% SMCK/SMPT, +2 Giáp/KP',
    'da_verticalityiii': 'Mỗi đồng minh chung tộc/hệ: +3.5% SMCK/SMPT, +3 Giáp/KP',

    # --- Timed & Triggered Combat Augments ---
    'da_arcaneviktory': 'Giây thứ 8 và 18: Làm choáng toàn bộ đội địch 1.5s',
    'da_ascension': 'Sau 12s giao tranh: Đội nhận +35% Khuếch Đại Sát Thương',
    'da_partialascension': 'Sau 12s giao tranh: Đội nhận +20% Khuếch Đại Sát Thương',
    'da_baronslair': 'Sau 8s giao tranh: Đội +4% SMCK & +4 SMPT mỗi giây',
    'da_corrosion': 'Địch ở 2 hàng đầu mất 3 Giáp & Kháng phép mỗi 2 giây',
    'da_electrochargei': 'Nhận 4 đòn đánh: Giật 55 ST phép lên địch trong 2 ô (1s hồi)',
    'da_electrochargeii': 'Nhận 4 đòn đánh: Giật 85 ST phép lên địch trong 2 ô (1s hồi)',
    'da_healingorbsi': 'Hạ gục kẻ địch: Hồi 250 Máu cho đồng minh gần nhất',
    'da_healingorbsii': 'Hạ gục kẻ địch: Hồi 575 Máu cho đồng minh gần nhất',
    'da_soulawakening': 'Đội +1.5% SMCK/SMPT mỗi giây (10s); đủ 10 tầng gây thêm +10% ST chuẩn',
    'da_submittothepit': 'Đồng minh ở 2 hàng giữa đấu trường: +3% SMCK & +3 SMPT mỗi giây',
    'da_thedrop': 'Giây thứ 12: Đội hồi 12% Máu tối đa; địch chịu 8% Máu tối đa ST chuẩn',
    'da_thedropgold': 'Giây thứ 12: Đội hồi 16% Máu tối đa; địch chịu 12% Máu tối đa ST chuẩn',

    # --- Item-Enhancing & Support-Aura Augments ---
    'da_armedandgenerous': 'Kiếm Súng Hextech hồi thêm đồng minh thứ 2 (75% hiệu quả)',
    'da_beltoverflow': 'Mỗi Đai Khổng Lồ trên tướng cho thêm +85 Máu',
    'da_swordoverflow': 'Mỗi Kiếm B.F. trên tướng cho thêm +4% Tốc đánh',
    'da_wandoverflow': 'Mỗi Gậy Quá Khổ trên tướng cho thêm +5% Tốc đánh',
    'da_chaliceofpoweraugment': 'Hào quang Cốc Sức Mạnh (hàng sau, 2 ô cùng hàng): +25 SMPT & +1 Hồi Mana',
    'da_zekesheraldaugment': 'Hào quang Tụ Bão Zeke (hàng sau, 2 ô cùng hàng): +33% Tốc đánh',
    'da_randuinsomenaugment': 'Hào quang Khiên Randuin (hàng đầu, 1 ô xung quanh): +33 Giáp/KP',
    'da_deadlierblades': 'Chủ sở hữu Kiếm Tử Thần: +5% SMCK khởi đầu & +1% SMCK mỗi mạng',
    'da_deadliercaps': 'Chủ sở hữu Mũ Rabadon: +1 Hồi Mana & +1 SMPT mỗi mạng',
    'da_heartofsteel': 'Chủ sở hữu Trái Tim Kiên Định: +18 Máu tối đa mỗi 10s sống sót',
    'da_infinityprotection': 'Chủ sở hữu Tam Luyện Kiếm: tạo lá chắn 15% Máu cho đồng minh cùng hàng',
    'da_promisedprotection': 'Chủ sở hữu Lời Thề Hộ Vệ: +175 Máu & +20% Mana nhận từ mọi nguồn',
    'da_seraphimsstaff': 'Chủ sở hữu Quyền Trượng Thiên Thần: +2 Hồi Mana khi ≥110 SMPT',
    'da_soloplate': 'Chủ sở hữu Thú Tượng Thạch Giáp đứng 1 mình trên hàng: +17% Máu',
    'da_spiritofredemption': 'Chủ sở hữu Giáp Tâm Linh: mỗi 5s hồi 8% Máu đã mất cho đồng minh 1 ô',
    'da_thegoldendragon': 'Chủ sở hữu Giáp Đại Hãn: +600 Máu & +15% Chống chịu',
    'da_urf': 'Tướng mang Ấn (từ Xẻng/Chảo): +20% Tốc đánh & +3 Hồi Mana',
    'da_westicktogether': 'Đồng minh chung tộc/hệ với Ấn đang gắn: +25% Tốc đánh',
    'da_zzrotaugment': 'Triệu hồi 1 Bọ Hư Không tuyến đầu (1600 Máu, 90 SMCK, 45 Giáp/KP)',

    # --- Summoned Training Dummies ---
    'da_armorstand': 'Triệu hồi Hình Nhân Đỡ Đòn tuyến đầu (1400 Máu, 85 Giáp/KP)',
    'da_omelas': 'Triệu hồi Hình Nhân Hiến Tế (1500 Máu, 60% DR) hứng thay sát thương đồng minh',
    'da_pinata': 'Triệu hồi Hình Nhân Piñata tuyến đầu (1350 Máu)',
    'da_thetower': 'Triệu hồi Tòa Tháp (1800 Máu, 60 Giáp/KP) giật 5% Máu chuẩn mỗi 4s lên 3 địch',

    # --- S19 Trait-Specific Combat Augments ---
    'da_augment19_heartsteel_bigsolo': 'Bias Heartsteel nhận thêm +150% hiệu ứng thưởng Heartsteel',
    'da_augment19_heartsteel_smallsquad': 'Dưới 3 Heartsteel: tăng +125% chỉ số thưởng Heartsteel',
    'da_augment19_manager_stakeholdermeeting': 'Tướng Quản Lý +10% Máu tối đa & +50% hiệu ứng ô Quản Lý',
    'da_augment19_manager_stakeholdermeetinglate': 'Tướng Quản Lý +10% Máu tối đa & +50% hiệu ứng ô Quản Lý',
    'da_classical19_combataugment': '3 đồng minh đầu tiên ngã xuống Mê Hoặc/Choáng địch liền kề 2.5s',
    'da_demonvision19_deathbringer': 'Tướng Rock: mỗi 2 mạng nhận +15 Máu, +2% SMCK & +2 SMPT',
    'da_demonvision19_rockallnite': 'Tướng Rock: +10% SMCK/SMPT, tăng thêm +1% mỗi 2s',
    'da_ionicspark19_foreverburningbrighter': 'Tướng Ionic Spark: +8% SMCK & +8 SMPT (gồm 5% gốc + tích lũy)',
    'da_ionicspark19_lightupthesky': 'Mỗi 3s: 3 địch nhiều Máu nhất chịu (5 + số Ionic Spark)% Máu ST phép',
    'da_ionicspark19_ourheartsaligned': 'Mỗi 650 Mana tướng Ionic Spark tiêu hao: Lá chắn 10% Máu (6s)',
    'da_jazz19_digonthis': 'Tướng Jazz nhận thêm +150% Máu & KĐST từ tộc/hệ Jazz',
    'da_kda19_runningwild': '2 tướng K/DA mạnh nhất (<3 đồ) nhận +30 Máu, +15% SMCK/SMPT/TĐĐ',
    'da_pentakill19_gatheringstorm': 'Tướng Pentakill: +8 Máu mỗi lần Pentakill hành quyết kẻ địch',
    'da_truedamage19_painintopassion': 'Tướng True Damage: +50 Máu & +5% Tốc đánh (ước tính 150 Hào Nhoáng)',

    # --- S19 Hero Augments ---
    'da_annie19_heroaugment': 'Annie mạnh nhất thành Thuật Sư Phép (+25 SMPT, +15% TĐĐ; +20% Máu nếu có Tibbers)',
    'da_elise19_heroaugment': 'Elise mạnh nhất thành Sát Thủ Phép (+30 SMPT, +25% Chí mạng, +20% TĐĐ; tái cắn khi hạ gục)',
    'da_kennen19_heroaugment': 'Kennen mạnh nhất thành Sát Thủ Phép (+25 SMPT, +20% TĐĐ; chiêu thêm ST chuẩn theo mạng)',
    'da_lillia19_heroaugment': 'Lillia mạnh nhất thành Đấu Sĩ Phép (+20% Máu, +25 SMPT, +8% KĐST mỗi lần tung chiêu)',
    'da_olaf19_heroaugment': 'Olaf mạnh nhất thành Xạ Thủ (tầm 4, +20% SMCK, +15% TĐĐ, +10% SMCK mỗi lần tung chiêu)',
    'da_renekton19_heroaugment': 'Renekton mạnh nhất thành Đấu Sĩ (+25% SMCK, +25% TĐĐ, +15% Hút máu)',
    'da_sett19_heroaugment': 'Sett mạnh nhất thành Đấu Sĩ (+25% SMCK, +20% Máu; chiêu hành quyết địch <15% Máu)',
}


def classify_augment(api, desc_vi=''):
    if api in COMBAT_AUGMENT_SUMMARIES:
        return 'combat', COMBAT_AUGMENT_SUMMARIES[api]
    low = api.lower()
    if any(k in low for k in ('crown', 'circlet', 'branchingout', 'spreadingroots', 'thetraittree', 'backlineblueprint', 'frontlinefoundation', 'staroftheshow', 'managementtrack')):
        return 'emblem_grant', 'Lõi cấp Ấn/đồ/tướng ngoài trận — hãy gắn Ấn trực tiếp lên tướng trên bàn'
    return 'economy', 'Lõi kinh tế / cửa hàng / báu vật ngoài giao tranh (không đổi chỉ số trực tiếp)'


def _add_aug_hp(u, amount):
    if amount <= 0:
        return
    u.max_hp += amount
    u.hp += amount
    u.augment_bonus_hp += amount


def _is_front_row(u):
    return u.pos[1] == (4 if u.side == 0 else 3)


def _is_front_two_rows(u):
    return u.pos[1] in (4, 5) if u.side == 0 else u.pos[1] in (2, 3)


def _is_back_row(u):
    return u.pos[1] == (7 if u.side == 0 else 0)


def _is_back_two_rows(u):
    return u.pos[1] in (6, 7) if u.side == 0 else u.pos[1] in (0, 1)


def _spawn_frontline_unit(side, name, api, hp, ad, armor, mr, dr, ctx, no_attack=True, extra_state=None):
    occupied = {f.pos for f in ctx.units if f.hp > 0}
    row_pref = [4, 5, 6, 7] if side == 0 else [3, 2, 1, 0]
    col_pref = [3, 2, 4, 1, 5, 0, 6]
    spawn_pos = None
    for r in row_pref:
        for c in col_pref:
            if (c, r) not in occupied:
                spawn_pos = (c, r)
                break
        if spawn_pos is not None:
            break
    if spawn_pos is None:
        return None
    next_id = max((u.id for u in ctx.units), default=-1) + 1
    dummy = Fighter(
        id=next_id, side=side, name=name, api=api, star=1, pos=spawn_pos,
        max_hp=hp, hp=hp, ad=ad, attack_speed=0.7, armor=armor, mr=mr,
        attack_range=1, mana=0.0, max_mana=0.0, items=Counter(), role='tank',
        base_max_hp=hp, star_base_ad=max(1.0, ad), damage_reduction=dr,
        base_attack_speed=0.7,
    )
    dummy.state['is_summon'] = True
    if no_attack:
        dummy.state['no_attack'] = True
    if extra_state:
        dummy.state.update(extra_state)
    ctx.units.append(dummy)
    return dummy


def _has_emblem(u, engine):
    return any(engine.rules['items'].get(api, {}).get('emblem_trait') for api in u.items)


def _count_emblems(u, engine):
    return sum(cnt for api, cnt in u.items.items() if engine.rules['items'].get(api, {}).get('emblem_trait'))


def _strongest_by_api(side_units, api):
    cands = [u for u in side_units if u.api == api]
    if not cands:
        return None
    return max(cands, key=lambda x: (x.star, sum(x.items.values()), x.max_hp))


def on_combat_start(side, side_units, enemy_units, side_augs, side_traits_info, ctx):
    if not side_units or not side_augs:
        return
    aug_set = set(side_augs)
    engine = ctx.engine
    active_traits = side_traits_info['active'] if side_traits_info else {}
    unit_traits = side_traits_info['unit_traits'] if side_traits_info else {}

    # 1. Flat / Team / Conditional HP & Stat Augments
    if 'da_18_fourcing' in aug_set:
        four_costs = [u for u in side_units if engine.units.get(u.api, {}).get('cost') == 4]
        if four_costs:
            best4 = max(four_costs, key=lambda x: sum(x.items.values()))
            n_items = min(3, sum(best4.items.values()))
            if n_items > 0:
                for u in side_units:
                    _add_aug_hp(u, 100.0 * n_items)

    if 'da_19_rarecollection' in aug_set:
        unlocks = {u.api for u in side_units if engine.units.get(u.api, {}).get('unlock')}
        if unlocks:
            for u in side_units:
                _add_aug_hp(u, 40.0 * len(unlocks))
                u.bonus_as += 0.03 * len(unlocks)

    if 'da_battleofthebands' in aug_set:
        active_bands = sum(1 for t in active_traits if t in _BAND_TRAITS)
        if active_bands >= 2:
            for u in side_units:
                u.ad *= 1.18
                u.ap += 18.0

    if 'da_bodyguardtraining' in aug_set:
        lvl = max(5, min(10, len(side_units)))
        res = 15.0 + 2.0 * lvl
        for u in side_units:
            u.armor += res
            u.mr += res

    if 'da_boxinglessons' in aug_set:
        front_n = sum(1 for u in side_units if _is_front_two_rows(u))
        if front_n > 0:
            for u in side_units:
                _add_aug_hp(u, 30.0 * front_n)

    for api, vamp, cap in (
        ('da_celestialblessingi', 0.12, 200.0),
        ('da_celestialblessingii', 0.18, 400.0),
        ('da_celestialblessingiii', 0.25, 1000.0),
    ):
        if api in aug_set:
            for u in side_units:
                u.omnivamp += vamp
                u.state['celestial_cap'] = max(u.state.get('celestial_cap', 0.0), cap)

    if 'da_comebackstory' in aug_set:
        for u in side_units:
            _add_aug_hp(u, 160.0)
            u.bonus_as += 0.16

    for api in ('da_critquintessence', 'da_critquintessenceplus'):
        if api in aug_set:
            for u in side_units:
                u.crit = min(1.0, u.crit + 0.01)

    if 'da_crymeariver' in aug_set:
        for u in side_units:
            if u.max_mana > 0:
                u.mana_regen += 1.0

    if 'da_cyberneticimplants_gold' in aug_set:
        for u in side_units:
            if sum(u.items.values()) > 0:
                _add_aug_hp(u, 100.0)
                u.ad *= 1.15

    if 'da_cyberneticuplink_gold' in aug_set:
        for u in side_units:
            if sum(u.items.values()) > 0:
                _add_aug_hp(u, 100.0)
                if u.max_mana > 0:
                    u.mana_regen += 2.0

    if 'da_doubletrouble' in aug_set:
        api_counts = Counter(u.api for u in side_units)
        for u in side_units:
            if api_counts[u.api] == 2:
                u.ad *= 1.30
                u.ap += 30.0
                u.armor += 30.0
                u.mr += 30.0

    if 'da_earlylearnings' in aug_set:
        for u in side_units:
            mult = 2.0 if engine.units.get(u.api, {}).get('cost') == 1 else 1.0
            u.ad *= (1.0 + 0.08 * mult)
            u.ap += 8.0 * mult

    for api, base_as in (('da_fighterflight', 0.10), ('da_fighterflightii', 0.18)):
        if api in aug_set:
            for u in side_units:
                if u.role in ('fighter', 'assassin') or u.attack_range <= 2:
                    u.bonus_as += base_as
                    u.state['fighter_flight_as'] = u.state.get('fighter_flight_as', 0.0) + base_as

    if 'da_findyourcenter' in aug_set:
        center_pos = (3, 4) if side == 0 else (3, 3)
        for u in side_units:
            if u.pos == center_pos:
                _add_aug_hp(u, u.max_hp * 0.25)
                u.dmg_amp += 0.15

    if 'da_flexible' in aug_set:
        total_emb = sum(_count_emblems(u, engine) for u in side_units)
        if total_emb > 0:
            for u in side_units:
                _add_aug_hp(u, 18.0 * total_emb)

    if 'da_focusedfire' in aug_set:
        for u in side_units:
            u.ad *= 1.10

    if 'da_giantandmighty' in aug_set:
        for u in side_units:
            _add_aug_hp(u, 225.0)
            _add_aug_hp(u, u.max_hp * 0.10)

    if 'da_gildedsteel' in aug_set:
        if any(engine.units.get(u.api, {}).get('cost', 0) >= 5 for u in side_units):
            for u in side_units:
                if 1 <= engine.units.get(u.api, {}).get('cost', 0) <= 4:
                    u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * 0.92)

    for api, amp in (('da_glasscannon_silver', 0.16), ('da_glasscannon_gold', 0.25)):
        if api in aug_set:
            for u in side_units:
                if _is_back_row(u):
                    u.hp = min(u.hp, u.max_hp * 0.80)
                    u.dmg_amp += amp

    for api, res in (('da_grouphugi', 7.0), ('da_grouphugii', 10.0)):
        if api in aug_set:
            for u in side_units:
                adj = sum(1 for a in side_units if a is not u and distance(u.pos, a.pos) == 1)
                if adj > 0:
                    u.armor += res * adj
                    u.mr += res * adj

    if 'da_holdtheline' in aug_set:
        front_row_n = sum(1 for u in side_units if _is_front_row(u))
        if front_row_n > 0:
            for u in side_units:
                if _is_back_two_rows(u):
                    u.ad *= (1.0 + 0.11 * front_row_n)
                    u.ap += 11.0 * front_row_n

    if 'da_investmentstrategyi' in aug_set:
        for u in side_units:
            _add_aug_hp(u, 120.0)
    if 'da_investmentstrategy' in aug_set:
        for u in side_units:
            _add_aug_hp(u, 150.0)

    if 'da_itsmebaby' in aug_set:
        corner = (6, 7) if side == 0 else (0, 0)
        for u in side_units:
            if u.pos == corner:
                u.dmg_amp += 0.15
                u.bonus_as += 0.15

    for api, cc, cd in (('da_jeweledlotus_i', 0.15, 0.0), ('da_jeweledlotus_ii', 0.25, 0.10)):
        if api in aug_set:
            for u in side_units:
                already_prec = (
                    u.items['DA_JeweledGauntlet'] + u.items['DA_InfinityEdge']
                    + u.items['DA_JeweledGauntletRadiant'] + u.items['DA_InfinityEdgeRadiant']
                ) > 0 or u.state.get('trait_precision') or u.state.get('aug_precision')
                u.crit = min(1.0, u.crit + cc)
                u.crit_multiplier += cd + (0.10 if already_prec else 0.0)
                u.state['aug_precision'] = True

    if 'da_lategamescaling' in aug_set:
        for u in side_units:
            if engine.units.get(u.api, {}).get('cost', 0) >= 5:
                _add_aug_hp(u, u.max_hp * 0.12)
                u.bonus_as += 0.12

    if 'da_legionofthrees' in aug_set:
        for u in side_units:
            if engine.units.get(u.api, {}).get('cost') == 3 or _has_emblem(u, engine):
                _add_aug_hp(u, 150.0)
                u.bonus_as += 0.12

    if 'da_madscience' in aug_set:
        for u in side_units:
            if ctx.rng.random() < 0.5:
                _add_aug_hp(u, u.max_hp * 0.12)
                u.ad *= 1.20
                u.ap += 20.0
            else:
                u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * 0.89)
                u.bonus_as += 0.20

    for api, res in (('da_makeshiftarmori', 30.0), ('da_makeshiftarmorii', 50.0)):
        if api in aug_set:
            for u in side_units:
                if sum(u.items.values()) == 0:
                    u.armor += res
                    u.mr += res

    if 'da_noscoutnopivot' in aug_set:
        for u in side_units:
            _add_aug_hp(u, u.max_hp * 0.06)
            u.ad *= 1.06
            u.ap += 6.0

    if 'da_plotarmor' in aug_set:
        for u in side_units:
            u.armor += 10.0
            u.mr += 10.0

    if 'da_sololeveling' in aug_set and len(side_units) == 1:
        u = side_units[0]
        _add_aug_hp(u, u.max_hp * 0.50)
        u.ad *= 1.50
        u.ap += 50.0
        u.bonus_as += 0.35
        u.armor += 25.0
        u.mr += 25.0

    for api, dr, amp in (
        ('da_strangeduet', 0.03, 0.05),
        ('da_strangeduetii', 0.05, 0.08),
        ('da_strangeduetiii', 0.08, 0.14),
    ):
        if api in aug_set:
            neighbors = {u.id: [a for a in side_units if a is not u and distance(u.pos, a.pos) == 1] for u in side_units}
            for u in side_units:
                if len(neighbors[u.id]) == 1 and len(neighbors[neighbors[u.id][0].id]) == 1:
                    u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * (1.0 - dr))
                    u.dmg_amp += amp

    if 'da_sweettreats' in aug_set:
        total_items = sum(sum(u.items.values()) for u in side_units)
        if total_items > 0:
            for u in side_units:
                _add_aug_hp(u, 16.0 * total_items)

    if 'da_thatsthatespresso' in aug_set:
        for u in side_units:
            u.bonus_as += 0.10

    for api, hp_g, pct, flat in (
        ('da_tonsofstatsi', 44.0, 0.04, 4.0),
        ('da_tonsofstatsii', 88.0, 0.08, 8.0),
    ):
        if api in aug_set:
            for u in side_units:
                _add_aug_hp(u, hp_g)
                u.ad *= (1.0 + pct)
                u.ap += flat
                u.armor += flat
                u.mr += flat
                u.bonus_as += pct
                if u.max_mana > 0:
                    u.mana = min(u.max_mana, u.mana + flat)
                    u.start_mana = u.mana

    if 'da_twinguardians' in aug_set:
        front = [u for u in side_units if _is_front_row(u)]
        if len(front) == 2:
            for u in front:
                _add_aug_hp(u, 100.0)
                u.armor += 35.0
                u.mr += 35.0

    for api, dmg_pct, res in (
        ('da_verticalityi', 0.01, 1.5),
        ('da_verticalityii', 0.02, 2.0),
        ('da_verticalityiii', 0.035, 3.0),
    ):
        if api in aug_set and unit_traits:
            for u in side_units:
                my_t = unit_traits.get(u.id, set())
                shared = sum(1 for a in side_units if a is not u and (my_t & unit_traits.get(a.id, set())))
                if shared > 0:
                    u.ad *= (1.0 + dmg_pct * shared)
                    u.ap += (dmg_pct * 100.0) * shared
                    u.armor += res * shared
                    u.mr += res * shared

    # 2. Item-Enhancing & Support-Aura Augments
    if 'da_beltoverflow' in aug_set:
        for u in side_units:
            if u.items['DA_GiantsBelt']:
                _add_aug_hp(u, 85.0 * u.items['DA_GiantsBelt'])
    if 'da_swordoverflow' in aug_set:
        for u in side_units:
            if u.items['DA_BFSword']:
                u.bonus_as += 0.04 * u.items['DA_BFSword']
    if 'da_wandoverflow' in aug_set:
        for u in side_units:
            if u.items['DA_NeedlesslyLargeRod']:
                u.bonus_as += 0.05 * u.items['DA_NeedlesslyLargeRod']

    if 'da_chaliceofpoweraugment' in aug_set:
        back = [u for u in side_units if _is_back_two_rows(u)] or side_units
        carrier = max(back, key=lambda x: (x.ap, x.max_mana, x.star))
        for u in side_units:
            if u.pos[1] == carrier.pos[1] and abs(u.pos[0] - carrier.pos[0]) <= 2:
                u.ap += 25.0
                if u.max_mana > 0:
                    u.mana_regen += 1.0

    if 'da_zekesheraldaugment' in aug_set:
        back = [u for u in side_units if _is_back_two_rows(u)] or side_units
        carrier = max(back, key=lambda x: (x.ad, x.base_attack_speed, x.star))
        for u in side_units:
            if u.pos[1] == carrier.pos[1] and abs(u.pos[0] - carrier.pos[0]) <= 2:
                u.bonus_as += 0.33

    if 'da_randuinsomenaugment' in aug_set:
        front = [u for u in side_units if _is_front_two_rows(u)] or side_units
        carrier = max(front, key=lambda x: (x.max_hp, x.armor))
        for u in side_units:
            if distance(u.pos, carrier.pos) <= 1:
                u.armor += 33.0
                u.mr += 33.0

    if 'da_deadlierblades' in aug_set:
        for u in side_units:
            if u.items['DA_Deathblade'] or u.items['DA_DeathbladeRadiant']:
                u.ad *= 1.05

    if 'da_deadliercaps' in aug_set:
        for u in side_units:
            if (u.items['DA_RabadonsDeathcap'] or u.items['DA_RabadonsDeathcapRadiant']) and u.max_mana > 0:
                u.mana_regen += 1.0

    if 'da_infinityprotection' in aug_set:
        for u in side_units:
            if u.items['DA_Artifact_TrinityForce']:
                for ally in side_units:
                    if ally.pos[1] == u.pos[1]:
                        ctx.shield(ally, u.max_hp * 0.15, 10.0, u)
                        ctx.mark('item_shield', ally)

    if 'da_promisedprotection' in aug_set:
        for u in side_units:
            cnt = u.items['DA_ProtectorsVow'] + u.items['DA_ProtectorsVowRadiant']
            if cnt > 0:
                _add_aug_hp(u, 175.0 * cnt)
                u.state['promised_mana_mult'] = 0.20 * cnt

    if 'da_soloplate' in aug_set:
        row_counts = Counter(u.pos[1] for u in side_units)
        for u in side_units:
            if (u.items['DA_GargoyleStoneplate'] or u.items['DA_GargoyleStoneplate_Radiant']) and row_counts[u.pos[1]] == 1:
                _add_aug_hp(u, u.max_hp * 0.17)

    if 'da_thegoldendragon' in aug_set:
        for u in side_units:
            if u.items['DA_Artifact_MogulsMail']:
                _add_aug_hp(u, 600.0)
                u.damage_reduction = min(0.85, 1.0 - (1.0 - u.damage_reduction) * 0.85)

    if 'da_urf' in aug_set:
        for u in side_units:
            if _has_emblem(u, engine):
                u.bonus_as += 0.20
                if u.max_mana > 0:
                    u.mana_regen += 3.0

    if 'da_westicktogether' in aug_set and unit_traits:
        emb_traits = set()
        for u in side_units:
            for item_api in u.items:
                et = engine.rules['items'].get(item_api, {}).get('emblem_trait')
                if et:
                    emb_traits.add(et)
        if emb_traits:
            for u in side_units:
                if unit_traits.get(u.id, set()) & emb_traits:
                    u.bonus_as += 0.25

    # 3. Summons / Dummies
    if 'da_zzrotaugment' in aug_set:
        _spawn_frontline_unit(side, "Bọ Hư Không (Zz'rot)", 'DA_Summon_Voidspawn', 1600.0, 90.0, 45.0, 45.0, 0.0, ctx, no_attack=False)
    if 'da_armorstand' in aug_set:
        _spawn_frontline_unit(side, 'Hình Nhân Đỡ Đòn', 'DA_Summon_ArmorStand', 1400.0, 0.0, 85.0, 85.0, 0.0, ctx, no_attack=True)
    if 'da_omelas' in aug_set:
        d = _spawn_frontline_unit(side, 'Hình Nhân Hiến Tế', 'DA_Summon_Omelas', 1500.0, 0.0, 40.0, 40.0, 0.60, ctx, no_attack=True, extra_state={'omelas_dummy': True})
        if d is not None:
            for u in side_units:
                u.state['omelas_dummy_id'] = d.id
    if 'da_pinata' in aug_set:
        _spawn_frontline_unit(side, 'Hình Nhân Piñata', 'DA_Summon_Pinata', 1350.0, 0.0, 35.0, 35.0, 0.0, ctx, no_attack=True)
    if 'da_thetower' in aug_set:
        _spawn_frontline_unit(side, 'Tòa Tháp', 'DA_Summon_Tower', 1800.0, 0.0, 60.0, 60.0, 0.0, ctx, no_attack=True, extra_state={'tower_dummy': True})

    # 4. S19 Trait-Specific Combat Augments
    if 'da_augment19_manager_stakeholdermeeting' in aug_set or 'da_augment19_manager_stakeholdermeetinglate' in aug_set:
        for u in side_units:
            if 'DA_Manager19' in unit_traits.get(u.id, ()):
                _add_aug_hp(u, u.max_hp * 0.10)
                u.dmg_amp += 0.03

    if 'da_demonvision19_rockallnite' in aug_set:
        for u in side_units:
            if 'DA_DemonVision19' in unit_traits.get(u.id, ()):
                u.ad *= 1.10
                u.ap += 10.0

    if 'da_ionicspark19_foreverburningbrighter' in aug_set:
        for u in side_units:
            if 'DA_IonicSpark19' in unit_traits.get(u.id, ()):
                u.ad *= 1.08
                u.ap += 8.0

    if 'da_jazz19_digonthis' in aug_set and 'DA_Jazz19' in active_traits:
        bp = active_traits['DA_Jazz19']
        trait_rules = engine.rules.get('traits', {})
        non_unique = sum(1 for api in active_traits if not trait_rules.get(api, {}).get('unique', False))
        hp_per = {2: 0.015, 3: 0.025, 4: 0.03}[bp] * 1.50
        amp_per = {2: 0.01, 3: 0.015, 4: 0.02}[bp] * 1.50
        for u in side_units:
            if 'DA_Jazz19' in unit_traits.get(u.id, ()):
                _add_aug_hp(u, u.base_max_hp * hp_per * non_unique)
                u.dmg_amp += amp_per * non_unique

    if 'da_kda19_runningwild' in aug_set:
        kdas = [u for u in side_units if 'DA_KDA19' in unit_traits.get(u.id, ()) and sum(u.items.values()) < 3]
        kdas.sort(key=lambda x: (x.star, engine.units.get(x.api, {}).get('cost', 1), sum(x.items.values())), reverse=True)
        for u in kdas[:2]:
            _add_aug_hp(u, 30.0)
            u.ad *= 1.15
            u.ap += 15.0
            u.bonus_as += 0.15

    if 'da_truedamage19_painintopassion' in aug_set:
        for u in side_units:
            if 'DA_TrueDamage19' in unit_traits.get(u.id, ()):
                _add_aug_hp(u, 50.0)
                u.bonus_as += 0.05

    # Heartsteel trait-augment amplifiers (Big Solo & Small Squad)
    if 'DA_Heartsteel19' in active_traits:
        hs_units = [u for u in side_units if 'DA_Heartsteel19' in unit_traits.get(u.id, ())]
        hs_apis = {u.api for u in hs_units}
        if 'da_augment19_heartsteel_bigsolo' in aug_set:
            for u in hs_units:
                if u.state.get('heartsteel_bias'):
                    _apply_extra_hs(u, hs_apis, 1.50)
        if 'da_augment19_heartsteel_smallsquad' in aug_set and 0 < len(hs_units) < 3:
            for u in hs_units:
                _apply_extra_hs(u, hs_apis, 1.25)

    # 5. S19 Hero Augments
    if 'da_annie19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Annie19')
        if u:
            u.ap += 25.0
            u.bonus_as += 0.15
            if any(a.api == 'DA_Tibbers19' for a in side_units):
                _add_aug_hp(u, u.max_hp * 0.20)
    if 'da_elise19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Elise19')
        if u:
            u.ap += 30.0
            u.crit = min(1.0, u.crit + 0.25)
            u.bonus_as += 0.20
            u.state['elise_hero'] = True
    if 'da_kennen19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Kennen19')
        if u:
            u.ap += 25.0
            u.bonus_as += 0.20
            u.state['kennen_hero'] = True
            u.state['kennen_hero_stacks'] = 2
    if 'da_lillia19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Lillia19')
        if u:
            _add_aug_hp(u, u.max_hp * 0.20)
            u.ap += 25.0
            u.state['lillia_hero'] = True
    if 'da_olaf19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Olaf19')
        if u:
            u.attack_range = max(4, u.attack_range)
            u.ad *= 1.20
            u.bonus_as += 0.15
            u.state['olaf_hero'] = True
    if 'da_renekton19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Renekton19')
        if u:
            u.ad *= 1.25
            u.bonus_as += 0.25
            u.omnivamp += 0.15
    if 'da_sett19_heroaugment' in aug_set:
        u = _strongest_by_api(side_units, 'DA_Sett19')
        if u:
            _add_aug_hp(u, u.max_hp * 0.20)
            u.ad *= 1.25
            u.state['sett_hero'] = True


def _apply_extra_hs(u, hs_apis, scale):
    if 'DA_Sett19' in hs_apis:
        _add_aug_hp(u, 75.0 * scale)
    if 'DA_Kayn19' in hs_apis:
        u.ad *= (1.0 + 0.07 * scale)
    if 'DA_Ezreal19' in hs_apis:
        u.crit = min(1.0, u.crit + 0.10 * scale)
    if 'DA_KSante19' in hs_apis:
        u.armor += 8.0 * scale
        u.mr += 8.0 * scale
    if 'DA_Alune19' in hs_apis:
        u.ap += 7.0 * scale
    if 'DA_Yone19' in hs_apis:
        u.omnivamp += 0.05 * scale
    if 'DA_Aphelios19' in hs_apis:
        u.bonus_as += 0.06 * scale


def on_second(side, side_units, side_augs, side_traits_info, ctx):
    if not side_augs:
        return
    living = [u for u in side_units if u.hp > 0]
    if not living:
        return
    aug_set = set(side_augs)
    sec = int(round(ctx.now))
    unit_traits = side_traits_info['unit_traits'] if side_traits_info else {}

    # Arcane Viktor-y: stun enemies 1.5s at 8s and 18s
    if 'da_arcaneviktory' in aug_set and sec in (8, 18):
        enemies = ctx.alive(1 - side)
        for e in enemies:
            if not e.unstoppable and ctx.now + EPS >= e.state.get('qss_until', 0.0):
                e.stunned_until = max(e.stunned_until, round(ctx.now + 1.5, 6))
        if enemies:
            ctx.mark('aura', living[0], radius=5)

    # Ascension / Partial Ascension at 12s
    if sec == 12:
        if 'da_ascension' in aug_set:
            for u in living:
                u.dmg_amp += 0.35
            ctx.mark('aura', living[0], radius=4)
        if 'da_partialascension' in aug_set:
            for u in living:
                u.dmg_amp += 0.20
            ctx.mark('aura', living[0], radius=4)
        if 'da_crymeariver' in aug_set:
            for u in living:
                if u.max_mana > 0:
                    u.mana_regen += 2.0
        if 'da_thatsthatespresso' in aug_set:
            for u in living:
                u.bonus_as += 0.20
        for api, h_pct, d_pct in (('da_thedrop', 0.12, 0.08), ('da_thedropgold', 0.16, 0.12)):
            if api in aug_set:
                for u in living:
                    ctx.heal(u, u.max_hp * h_pct)
                for e in ctx.alive(1 - side):
                    ctx.hit(living[0], e, e.max_hp * d_pct, 'true', attack=False)
                ctx.mark('aura', living[0], radius=5)

    # Baron's Lair: after 8s, +4% AD & +4 AP per second
    if 'da_baronslair' in aug_set and sec >= 8:
        for u in living:
            u.ad += u.star_base_ad * 0.04
            u.ap += 4.0

    # Focused Fire: every 5s +4% AD
    if 'da_focusedfire' in aug_set and sec % 5 == 0:
        for u in living:
            u.ad += u.star_base_ad * 0.04

    # Corrosion: enemies in their front 2 rows lose 3 Armor & MR every 2s
    if 'da_corrosion' in aug_set and sec % 2 == 0:
        for e in ctx.alive(1 - side):
            if _is_front_two_rows(e):
                e.flat_armor_shred += 3.0
                e.flat_mr_shred += 3.0

    # Soul Awakening: +1.5% AD & +1.5 AP/s for 10s; at 10s enable +10% bonus true dmg
    if 'da_soulawakening' in aug_set and 1 <= sec <= 10:
        for u in living:
            u.ad += u.star_base_ad * 0.015
            u.ap += 1.5
            if sec == 10:
                u.state['soul_awakening_max'] = True

    # Submit to the Pit: units in middle 4 rows (canvas rows 2..5) gain +3% AD & +3 AP/s
    if 'da_submittothepit' in aug_set:
        for u in living:
            if u.pos[1] in (2, 3, 4, 5):
                u.ad += u.star_base_ad * 0.03
                u.ap += 3.0

    # Heart of Steel: Steadfast Heart holders +18 HP every 10s
    if 'da_heartofsteel' in aug_set and sec % 10 == 0:
        for u in living:
            if u.items['DA_SteadfastHeart'] or u.items['DA_SteadfastHeartRadiant']:
                _add_aug_hp(u, 18.0)

    # Seraphim's Staff: Archangel's Staff holder gains +2 mana regen when AP >= 110
    if 'da_seraphimsstaff' in aug_set:
        for u in living:
            if (u.items['DA_ArchangelsStaff'] or u.items['DA_ArchangelsStaffRadiant']) and u.ap >= 110.0 and not u.state.get('seraphim_active'):
                u.state['seraphim_active'] = True
                if u.max_mana > 0:
                    u.mana_regen += 2.0

    # Spirit of Redemption: Spirit Visage holders heal allies within 1 hex 8% missing HP every 5s
    if 'da_spiritofredemption' in aug_set and sec % 5 == 0:
        for u in living:
            if u.items['DA_SpiritVisage'] or u.items['DA_SpiritVisageRadiant']:
                for ally in ctx.nearby(u.pos, side, 1):
                    ctx.heal(ally, (ally.max_hp - ally.hp) * 0.08)
                ctx.mark('item_heal', u)

    # The Tower dummy: every 4s zap 3 nearest enemies for 5% max HP true damage
    if 'da_thetower' in aug_set and sec % 4 == 0:
        tower = next((u for u in living if u.state.get('tower_dummy')), None)
        if tower:
            for e in ctx.nearest(tower.pos, ctx.alive(1 - side), 3):
                ctx.hit(tower, e, e.max_hp * 0.05, 'true', attack=False)
                ctx.mark('item_zap', tower, e)

    # Rock All Nite: every 2s Rock units gain +1% AD & +1 AP
    if 'da_demonvision19_rockallnite' in aug_set and sec % 2 == 0:
        for u in living:
            if 'DA_DemonVision19' in unit_traits.get(u.id, ()):
                u.ad += u.star_base_ad * 0.01
                u.ap += 1.0

    # Ionic Spark Light Up the Sky: every 3s 3 highest-HP enemies take (5 + count)% max HP magic dmg
    if 'da_ionicspark19_lightupthesky' in aug_set and sec % 3 == 0:
        ionic_n = sum(1 for u in side_units if 'DA_IonicSpark19' in unit_traits.get(u.id, ()))
        pct = (5.0 + ionic_n) / 100.0
        enemies = sorted(ctx.alive(1 - side), key=lambda e: e.hp, reverse=True)[:3]
        for e in enemies:
            ctx.hit(living[0], e, e.max_hp * pct, 'magic', attack=False)
            ctx.mark('item_zap', living[0], e)


def on_cast(u, target, spent_mana, side_augs, side_traits_info, ctx):
    if not side_augs:
        return
    aug_set = set(side_augs)
    unit_traits = side_traits_info['unit_traits'] if side_traits_info else {}

    # Ionic Spark Our Hearts Aligned: every 650 total mana spent -> 10% max HP shield (6s)
    if 'da_ionicspark19_ourheartsaligned' in aug_set and spent_mana > 0 and 'DA_IonicSpark19' in unit_traits.get(u.id, ()):
        st = side_traits_info['state']
        acc = st.get('ionic_mana_pool', 0.0) + spent_mana
        while acc >= 650.0:
            acc -= 650.0
            for ally in ctx.alive(u.side):
                if 'DA_IonicSpark19' in unit_traits.get(ally.id, ()):
                    ctx.shield(ally, ally.max_hp * 0.10, 6.0, u)
                    ctx.mark('item_shield', ally)
        st['ionic_mana_pool'] = acc

    # Hero augment cast scaling
    if u.state.get('lillia_hero'):
        u.dmg_amp += 0.08
    if u.state.get('olaf_hero'):
        u.ad += u.star_base_ad * 0.10
    if u.state.get('kennen_hero') and target and target.hp > 0:
        bonus_true = 35.0 * u.state.get('kennen_hero_stacks', 2)
        ctx.hit(u, target, bonus_true, 'true', attack=False)
    if u.state.get('sett_hero') and target and target.hp > 0 and target.hp <= target.max_hp * 0.15:
        ctx.hit(u, target, target.hp * 2.0, 'true', attack=False)
        ctx.mark('item_execute', u, target)


def dynamic_as_bonus(u, side_augs):
    ff = u.state.get('fighter_flight_as', 0.0)
    if ff > 0 and u.hp < u.max_hp * 0.50:
        return ff
    return 0.0


def redirect_damage(target, amount, tgt_augs, ctx):
    """Omelas Sacrifice Dummy absorbs 100% of damage dealt to living allies."""
    if not tgt_augs or 'da_omelas' not in tgt_augs or target.state.get('omelas_dummy'):
        return target, amount
    dummy_id = target.state.get('omelas_dummy_id')
    if dummy_id is None:
        return target, amount
    dummy = next((u for u in ctx.alive(target.side) if u.id == dummy_id), None)
    if dummy and dummy.hp > 0:
        # Apply dummy's own 60% DR on redirected damage
        return dummy, amount * (1.0 - dummy.damage_reduction)
    return target, amount


def on_heal_overflow(u, overflow, ctx):
    cap = u.state.get('celestial_cap', 0.0)
    if cap > 0 and overflow > 0:
        cur_sh = sum(s[0] for s in u.shields)
        room = max(0.0, cap - cur_sh)
        if room > 0:
            ctx.shield(u, min(overflow, room), 5.0, u)


def on_damage_resolved(source, target, dealt, kind, attack, meta, src_augs, tgt_augs, ctx):
    if dealt <= 0:
        return

    # Soul Awakening max stacks: +10% bonus true damage
    if source.state.get('soul_awakening_max') and not meta.get('aug_bonus') and target.hp > 0:
        ctx.hit(source, target, dealt * 0.10, 'true', attack=False, aug_bonus=True)

    # Armed & Generous: Hextech Gunblade heals a 2nd ally for 75%
    if src_augs and 'da_armedandgenerous' in src_augs and source.items['DA_HextechGunblade']:
        allies = sorted(ctx.allies(source, include_self=True), key=lambda a: a.hp / max(1.0, a.max_hp))
        if len(allies) >= 2:
            ctx.heal(allies[1], dealt * 0.20 * 0.75 * source.items['DA_HextechGunblade'])

    # Plot Armor: below 50% HP, increase bonus resists from +10 to +40 (+30 extra)
    if tgt_augs and 'da_plotarmor' in tgt_augs and target.hp > 0 and target.hp <= target.max_hp * 0.50 and not target.state.get('plotarmor_triggered'):
        target.state['plotarmor_triggered'] = True
        target.armor += 30.0
        target.mr += 30.0

    # Electrocharge I / II: every 4 basic attacks taken -> zap nearby enemies (1s cd)
    if attack and tgt_augs:
        dmg = 85.0 if 'da_electrochargeii' in tgt_augs else (55.0 if 'da_electrochargei' in tgt_augs else 0.0)
        if dmg > 0:
            hits = target.state.get('electro_hits', 0) + 1
            target.state['electro_hits'] = hits
            if hits % 4 == 0 and ctx.now + EPS >= target.state.get('electro_cd', 0.0):
                target.state['electro_cd'] = round(ctx.now + 1.0, 6)
                for e in ctx.nearby(target.pos, 1 - target.side, 2):
                    ctx.hit(target, e, dmg, 'magic', attack=False, aug_bonus=True)
                    ctx.mark('item_zap', target, e)


def on_kill(source, victim, src_augs, tgt_augs, src_traits_info, tgt_traits_info, ctx):
    # Healing Orbs I / II
    if src_augs:
        heal_amt = 575.0 if 'da_healingorbsii' in src_augs else (250.0 if 'da_healingorbsi' in src_augs else 0.0)
        if heal_amt > 0:
            allies = ctx.alive(source.side)
            if allies:
                near = ctx.nearest(victim.pos, allies, 1)[0]
                ctx.heal(near, heal_amt)
                ctx.mark('item_heal', victim, near)

        # Deadlier Blades / Caps
        if 'da_deadlierblades' in src_augs and (source.items['DA_Deathblade'] or source.items['DA_DeathbladeRadiant']):
            source.ad += source.star_base_ad * 0.01
        if 'da_deadliercaps' in src_augs and (source.items['DA_RabadonsDeathcap'] or source.items['DA_RabadonsDeathcapRadiant']):
            source.ap += 1.0

        # Demonvision Deathbringer: every 2 Rock kills -> +15 HP, +2% AD & +2 AP
        if 'da_demonvision19_deathbringer' in src_augs and src_traits_info:
            if 'DA_DemonVision19' in src_traits_info['unit_traits'].get(source.id, ()):
                st = src_traits_info['state']
                kills = st.get('rock_aug_kills', 0) + 1
                st['rock_aug_kills'] = kills
                if kills % 2 == 0:
                    for ally in ctx.alive(source.side):
                        if 'DA_DemonVision19' in src_traits_info['unit_traits'].get(ally.id, ()):
                            _add_aug_hp(ally, 15.0)
                            ally.ad += ally.star_base_ad * 0.02
                            ally.ap += 2.0

        # Pentakill Gathering Storm: on execute/kill while Pentakill active -> +8 HP
        if 'da_pentakill19_gatheringstorm' in src_augs and src_traits_info and 'DA_Pentakill19' in src_traits_info['active']:
            for ally in ctx.alive(source.side):
                if 'DA_Pentakill19' in src_traits_info['unit_traits'].get(ally.id, ()):
                    _add_aug_hp(ally, 8.0)

    # Hero augment kill procs
    if source.state.get('elise_hero'):
        enemies = ctx.alive(1 - source.side)
        if enemies:
            low = ctx.lowest_hp_ratio(enemies)
            if low:
                ctx.hit(source, low, ctx.ap(source, 1) * 1.15, 'magic', attack=False, aug_bonus=True)
                ctx.mark('web', source, low)
    if source.state.get('kennen_hero'):
        source.state['kennen_hero_stacks'] = source.state.get('kennen_hero_stacks', 2) + 1

    # Classical Combat Augment: first 3 allies to die charm/stun adjacent enemies 2.5s
    if tgt_augs and 'da_classical19_combataugment' in tgt_augs and tgt_traits_info:
        st = tgt_traits_info['state']
        statues = st.get('classical_statues', 0)
        if statues < 3:
            st['classical_statues'] = statues + 1
            for e in ctx.nearby(victim.pos, 1 - victim.side, 1):
                e.charmed_until = max(e.charmed_until, round(ctx.now + 2.5, 6))
                if not e.unstoppable and ctx.now + EPS >= e.state.get('qss_until', 0.0):
                    e.stunned_until = max(e.stunned_until, round(ctx.now + 1.5, 6))
            ctx.mark('aura', victim, radius=1)
