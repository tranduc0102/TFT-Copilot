"""Local, explicit S19 experimental combat model. Never a live probability API.

The basic mode deliberately has no abilities. The skills mode runs the
registered experimental handler for every champion; neither mode applies traits
or augments. No opaque legacy fallbacks and no model/network calls.
"""
import hashlib
import json
import math
import random
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EPS = 1e-9
_SPECIAL_MANA_APIS = {'DA_Gnar19', 'DA_Jhin19', 'DA_Smeech19'}


class Cancelled(Exception):
    pass


def distance(a, b):
    def axial(p):
        col, row = p
        return col - (row - (row & 1)) // 2, row
    a, b = axial(a), axial(b)
    q, r = a[0] - b[0], a[1] - b[1]
    return max(abs(q), abs(r), abs(q + r))


NEIGHBORS = {(c, r): [(x, y) for y in range(8) for x in range(7)
                       if distance((c, r), (x, y)) == 1]
             for r in range(8) for c in range(7)}


def _to_cube(pos):
    col, row = pos
    q = col - (row - (row & 1)) // 2
    return q, -q - row, row


def _from_cube(q, row):
    return q + (row - (row & 1)) // 2, row


def _round_cube(v):
    rounded = [round(x) for x in v]
    largest = max(range(3), key=lambda j: abs(rounded[j] - v[j]))
    rounded[largest] = -sum(rounded[j] for j in range(3) if j != largest)
    return rounded


def hex_line(start, end):
    """Center-to-center hex ray. Does not model continuous projectile width."""
    a, b = _to_cube(start), _to_cube(end)
    steps = distance(start, end)
    if not steps:
        return [start]
    result = []
    for i in range(steps + 1):
        v = [a[j] + (b[j] - a[j]) * i / steps for j in range(3)]
        q, _, row = _round_cube(v)
        result.append(_from_cube(q, row))
    return result


def hex_ray(start, towards, length=2):
    """Hex ray of fixed length starting after `start` toward `towards`."""
    if start == towards:
        return [start]
    a, b = _to_cube(start), _to_cube(towards)
    steps = distance(start, towards)
    cells = []
    for i in range(1, length + 1):
        v = [a[j] + (b[j] - a[j]) * i / steps for j in range(3)]
        q, _, row = _round_cube(v)
        cell = _from_cube(q, row)
        if 0 <= cell[0] < 7 and 0 <= cell[1] < 8 and cell not in cells:
            cells.append(cell)
    return cells


def _hex_pixel(pos):
    col, row = pos
    return col + 0.5 * (row & 1), row * 0.8660254037844386


def hex_cone(start, towards, radius=2):
    """Approximate 90-degree cone of hex cells from `start` toward `towards`."""
    if start == towards:
        return [start]
    sx, sy = _hex_pixel(start)
    tx, ty = _hex_pixel(towards)
    dx, dy = tx - sx, ty - sy
    norm = math.hypot(dx, dy) or 1.0
    dx /= norm
    dy /= norm
    cells = []
    for row in range(8):
        for col in range(7):
            cell = (col, row)
            d = distance(start, cell)
            if not 1 <= d <= radius:
                continue
            if cell == towards:
                cells.append(cell)
                continue
            cx, cy = _hex_pixel(cell)
            vx, vy = cx - sx, cy - sy
            vnorm = math.hypot(vx, vy) or 1.0
            if (vx * dx + vy * dy) / vnorm >= 0.45:
                cells.append(cell)
    return cells


def first_intercept(start, target, enemies):
    ray = hex_line(start, target.pos)[1:]
    occupied = {enemy.pos: enemy for enemy in enemies if enemy.hp > 0}
    return next((occupied[cell] for cell in ray if cell in occupied), target)


def resistance_multiplier(value):
    return 100 / (100 + value) if value >= 0 else 2 - 100 / (100 - value)


@dataclass
class Fighter:
    id: int
    side: int
    name: str
    api: str
    star: int
    pos: tuple
    max_hp: float
    hp: float
    ad: float
    attack_speed: float
    armor: float
    mr: float
    attack_range: int
    mana: float
    max_mana: float
    items: Counter
    role: str
    base_max_hp: float = 0.0
    item_bonus_hp: float = 0.0
    trait_bonus_hp: float = 0.0
    augment_bonus_hp: float = 0.0
    passive_bonus_hp: float = 0.0
    skill_bonus_hp: float = 0.0
    star_base_ad: float = 1.0
    start_mana: float = 0.0
    ap: float = 100.0
    crit: float = 0.25
    crit_multiplier: float = 1.4
    mana_regen: float = 0.0
    damage_reduction: float = 0.0
    omnivamp: float = 0.0
    dmg_amp: float = 0.0
    base_attack_speed: float = 1.0
    item_as_pct: float = 0.0
    bonus_as: float = 0.0
    attack_at: float = 0.0
    move_at: float = 0.0
    locked_until: float = 0.0
    mana_locked_until: float = 0.0
    stunned_until: float = 0.0
    weaken_until: float = 0.0
    chill_until: float = 0.0
    wound_until: float = 0.0
    burn_until: float = 0.0
    burn_source: object = None
    charmed_until: float = 0.0
    vulnerable_until: float = 0.0
    armor_shred_until: float = 0.0
    mr_shred_until: float = 0.0
    flat_armor_shred: float = 0.0
    flat_mr_shred: float = 0.0
    temp_range_until: float = 0.0
    untargetable_until: float = 0.0
    unstoppable: bool = False
    target: object = None
    attacks: int = 0
    casts: int = 0
    damage: float = 0.0
    healing: float = 0.0
    shielding: float = 0.0
    shields: list = field(default_factory=list)
    temp_as: list = field(default_factory=list)
    temp_dr: list = field(default_factory=list)
    temp_hp_buffs: list = field(default_factory=list)
    state: dict = field(default_factory=dict)


class CombatContext:
    def __init__(self, engine, units, rng, mode, record, events, pending, effects):
        self.engine = engine
        self.units = units
        self.rng = rng
        self.mode = mode
        self.record = record
        self.events = events
        self.pending = pending
        self.effects = effects
        self.now = 0.0

    def alive(self, side=None):
        return [u for u in self.units if u.hp > 0 and (side is None or u.side == side)]

    def enemies(self, u):
        return self.alive(1 - u.side)

    def allies(self, u, include_self=True):
        return [a for a in self.alive(u.side) if include_self or a is not u]

    def nearby(self, center_pos, side, radius=1):
        return [f for f in self.alive(side) if distance(f.pos, center_pos) <= radius]

    def nearest(self, pos, pool, count=1):
        if not pool:
            return []
        ordered = sorted(pool, key=lambda e: (distance(pos, e.pos), self.rng.random()))
        return ordered[:count]

    def farthest(self, u, pool):
        if not pool:
            return None
        far = max(distance(u.pos, e.pos) for e in pool)
        return self.rng.choice([e for e in pool if distance(u.pos, e.pos) == far])

    def highest_damage(self, pool):
        if not pool:
            return None
        most = max(e.damage for e in pool)
        return self.rng.choice([e for e in pool if e.damage == most])

    def lowest_hp_ratio(self, pool):
        if not pool:
            return None
        return min(pool, key=lambda a: (a.hp / max(1.0, a.max_hp), self.rng.random()))

    def best_cluster(self, pool, radius=1):
        if not pool:
            return None
        return max(pool, key=lambda c: (sum(1 for e in pool if distance(c.pos, e.pos) <= radius), self.rng.random()))

    def ray(self, start, towards, length=2):
        return hex_ray(start, towards, length)

    def cone(self, start, towards, radius=2):
        return hex_cone(start, towards, radius)

    def line(self, start, end):
        return hex_line(start, end)

    def intercept(self, start, target, enemies):
        return first_intercept(start, target, enemies)

    def _blocked(self, exclude):
        return {f.pos for f in self.alive() if f is not exclude}

    def dash_open(self, u, target=None):
        blocked = self._blocked(u)
        candidates = [c for c in NEIGHBORS[u.pos] if c not in blocked]
        if target is not None:
            in_rng = [c for c in candidates if distance(c, target.pos) <= u.attack_range]
            if in_rng:
                candidates = in_rng
        if candidates:
            u.pos = self.rng.choice(candidates)
            return u.pos
        return None

    def dash_near(self, u, target):
        blocked = self._blocked(u)
        candidates = [c for c in NEIGHBORS[u.pos] if c not in blocked]
        if not candidates:
            return None
        best_d = min(distance(c, target.pos) for c in candidates)
        u.pos = self.rng.choice([c for c in candidates if distance(c, target.pos) == best_d])
        return u.pos

    def dash_away(self, u):
        blocked = self._blocked(u)
        enemies = self.enemies(u)
        if not enemies:
            return None
        candidates = [c for c in NEIGHBORS[u.pos] if c not in blocked]
        if not candidates:
            return None
        best = max(candidates, key=lambda c: (min(distance(c, e.pos) for e in enemies), self.rng.random()))
        u.pos = best
        return best

    def teleport_near(self, u, target, backline_bias=False):
        blocked = self._blocked(u)
        candidates = [c for c in NEIGHBORS[target.pos] if c not in blocked]
        if not candidates:
            return None
        if backline_bias:
            target_back_row = 0 if target.side == 1 else 7
            candidates.sort(key=lambda c: (abs(c[1] - target_back_row), self.rng.random()))
            u.pos = candidates[0]
        else:
            u.pos = self.rng.choice(candidates)
        return u.pos

    def pull_toward(self, target, dest_pos):
        if target.unstoppable or distance(target.pos, dest_pos) <= 1:
            return
        blocked = self._blocked(target)
        candidates = [c for c in NEIGHBORS[dest_pos] if c not in blocked]
        if candidates:
            target.pos = min(candidates, key=lambda c: (distance(c, target.pos), self.rng.random()))

    def unit_traits(self, api):
        return self.engine.units.get(api, {}).get('traits', [])

    def raw(self, u, index):
        vals = self.engine.rules['skills'][u.api]['values'][index]
        if u.star <= len(vals):
            return vals[u.star - 1]
        # 4-star ascension (e.g. K/DA 21★ Prismatic GIRLS): use 4th catalog value if present, else scale 3★
        return vals[-1] * (1.35 if u.star >= 4 and len(vals) == 3 else 1.0)

    def ap(self, u, index):
        return self.raw(u, index) * u.ap / 100.0

    def ad(self, u, index):
        base = self.raw(u, index)
        return base * (u.ad / u.star_base_ad) if u.star_base_ad > 0 else base

    def hp(self, u, index):
        base = self.raw(u, index)
        return base * (u.max_hp / u.base_max_hp) if u.base_max_hp > 0 else base

    def gain_mana(self, f, amount, ignore_lock=False):
        if f.max_mana > 0 and (ignore_lock or self.now + EPS >= f.mana_locked_until):
            if self.mode == 'skills' and f.api in _SPECIAL_MANA_APIS and not ignore_lock:
                return
            mult = 1.0 + 0.15 * f.items['DA_AdaptiveHelm'] + 0.30 * f.items['DA_AdaptiveHelm_Radiant'] + f.state.get('promised_mana_mult', 0.0)
            if self.now + EPS >= self.engine.a.get('overtime_start_seconds', 30.0):
                mult *= 1.5
            f.mana = min(f.max_mana, f.mana + amount * mult)

    def heal(self, f, amount):
        if f.hp <= 0 or amount <= 0:
            return
        hs_amp = 0.20 * f.items['DA_Crownguard'] + 0.50 * f.items['DA_CrownguardRadiant'] + f.state.get('heal_shield_amp', 0.0)
        if hs_amp > 0:
            amount *= (1.0 + hs_amp)
        if self.now + EPS < f.wound_until and not f.state.get('mittens'):
            amount *= 0.67
        if self.now + EPS >= self.engine.a.get('overtime_start_seconds', 30.0):
            amount *= 0.5
        gained = max(0.0, min(amount, f.max_hp - f.hp))
        overflow = max(0.0, amount - gained)
        f.hp += gained
        f.healing += gained
        if overflow > 0 and f.state.get('celestial_cap', 0.0) > 0:
            from simulation import augments19
            augments19.on_heal_overflow(f, overflow, self)

    def add_max_hp(self, f, amount, temp_duration=0.0):
        if amount <= 0:
            return
        f.max_hp += amount
        f.hp += amount
        if temp_duration > 0:
            f.temp_hp_buffs.append([amount, round(self.now + temp_duration, 6)])
        else:
            f.skill_bonus_hp += amount

    def shield(self, f, amount, duration, owner):
        if amount <= 0:
            return
        hs_amp = 0.20 * f.items['DA_Crownguard'] + 0.50 * f.items['DA_CrownguardRadiant'] + f.state.get('heal_shield_amp', 0.0)
        if hs_amp > 0:
            amount *= (1.0 + hs_amp)
        if self.now + EPS >= self.engine.a.get('overtime_start_seconds', 30.0):
            amount *= 0.5
        f.shields.append([amount, round(self.now + duration, 6)])
        owner.shielding += amount
        from simulation import items19
        items19.on_shield_gained(f, amount, self)

    def hit(self, source, target, amount, kind='magic', attack=False, **meta):
        self.events.append((source, target, amount, kind, attack, meta))

    def schedule(self, delay, callback):
        self.pending.append((round(self.now + delay, 6), callback))

    def channel(self, u, duration):
        """Lock unit attacks & mana gain during a multi-tick channeled cast."""
        end = round(self.now + duration, 6)
        u.locked_until = max(u.locked_until, end)
        u.mana_locked_until = max(u.mana_locked_until, end)
        u.attack_at = max(u.attack_at, end)

    def has_debuff(self, u):
        """True if unit currently suffers any S19 debuff (Burn, Wound, Shred, Sunder, Weaken, Chill, Vulnerable)."""
        now = self.now + EPS
        return (
            u.burn_until > now
            or u.wound_until > now
            or u.armor_shred_until > now
            or u.mr_shred_until > now
            or u.flat_armor_shred > 0.0
            or u.flat_mr_shred > 0.0
            or u.weaken_until > now
            or u.chill_until > now
            or u.vulnerable_until > now
        )

    def fire_projectile(self, source, target, on_arrive, *, speed=7.0, intercept=False,
                        vfx_kind='projectile', radius=0, retarget=True):
        """Launch a traveling projectile that resolves after hex-distance travel delay."""
        start_pos = source.pos
        dest_pos = target.pos if hasattr(target, 'pos') else target
        dist = max(1, distance(start_pos, dest_pos))
        delay = max(0.1, round(dist / max(1.0, speed), 2))
        self.mark(vfx_kind, start_pos, dest_pos, radius=radius, duration=min(0.8, delay + 0.25), side=source.side)

        def _impact(c):
            if source.hp <= 0:
                return
            enemies = c.enemies(source)
            if not enemies:
                return
            t = target if (hasattr(target, 'hp') and target.hp > 0) else None
            if t is None and retarget:
                t = c.nearest(dest_pos, enemies, 1)[0]
            if t is None:
                return
            if intercept:
                t = c.intercept(start_pos, t, enemies)
            on_arrive(c, t)

        self.schedule(delay, _impact)
        return delay

    def spawn_summon(self, side, name, api, hp, ad, armor, mr, *,
                     dr=0.0, star=1, attack_speed=0.75, attack_range=1,
                     role='tank', no_attack=False, near_pos=None, extra_state=None):
        """Spawn a real combatable summon Fighter on an open hex."""
        occupied = {f.pos for f in self.units if f.hp > 0}
        spawn_pos = None
        if near_pos is not None:
            for c in NEIGHBORS.get(near_pos, []):
                if c not in occupied:
                    spawn_pos = c
                    break
        if spawn_pos is None:
            row_pref = [4, 5, 6, 7] if side == 0 else [3, 2, 1, 0]
            col_pref = [3, 2, 4, 1, 5, 0, 6]
            for r in row_pref:
                for c in col_pref:
                    if (c, r) not in occupied:
                        spawn_pos = (c, r)
                        break
                if spawn_pos is not None:
                    break
        if spawn_pos is None:
            return None
        next_id = max((u.id for u in self.units), default=-1) + 1
        summon = Fighter(
            id=next_id, side=side, name=name, api=api, star=star, pos=spawn_pos,
            max_hp=hp, hp=hp, ad=ad, attack_speed=attack_speed, armor=armor, mr=mr,
            attack_range=attack_range, mana=0.0, max_mana=0.0, items=Counter(), role=role,
            base_max_hp=hp, star_base_ad=max(1.0, ad), damage_reduction=dr,
            base_attack_speed=attack_speed,
        )
        summon.state['is_summon'] = True
        if no_attack:
            summon.state['no_attack'] = True
        if extra_state:
            summon.state.update(extra_state)
        self.units.append(summon)
        return summon

    def mark(self, kind, source, target=None, radius=0, cells=None, duration=0.6, side=None):
        if not self.record:
            return
        src_pos = source.pos if hasattr(source, 'pos') else source
        eff_side = side if side is not None else (source.side if hasattr(source, 'side') else 0)
        center = target.pos if hasattr(target, 'pos') else (target or src_pos)
        eff = {
            'kind': kind, 'side': eff_side,
            'source': list(src_pos), 'center': list(center),
            'radius': radius, 'expires': round(self.now + duration, 6),
        }
        if cells:
            eff['cells'] = [list(c) for c in cells]
        self.effects.append(eff)


class Season19:
    def __init__(self):
        pack = ROOT / 'data/packs/set19'
        self.rules = json.loads((ROOT / 'simulation/set19.json').read_text(encoding='utf-8'))
        for name, expected in self.rules['catalog_sha256'].items():
            if hashlib.sha256((pack / name).read_text(encoding='utf-8').encode()).hexdigest() != expected:
                raise ValueError('Dữ liệu mùa 19 đã đổi. Cần cập nhật bộ quy tắc mô phỏng trước khi chạy: ' + name)
        self.champions = json.loads((pack / 'champions.json').read_text(encoding='utf-8'))
        loc = json.loads((pack / 'localization.vi.json').read_text(encoding='utf-8'))
        self.names = loc['names']
        self.descriptions = loc.get('descriptions', {})
        self.units = {}
        for unit in self.champions:
            for key in [unit['name'], unit['apiName'], self.names.get(unit['name'], unit['name'])]:
                self.units[key] = unit
        self.items = {}
        data = json.loads((pack / 'items.json').read_text(encoding='utf-8'))
        for group in data.values():
            for item in group:
                for key in [item['name'], item['apiName'], self.names.get(item['name'], item['name'])]:
                    self.items[key] = item
        self.augment_list = json.loads((pack / 'augments.json').read_text(encoding='utf-8'))
        self.augments = {}
        for aug in self.augment_list:
            self.augments[aug['apiName']] = aug
            self.augments.setdefault(aug['name'], aug)
            vi = self.names.get(aug['name'], aug['name'])
            self.augments.setdefault(vi, aug)
        self.a = self.rules['assumptions']
        from simulation.skills19 import HANDLERS
        self.handlers = HANDLERS

    def prepare_augments(self, augs):
        if augs is None:
            return []
        if not isinstance(augs, list) or len(augs) > 3:
            raise ValueError('Mỗi bên chọn tối đa 3 lõi công nghệ.')
        seen, out = set(), []
        for entry in augs:
            if not isinstance(entry, str) or entry not in self.augments:
                raise ValueError('Lõi công nghệ không tồn tại: ' + str(entry))
            api = self.augments[entry]['apiName']
            if api in seen:
                raise ValueError('Không chọn trùng lõi công nghệ trên cùng một bên.')
            seen.add(api)
            out.append(api)
        return out

    def prepare(self, board, side, mode):
        if not isinstance(board, list) or not 1 <= len(board) <= 28:
            raise ValueError('Mỗi bên cần 1–28 tướng.')
        result, occupied, names, groups = [], set(), set(), set()
        for entry in board:
            if not isinstance(entry, dict) or not isinstance(entry.get('unit'), str) or entry['unit'] not in self.units:
                raise ValueError('Tên tướng chưa khớp dữ liệu mùa 19.')
            unit = self.units[entry['unit']]
            star, pos, items = entry.get('star', 1), entry.get('pos'), entry.get('items', [])
            if type(star) is not int or not 1 <= star <= 3:
                raise ValueError('Bản mô phỏng hiện hỗ trợ 1–3 sao; chưa tính cơ chế 4 sao.')
            if not isinstance(pos, list) or len(pos) != 2 or any(type(x) is not int for x in pos) or not (0 <= pos[0] < 4 and 0 <= pos[1] < 7):
                raise ValueError('Vị trí phải là [hàng 0–3, cột 0–6].')
            if tuple(pos) in occupied or unit['apiName'] in names:
                raise ValueError('Ô bị trùng hoặc tướng bị lặp trên cùng bàn.')
            if unit.get('exclusive_group') and unit['exclusive_group'] in groups:
                raise ValueError('Không dùng đồng thời hai dạng của cùng tướng.')
            groups.add(unit.get('exclusive_group'))
            names.add(unit['apiName'])
            occupied.add(tuple(pos))
            if not isinstance(items, list) or len(items) > 3:
                raise ValueError('Mỗi tướng có tối đa 3 trang bị.')
            selected = []
            for name in items:
                if not isinstance(name, str) or name not in self.items:
                    raise ValueError('Trang bị không tồn tại: ' + str(name))
                item = self.items[name]
                if item['apiName'] not in self.rules['items']:
                    raise ValueError('Chưa mô phỏng trang bị: ' + self.names.get(item['name'], item['name']) + '. Hãy bỏ hoặc chọn đồ được hỗ trợ.')
                selected.append(item['apiName'])
            api = unit['apiName']
            if mode == 'skills' and (api not in self.rules['skills'] or api not in self.handlers):
                raise ValueError('Chưa có kỹ năng thử nghiệm: ' + self.names.get(unit['name'], unit['name']) + '. Chọn chế độ Chỉ đánh thường hoặc tướng đã hỗ trợ.')
            if mode == 'skills' and any(len(values) < star for values in self.rules['skills'][api]['values']):
                raise ValueError('Chưa có thông số kỹ năng ở mức sao đã chọn.')
            result.append({'data': unit, 'star': star, 'pos': pos[:], 'items': selected, 'side': side})
        return result

    def fighter(self, entry, identity, mode='skills'):
        data, star, side = entry['data'], entry['star'], entry['side']
        st, row, col = data['stats'], *entry['pos']
        start, mana = map(float, st['mana'].split('/'))
        skill_rule = self.rules['skills'].get(data['apiName'], {})
        raw_hp = st['hp'] if st['hp'] > 0 else skill_rule.get('base_hp_override', 0.0)
        base_hp = raw_hp * self.a['hp_per_star'] ** (star - 1)
        star_ad = st['ad'] * self.a['ad_per_star'] ** (star - 1)
        f = Fighter(
            identity, side, self.names.get(data['name'], data['name']), data['apiName'], star,
            (6 - col, 3 - row) if side else (col, 4 + row),
            base_hp, base_hp, star_ad, st['as'], st['armor'], st['mr'],
            st['range'], start, mana, Counter(entry['items']),
            skill_rule.get('role', 'marksman'),
            base_max_hp=base_hp, star_base_ad=star_ad,
        )
        from simulation import items19
        sums = Counter()
        for item in entry['items']:
            sums.update(self.rules['items'][item]['stats'])
        after_flat = base_hp + sums['scaleHealth']
        hp_pct = sum(pct * f.items[api] for api, pct in items19.ITEM_HP_PCT.items())
        after_items = after_flat * (1 + hp_pct)
        f.item_bonus_hp = after_items - base_hp
        f.max_hp = after_items
        if mode == 'skills' and skill_rule.get('passive_hp_pct'):
            passive_gain = f.max_hp * skill_rule['passive_hp_pct']
            f.passive_bonus_hp = passive_gain
            f.max_hp += passive_gain
        f.hp = f.max_hp
        adaptive_ad_ap = 10.0 * f.items['DA_AdaptiveHelm'] if f.role not in ('tank', 'fighter') else 0.0
        adaptive_res = 30.0 * f.items['DA_AdaptiveHelm'] if f.role in ('tank', 'fighter') else 0.0
        hoj = f.items['DA_HandOfJustice']
        f.ad = star_ad * (1 + (sums['scaleAD'] + adaptive_ad_ap + 18.0 * hoj) / 100) * (1 + 0.15 * f.items['DA_Deathblade'])
        f.ap = (100 + sums['scaleAP'] + adaptive_ad_ap + 18.0 * hoj) * (1 + 0.15 * f.items['DA_RabadonsDeathcap'])
        f.item_as_pct = sums['scaleAS'] / 100
        f.base_attack_speed = st['as']
        f.attack_speed = st['as'] * (1 + f.item_as_pct)
        f.armor += sums['scaleArmor'] + adaptive_res
        f.mr += sums['scaleMR'] + adaptive_res
        f.omnivamp = (sums['omnivamp'] + 12.0 * hoj) / 100
        f.dmg_amp = sums['dmgAmp'] / 100
        f.crit = min(1.0, self.a['crit_chance'] + sums['scaleCrit'] / 100)
        f.crit_multiplier = self.a['crit_multiplier']
        precision = f.items['DA_JeweledGauntlet'] + f.items['DA_InfinityEdge']
        f.crit_multiplier += max(0, precision - 1) * 0.1
        f.damage_reduction = sums['scaleDR'] / 100
        if mode == 'skills' and f.api in _SPECIAL_MANA_APIS:
            f.mana_regen = 0.0
            f.mana = 0.0
            f.start_mana = 0.0
        else:
            f.mana_regen = sums['TFTManaRegen'] + (2 if f.role == 'caster' else 0)
            bonus_start = sum(val * f.items[api] for api, val in items19.ITEM_START_MANA.items())
            f.mana = min(f.max_mana, start + bonus_start) if f.max_mana > 0 else 0.0
            f.start_mana = f.mana
        items19.init_fighter_items(f, sums)
        return f

    def simulate(self, own, enemy, *, own_augments=None, enemy_augments=None,
                 trials=100, seed=1901, mode='skills', max_seconds=60,
                 progress=None, cancelled=None):
        if mode not in ['basic', 'skills']:
            raise ValueError('Chế độ cần là basic hoặc skills.')
        if type(trials) is not int or not 1 <= trials <= 1000 or type(seed) is not int or not 0 <= seed <= 4294967295:
            raise ValueError('Số lượt 1–1000, seed 0–4294967295.')
        if type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or not 1 <= max_seconds <= 120:
            raise ValueError('Giới hạn giao tranh cần 1–120 giây.')
        prepared = self.prepare(own, 0, mode) + self.prepare(enemy, 1, mode)
        own_aug_apis = self.prepare_augments(own_augments)
        enemy_aug_apis = self.prepare_augments(enemy_augments)
        side_augments = {0: own_aug_apis, 1: enemy_aug_apis}
        aug_rules = self.rules.get('augments', {})
        aug_summary = {
            'own': [{'apiName': api, **aug_rules.get(api, {'display': api, 'tier': 'gold', 'kind': 'economy', 'summary_vi': ''})} for api in own_aug_apis],
            'enemy': [{'apiName': api, **aug_rules.get(api, {'display': api, 'tier': 'gold', 'kind': 'economy', 'summary_vi': ''})} for api in enemy_aug_apis],
        }
        from simulation import traits19
        sample_units = [self.fighter(entry, i, mode=mode) for i, entry in enumerate(prepared)]
        trait_summary = traits19.compute_traits(self, sample_units) if mode == 'skills' else {0: {'list': []}, 1: {'list': []}}
        totals, wins, draws, unresolved, elapsed_total = {}, [0, 0], 0, 0, 0
        replay = None
        started = time.perf_counter()
        for trial in range(trials):
            if cancelled and cancelled():
                raise Cancelled('Đã dừng mô phỏng.')
            units = [self.fighter(entry, i, mode=mode) for i, entry in enumerate(prepared)]
            outcome, seconds, frames = self.combat(
                units, random.Random((seed + trial) & 0xFFFFFFFF),
                mode, max_seconds, trial == 0, cancelled,
                side_augments=side_augments,
            )
            if outcome in (0, 1):
                wins[outcome] += 1
            elif outcome == 'draw':
                draws += 1
            else:
                unresolved += 1
            elapsed_total += seconds
            if trial == 0:
                replay = frames
            for f in units:
                row = totals.setdefault(f.id, {
                    'side': f.side, 'unit': f.name, 'apiName': f.api, 'star': f.star,
                    'base_hp': round(f.base_max_hp, 1),
                    'item_bonus_hp': round(f.item_bonus_hp, 1),
                    'start_mana': round(f.start_mana, 1),
                    'max_mana': f.max_mana,
                    'max_hp': 0.0, 'bonus_hp': 0.0, 'trait_bonus_hp': 0.0,
                    'augment_bonus_hp': 0.0, 'skill_bonus_hp': 0.0,
                    'damage': 0.0, 'healing': 0.0, 'shielding': 0.0,
                    'attacks': 0.0, 'casts': 0.0, 'remaining_hp': 0.0,
                })
                for key, value in [
                    ('max_hp', f.max_hp),
                    ('bonus_hp', f.max_hp - f.base_max_hp),
                    ('trait_bonus_hp', f.trait_bonus_hp),
                    ('augment_bonus_hp', f.augment_bonus_hp),
                    ('skill_bonus_hp', f.passive_bonus_hp + f.skill_bonus_hp + sum(a for a, _ in f.temp_hp_buffs)),
                    ('damage', f.damage), ('healing', f.healing), ('shielding', f.shielding),
                    ('attacks', f.attacks), ('casts', f.casts), ('remaining_hp', f.hp),
                ]:
                    row[key] += value / trials
            if progress and ((trial + 1) % 5 == 0 or trial + 1 == trials):
                progress(trial + 1, trials)
        percent = None if unresolved else wins[0] * 100 / trials
        interval = None
        if percent is not None:
            p, z = wins[0] / trials, 1.959963984540054
            den = 1 + z * z / trials
            centre = (p + z * z / (2 * trials)) / den
            margin = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / den
            interval = [max(0, (centre - margin) * 100), min(100, (centre + margin) * 100)]
        return {
            'set': 19, 'patch': self.rules['patch'], 'model_version': self.rules['model_version'],
            'mode': mode, 'trials': trials, 'seed': seed, 'own_wins': wins[0], 'enemy_wins': wins[1],
            'draws': draws, 'unresolved': unresolved, 'model_win_pct': percent,
            'model_sampling_interval_95': interval,
            'live_win_probability': None, 'live_calibrated': False, 'runtime_llm_calls': 0,
            'mean_combat_seconds': elapsed_total / trials, 'compute_seconds': time.perf_counter() - started,
            'traits': {'own': trait_summary[0]['list'], 'enemy': trait_summary[1]['list']},
            'augments': aug_summary,
            'units': list(totals.values()), 'replay': replay,
            'limitations': self.limitations(mode), 'assumptions': self.a.copy(),
            'input': {'own': own, 'enemy': enemy, 'own_augments': own_aug_apis, 'enemy_augments': enemy_aug_apis},
            'catalog_sha256': self.rules['catalog_sha256'],
        }

    def limitations(self, mode):
        n_skills = len(self.rules['skills'])
        n_items = len(self.rules['items'])
        n_traits = len(self.rules.get('traits', {}))
        aug_rules = self.rules.get('augments', {})
        n_augs = len(aug_rules)
        n_combat_augs = sum(1 for a in aug_rules.values() if a.get('kind') == 'combat')
        return [
            ('Chỉ đánh thường; toàn bộ kỹ năng, nội tại, tộc/hệ và lõi công nghệ bị tắt.' if mode == 'basic' else
             f'Đủ {n_skills}/94 tướng (33/33 nội tại), {n_traits}/49 tộc/hệ, {n_items}/140 trang bị và {n_augs}/357 lõi ({n_combat_augs} lõi giao tranh chạy hiệu ứng thực; các lõi kinh tế/cấp Ấn được đánh dấu rõ ngoài giao tranh).'),
            'Các lõi kinh tế, cửa hàng, vòng đi chợ hoặc chỉ số tích lũy qua nhiều vòng trước dùng mức ước tính minh bạch hoặc không cộng chỉ số ảo.',
            'Mana nhận khi bị đánh, nhịp di chuyển, khóa mana/tung chiêu, chí mạng, tăng chỉ số theo sao và bù giờ (từ giây 30) dùng tham số mô hình chưa hiệu chuẩn S19.',
            'Mô hình chọn địch gần nhất, va chạm ô và BFS; chưa áp dụng ưu tiên mục tiêu theo vai trò hay đạn bay liên tục.',
            'Hết thời gian tối đa được tính chưa phân định. % chỉ thuộc mô hình, chưa được đối chiếu trận thật.',
        ]

    def _effective_as(self, u, now, trait_info=None, side_augs=None):
        if u.items['DA_Artifact_SilvermereDawn']:
            return 0.5
        rage = 0.07 * int(now) * u.items['DA_GuinsoosRageblade'] + 0.16 * int(now) * u.items['DA_GuinsoosRagebladeRadiant']
        temp_as = sum(val for val, exp in u.temp_as if exp > now + EPS)
        extra = u.bonus_as + temp_as
        if u.items['DA_Artifact_HellfireHatchet']:
            miss_pct = max(0.0, (u.max_hp - u.hp) / max(1.0, u.max_hp)) * 100.0
            extra += 0.015 * miss_pct * u.items['DA_Artifact_HellfireHatchet']
        if trait_info is not None:
            from simulation import traits19
            extra += traits19.dynamic_as_bonus(u, trait_info)
        if side_augs:
            from simulation import augments19
            extra += augments19.dynamic_as_bonus(u, side_augs)
        if now + EPS >= self.a.get('overtime_start_seconds', 30.0):
            extra += 1.0
        if u.state.get('ashe_empowered', 0) > 0:
            extra += u.state.get('ashe_bonus_as', 0.0)
        if u.state.get('briar_frenzy', 0) > 0:
            extra += 2.0
        if u.state.get('graves_shells', 0) > 0:
            extra += 1.25
        if u.state.get('tf_cards', 0) > 0:
            extra += 1.0
        speed = u.base_attack_speed * (1.0 + u.item_as_pct + rage + extra)
        if now + EPS < u.chill_until and not u.state.get('mittens'):
            speed *= 0.8
        return min(5.0, max(0.2, speed))

    @staticmethod
    def _effective_dr(u, now, extra_dr=0.0):
        mult = (1.0 - u.damage_reduction) * (1.0 - extra_dr)
        if u.items['DA_SteadfastHeart']:
            sh_dr = 0.15 if u.hp > u.max_hp * 0.50 else 0.05
            mult *= (1.0 - sh_dr) ** u.items['DA_SteadfastHeart']
        if u.items['DA_SteadfastHeartRadiant']:
            sh_dr = 0.30 if u.hp > u.max_hp * 0.50 else 0.10
            mult *= (1.0 - sh_dr) ** u.items['DA_SteadfastHeartRadiant']
        for val, exp in u.temp_dr:
            if exp > now + EPS:
                mult *= (1.0 - val)
        return min(0.85, max(0.0, 1.0 - mult))

    def combat(self, units, rng, mode, limit, record, cancelled, side_augments=None):
        dt = self.a['tick_seconds']
        frames = []
        pending = []
        events = []
        effects = []
        ctx = CombatContext(self, units, rng, mode, record, events, pending, effects)
        side_augments = side_augments or {0: [], 1: []}

        from simulation import augments19, items19, traits19
        craftable_pool = [
            api for api, meta in self.rules['items'].items()
            if meta.get('category') == 'craftable' and api not in ('DA_ThiefsGloves', 'DA_TacticiansCrown', 'DA_TacticiansCape', 'DA_TacticiansShield')
        ]
        for u in units:
            if u.items['DA_ThiefsGloves']:
                for rolled in rng.sample(craftable_pool, 2):
                    u.items[rolled] += 1
                    st = self.rules['items'][rolled]['stats']
                    if st.get('scaleHealth'):
                        ctx.add_max_hp(u, st['scaleHealth'])
                    u.ad += u.star_base_ad * (st.get('scaleAD', 0.0) / 100.0)
                    u.ap += st.get('scaleAP', 0.0)
                    u.item_as_pct += st.get('scaleAS', 0.0) / 100.0
                    u.armor += st.get('scaleArmor', 0.0)
                    u.mr += st.get('scaleMR', 0.0)
                    u.mana_regen += st.get('TFTManaRegen', 0.0)
                    u.crit = min(1.0, u.crit + st.get('scaleCrit', 0.0) / 100.0)
            if u.items['DA_Crownguard']:
                ctx.shield(u, u.max_hp * 0.20 * u.items['DA_Crownguard'], 8.0, u)
                ctx.mark('item_shield', u)
            if u.items['DA_Quicksilver']:
                u.state['qss_until'] = 18.0
            if u.items['DA_Evenshroud']:
                u.state['evenshroud_until'] = 15.0

        items19.on_combat_start(units, ctx)
        side_traits = traits19.compute_traits(self, units) if mode == 'skills' else None

        if mode == 'skills':
            start_order = units[:]
            rng.shuffle(start_order)
            for u in start_order:
                h = self.handlers.get(u.api, {})
                if 'on_start' in h:
                    h['on_start'](u, ctx)
            for side in (0, 1):
                traits19.on_combat_start([u for u in units if u.side == side], side_traits[side], ctx)
            for side in (0, 1):
                augments19.on_combat_start(
                    side, [u for u in units if u.side == side], [u for u in units if u.side == 1 - side],
                    side_augments[side], side_traits[side], ctx,
                )

        def _tick_titan(unit):
            cnt = unit.items['DA_TitansResolve']
            if not cnt:
                return
            stacks = unit.state.get('titan_stacks', 0)
            if stacks < 25:
                stacks += 1
                unit.state['titan_stacks'] = stacks
                unit.ad += unit.star_base_ad * 0.02 * cnt
                unit.ap += 2.0 * cnt
                if stacks == 25:
                    ctx.add_max_hp(unit, unit.max_hp * 0.15 * cnt)
                    unit.unstoppable = True

        total_ticks = math.ceil(limit / dt)
        for tick in range(total_ticks + 1):
            now = round(tick * dt, 6)
            ctx.now = now
            effects[:] = [effect for effect in effects if effect['expires'] > now + EPS][-128:]
            if cancelled and tick % 10 == 0 and cancelled():
                raise Cancelled('Đã dừng mô phỏng.')
            living = ctx.alive()
            teams = {u.side for u in living}
            if len(teams) < 2:
                outcome = next(iter(teams)) if teams else 'draw'
                if record:
                    frames.append(self.frame(now, units, effects))
                return outcome, now, frames
            if tick == total_ticks:
                break
            events.clear()

            # Expire temporary buffs & run periodic 1s hooks
            for u in living:
                u.shields[:] = [s for s in u.shields if s[1] > now + EPS and s[0] > 0]
                u.temp_as[:] = [(a, e) for a, e in u.temp_as if e > now + EPS]
                u.temp_dr[:] = [(d, e) for d, e in u.temp_dr if e > now + EPS]
                if u.temp_hp_buffs:
                    kept = []
                    for amt, exp in u.temp_hp_buffs:
                        if exp > now + EPS:
                            kept.append([amt, exp])
                        else:
                            u.max_hp = max(1.0, u.max_hp - amt)
                            u.hp = min(u.hp, u.max_hp)
                    u.temp_hp_buffs[:] = kept
                if tick and now + EPS >= u.mana_locked_until and u.mana_regen > 0:
                    ctx.gain_mana(u, u.mana_regen * dt)
                if tick and tick % 10 == 0:
                    if u.items['DA_SpiritVisage']:
                        ctx.heal(u, (u.max_hp - u.hp) * 0.02 * u.items['DA_SpiritVisage'])
                    if tick % 20 == 0 and u.items['DA_DragonsClaw']:
                        ctx.heal(u, u.max_hp * 0.025 * u.items['DA_DragonsClaw'])
                    if tick % 50 == 0 and u.items['DA_ArchangelsStaff']:
                        u.ap += 20.0 * u.items['DA_ArchangelsStaff']
                    if u.items['DA_Quicksilver']:
                        u.bonus_as += 0.03 * u.items['DA_Quicksilver']
                    if u.items['DA_IonicSpark']:
                        for e in ctx.nearby(u.pos, 1 - u.side, 2):
                            e.mr_shred_until = max(e.mr_shred_until, round(now + 1.5, 6))
                    if u.items['DA_Evenshroud']:
                        for e in ctx.nearby(u.pos, 1 - u.side, 2):
                            e.armor_shred_until = max(e.armor_shred_until, round(now + 1.5, 6))
                    if tick % 20 == 0 and u.items['DA_SunfireCape']:
                        near2 = ctx.nearby(u.pos, 1 - u.side, 2)
                        if near2:
                            unburned = [e for e in near2 if now + EPS >= e.burn_until]
                            pick = rng.choice(unburned or near2)
                            if not pick.state.get('mittens'):
                                dur = round(now + 10.0, 6)
                                pick.burn_until = max(pick.burn_until, dur)
                                pick.wound_until = max(pick.wound_until, dur)
                                pick.burn_source = u
                                ctx.mark('item_burn', u, pick)
                    items19.on_second(u, ctx)
                    if now + EPS < u.burn_until and not u.state.get('mittens'):
                        burn_dmg = u.max_hp * u.state.get('burn_pct', 0.01)
                        before = u.hp
                        left = burn_dmg
                        for s in u.shields:
                            absorbed = min(s[0], left)
                            s[0] -= absorbed
                            left -= absorbed
                        u.hp = max(0.0, u.hp - left)
                        if u.burn_source is not None:
                            u.burn_source.damage += min(burn_dmg, before + max(0.0, burn_dmg - left))
                        if mode == 'skills' and before > 0 and u.hp <= 0:
                            h = self.handlers.get(u.api, {})
                            if 'on_lethal' in h and h['on_lethal'](u, u.burn_source, ctx):
                                pass
                    if mode == 'skills':
                        h = self.handlers.get(u.api, {})
                        if 'on_second' in h:
                            h['on_second'](u, ctx)

            if tick and tick % 10 == 0 and mode == 'skills' and side_traits is not None:
                for side in (0, 1):
                    traits19.on_second([u for u in units if u.side == side], side_traits[side], ctx)
                    augments19.on_second(side, [u for u in units if u.side == side], side_augments[side], side_traits[side], ctx)

            living = ctx.alive()
            teams = {u.side for u in living}
            if len(teams) < 2:
                outcome = next(iter(teams)) if teams else 'draw'
                if record:
                    frames.append(self.frame(now, units, effects))
                return outcome, now, frames

            # Randomize action arbitration independently of team insertion order.
            order = living[:]
            rng.shuffle(order)
            for u in order:
                if u.state.get('no_attack') or now + EPS < max(u.stunned_until, u.locked_until):
                    continue
                enemies = ctx.enemies(u)
                if not enemies:
                    continue
                targetable = [e for e in enemies if now + EPS >= e.untargetable_until] or enemies
                if u.target not in targetable:
                    nearest_d = min(distance(u.pos, e.pos) for e in targetable)
                    u.target = rng.choice([e for e in targetable if distance(u.pos, e.pos) == nearest_d])
                target = u.target
                eff_range = 10 if now + EPS < u.temp_range_until else u.attack_range
                if distance(u.pos, target.pos) > eff_range:
                    if now + EPS >= u.move_at:
                        blocked = {f.pos for f in living if f is not u}
                        step = self.path_step(u.pos, target.pos, eff_range, blocked, rng)
                        if step is not None:
                            u.pos = step
                        u.move_at = round(now + self.a['move_seconds_per_hex'], 6)
                    continue

                h = self.handlers.get(u.api, {}) if mode == 'skills' else {}

                # Active spell cast
                if mode == 'skills' and u.api not in _SPECIAL_MANA_APIS and u.max_mana > 0 and u.mana + EPS >= u.max_mana:
                    spent_mana = u.max_mana
                    u.mana = 0.0
                    u.casts += 1
                    u.locked_until = round(now + self.a['cast_lock_seconds'], 6)
                    u.mana_locked_until = round(now + self.a['mana_lock_seconds'], 6)
                    u.attack_at = max(u.attack_at, u.locked_until)
                    for e in ctx.nearby(u.pos, 1 - u.side, 2):
                        if e.items['DA_IonicSpark']:
                            ctx.hit(e, u, spent_mana * 1.5 * e.items['DA_IonicSpark'])
                    if 'on_cast' in h:
                        h['on_cast'](u, target, ctx)
                    items19.on_cast(u, spent_mana, ctx)
                    if side_traits is not None:
                        traits19.on_cast(u, target, spent_mana, side_traits[u.side], ctx)
                        augments19.on_cast(u, target, spent_mana, side_augments[u.side], side_traits[u.side], ctx)
                    continue

                # Basic attack (or attack-replacing passive)
                if now + EPS >= u.attack_at:
                    u.attacks += 1
                    eff_as = self._effective_as(u, now, side_traits[u.side] if side_traits else None, side_augments[u.side] if mode == 'skills' else None)
                    u.attack_at = round(now + 1.0 / eff_as, 6)
                    _tick_titan(u)
                    items19._tick_rad_titan(u, ctx)
                    if u.items['DA_Artifact_Fishbones']:
                        atk_target = rng.choice(targetable)
                    else:
                        atk_target = target
                    if u.items['DA_KrakensFury']:
                        ks = u.state.get('kraken_stacks', 0)
                        if ks < 15:
                            ks += 1
                            u.state['kraken_stacks'] = ks
                            u.ad += u.star_base_ad * 0.035 * u.items['DA_KrakensFury']
                            if ks == 15:
                                u.bonus_as += 0.15 * u.items['DA_KrakensFury']
                    if 'on_attack' in h and h['on_attack'](u, atk_target, ctx):
                        continue
                    crit = rng.random() < u.crit
                    if crit and u.items['DA_StrikersFlail']:
                        fl = [t for t in u.state.get('flail_stacks', []) if t > now + EPS]
                        fl.append(round(now + 5.0, 6))
                        u.state['flail_stacks'] = fl[-4:]
                    ctx.hit(u, atk_target, u.ad * (u.crit_multiplier if crit else 1.0), 'physical', attack=True, is_crit=crit)
                    mana = {'tank': 5, 'caster': 7, 'fighter': 10, 'marksman': 10}.get(u.role, 10)
                    mana += 5 * u.items['DA_SpearOfShojin'] + (4 if crit else 2) * u.items['DA_NashorsTooth']
                    ctx.gain_mana(u, mana)
                    # Ally-granted on-hit buff (Lulu Whimsy)
                    lulu_buff = u.state.get('lulu_onhit')
                    if lulu_buff and lulu_buff[2] > now + EPS:
                        ctx.hit(lulu_buff[0], atk_target, lulu_buff[1])
                    if 'after_attack' in h:
                        h['after_attack'](u, atk_target, crit, ctx)
                    items19.on_attack(u, atk_target, crit, ctx)
                    if side_traits is not None:
                        traits19.on_attack(u, atk_target, crit, side_traits[u.side], ctx)

            # Resolve scheduled callbacks
            future = []
            for at, callback in pending:
                if at > now + EPS:
                    future.append((at, callback))
                else:
                    callback(ctx)
            pending[:] = future

            # Resolve all damage intents simultaneously so dual-lethal ticks draw cleanly.
            rng.shuffle(events)
            for source, target, amount, kind, attack, meta in events:
                if target.hp <= 0 or now + EPS < target.state.get('invuln_until', 0.0):
                    continue
                raw_amount = amount
                if mode == 'skills':
                    th = self.handlers.get(target.api, {})
                    if 'on_damage_taken' in th:
                        amount = th['on_damage_taken'](target, source, amount, kind, ctx)
                has_precision = (
                    source.items['DA_JeweledGauntlet'] + source.items['DA_InfinityEdge']
                    + source.items['DA_JeweledGauntletRadiant'] + source.items['DA_InfinityEdgeRadiant']
                ) > 0 or source.state.get('trait_precision') or source.state.get('aug_precision')
                if not attack and kind != 'true' and has_precision and rng.random() < source.crit:
                    amount *= source.crit_multiplier
                    meta = {**meta, 'is_crit': True}
                    if source.items['DA_StrikersFlail']:
                        fl = [t for t in source.state.get('flail_stacks', []) if t > now + EPS]
                        fl.append(round(now + 5.0, 6))
                        source.state['flail_stacks'] = fl[-4:]
                    if source.items['DA_StrikersFlailRadiant']:
                        fl = [t for t in source.state.get('rad_flail_stacks', []) if t > now + EPS]
                        fl.append(round(now + 5.0, 6))
                        source.state['rad_flail_stacks'] = fl[-4:]
                flail_amp = (
                    0.05 * len([t for t in source.state.get('flail_stacks', []) if t > now + EPS]) * source.items['DA_StrikersFlail']
                    + 0.10 * len([t for t in source.state.get('rad_flail_stacks', []) if t > now + EPS]) * source.items['DA_StrikersFlailRadiant']
                )
                gs_amp = (0.15 * source.items['DA_GiantSlayer'] + 0.30 * source.items['DA_GiantSlayer_Radiant']) if target.role == 'tank' else 0.0
                hoj_dmg_bonus = 1.0 + (
                    (0.18 * source.items['DA_HandOfJustice'] + 0.35 * source.items['DA_HandOfJusticeRadiant'])
                    if source.hp > source.max_hp * 0.50 else 0.0
                )
                trait_dmg_mult = traits19.damage_multiplier(source, target, kind, attack, meta, side_traits[source.side], side_traits[target.side], ctx) if side_traits else 1.0
                amp = (1.0 if source.weaken_until <= now + EPS else 0.9) * (1.0 + source.dmg_amp + flail_amp + gs_amp) * hoj_dmg_bonus * trait_dmg_mult
                vuln = 1.10 if target.vulnerable_until > now + EPS else 1.0
                if source.items['DA_LastWhisper']:
                    target.armor_shred_until = max(target.armor_shred_until, round(now + 3.0, 6))
                if source.items['DA_VoidStaff']:
                    target.mr_shred_until = max(target.mr_shred_until, round(now + 5.0, 6))
                if source.items['DA_RedBuff'] and not target.state.get('mittens'):
                    dur = round(now + 5.0, 6)
                    target.burn_until = max(target.burn_until, dur)
                    target.wound_until = max(target.wound_until, dur)
                    target.burn_source = source
                    ctx.mark('item_burn', source, target)
                if source.items['DA_Morellonomicon'] and not target.state.get('mittens'):
                    dur = round(now + 10.0, 6)
                    target.burn_until = max(target.burn_until, dur)
                    target.wound_until = max(target.wound_until, dur)
                    target.burn_source = source
                    ctx.mark('item_burn', source, target)
                ev_res = (
                    (15.0 * target.items['DA_Evenshroud'] if now + EPS < target.state.get('evenshroud_until', 0.0) else 0.0)
                    + (50.0 * target.items['DA_EvenshroudRadiant'] if now + EPS < target.state.get('evenshroud_rad_until', 0.0) else 0.0)
                )
                tgt_living = [e for e in living if e.side == target.side and e.hp > 0]
                bg_res = traits19.dynamic_resists(target, side_traits[target.side], tgt_living) if side_traits else 0.0
                garg_res = (10.0 * target.items['DA_GargoyleStoneplate'] + 20.0 * target.items['DA_GargoyleStoneplate_Radiant']) * sum(e.target is target for e in living if e.side != target.side)
                if kind == 'true':
                    res_mult = 1.0
                elif kind == 'physical':
                    res = (target.armor + ev_res + bg_res - target.flat_armor_shred) * (0.7 if target.armor_shred_until > now + EPS else 1.0)
                    if res > 0 and meta.get('ignore_armor'):
                        res *= (1.0 - meta['ignore_armor'])
                    res_mult = resistance_multiplier(res + garg_res)
                else:
                    res = (target.mr + ev_res + bg_res - target.flat_mr_shred) * (0.7 if target.mr_shred_until > now + EPS else 1.0)
                    if res > 0 and meta.get('ignore_mr'):
                        res *= (1.0 - meta['ignore_mr'])
                    res_mult = resistance_multiplier(res + garg_res)
                extra_dr = traits19.dynamic_dr(target, side_traits[target.side], tgt_living, ctx) if side_traits else 0.0
                dr = 0.0 if kind == 'true' else self._effective_dr(target, now, extra_dr)
                bramble_mult = ((0.95 ** target.items['DA_BrambleVest']) * (0.90 ** target.items['DA_BrambleVestRadiant'])) if attack else 1.0
                amount *= res_mult * amp * vuln * (1.0 - dr) * bramble_mult
                # Death's Defiance: defer 50% of incoming damage over 4s
                if target.items['DA_Artifact_DeathsDefiance'] and amount > 0:
                    deferred = amount * 0.50
                    amount *= 0.50
                    target.state.setdefault('dd_dot', []).append((deferred / 4.0, round(now + 4.0, 6)))

                # Omelas Sacrifice Dummy redirect
                if mode == 'skills' and side_augments[target.side]:
                    target, amount = augments19.redirect_damage(target, amount, side_augments[target.side], ctx)

                # R&B (2) Mel -> Rell 70% damage redirect
                if side_traits is not None and not meta.get('rnb_redirect'):
                    target, amount, redir_unit, redir_amt = traits19.redirect_rnb_target(target, amount, side_traits[target.side], ctx)
                    if redir_unit is not None and redir_amt > 0:
                        r_before = redir_unit.hp
                        r_left = redir_amt
                        for s in redir_unit.shields:
                            ab = min(s[0], r_left)
                            s[0] -= ab
                            r_left -= ab
                        redir_unit.hp = max(0.0, r_before - r_left)
                        source.damage += (redir_amt - r_left) + min(r_before, r_left)

                before = target.hp
                left = amount
                for s in target.shields:
                    absorbed = min(s[0], left)
                    s[0] -= absorbed
                    left -= absorbed
                shield_absorbed = amount - left
                hp_damage = min(before, left)
                overkill = max(0.0, left - before)
                target.hp = max(0.0, before - left)
                dealt = shield_absorbed + hp_damage
                source.damage += dealt

                _tick_titan(target)
                if attack and target.items['DA_BrambleVest'] and now + EPS >= target.state.get('bramble_cd', 0.0):
                    target.state['bramble_cd'] = round(now + 2.0, 6)
                    ctx.mark('item_thorns', target, radius=1)
                    for e in ctx.nearby(target.pos, 1 - target.side, 1):
                        ctx.hit(target, e, 100.0 * target.items['DA_BrambleVest'])
                # Item HP-threshold triggers
                if target.hp > 0:
                    ratio = target.hp / max(1.0, target.max_hp)
                    if target.items['DA_SteraksGage'] and ratio <= 0.60 and not target.state.get('sterak_used'):
                        target.state['sterak_used'] = True
                        ctx.shield(target, target.max_hp * 0.40 * target.items['DA_SteraksGage'], 4.0, target)
                        ctx.mark('item_shield', target)
                    if target.items['DA_Bloodthirster'] and ratio <= 0.50 and not target.state.get('bt_used'):
                        target.state['bt_used'] = True
                        ctx.shield(target, target.max_hp * 0.25 * target.items['DA_Bloodthirster'], 5.0, target)
                        target.omnivamp += 0.15 * target.items['DA_Bloodthirster']
                        ctx.mark('item_shield', target)
                    if target.items['DA_EdgeOfNight'] and ratio <= 0.40 and not target.state.get('eon_used'):
                        target.state['eon_used'] = True
                        target.untargetable_until = max(target.untargetable_until, round(now + 1.0, 6))
                        target.burn_until = target.wound_until = target.chill_until = target.weaken_until = target.stunned_until = 0.0
                        ctx.heal(target, (target.max_hp - target.hp) * 0.15)
                        ctx.mark('item_stasis', target)
                    if target.items['DA_ProtectorsVow'] and ratio <= 0.40 and not target.state.get('vow_used'):
                        target.state['vow_used'] = True
                        ctx.gain_mana(target, 15.0 * target.items['DA_ProtectorsVow'], ignore_lock=True)
                        ctx.shield(target, target.max_hp * 0.20 * target.items['DA_ProtectorsVow'], 5.0, target)
                        ctx.mark('item_shield', target)

                hoj_vamp = (0.12 * source.items['DA_HandOfJustice'] + 0.25 * source.items['DA_HandOfJusticeRadiant']) if source.hp <= source.max_hp * 0.50 else 0.0
                trait_vamp = traits19.dynamic_omnivamp(source, side_traits[source.side]) if side_traits else 0.0
                vamp_total = source.omnivamp + hoj_vamp + trait_vamp + meta.get('vamp', 0.0)
                if vamp_total > 0 and dealt > 0:
                    ctx.heal(source, dealt * vamp_total)
                if source.items['DA_HextechGunblade'] and dealt > 0:
                    ally = ctx.lowest_hp_ratio(ctx.allies(source, include_self=True))
                    if ally:
                        ctx.heal(ally, dealt * 0.20 * source.items['DA_HextechGunblade'])
                        ctx.mark('item_heal', source, ally)
                is_unstoppable = target.unstoppable or (now + EPS < target.state.get('qss_until', 0.0))
                if meta.get('stun') and not is_unstoppable:
                    target.stunned_until = max(target.stunned_until, round(now + meta['stun'], 6))
                if meta.get('weaken'):
                    target.weaken_until = max(target.weaken_until, round(now + meta['weaken'], 6))
                if meta.get('chill'):
                    target.chill_until = max(target.chill_until, round(now + meta['chill'], 6))
                if meta.get('charm'):
                    target.charmed_until = max(target.charmed_until, round(now + meta['charm'], 6))
                if meta.get('mr_shred'):
                    target.mr_shred_until = max(target.mr_shred_until, round(now + meta['mr_shred'], 6))
                if meta.get('burn_wound') and not target.state.get('mittens'):
                    dur = round(now + meta['burn_wound'], 6)
                    target.burn_until = max(target.burn_until, dur)
                    target.wound_until = max(target.wound_until, dur)
                    target.burn_source = source

                pre_mit = max(0.0, raw_amount)
                if target.role == 'tank':
                    m_gain = min(42.5, pre_mit * self.a.get('tank_pre_mana_per_damage', 0.01) + amount * self.a['tank_mana_per_damage'])
                    ctx.gain_mana(target, m_gain)
                elif target.role == 'fighter' or target.attack_range <= 2:
                    m_gain = min(42.5, pre_mit * self.a.get('fighter_pre_mana_per_damage', 0.005) + amount * self.a.get('fighter_mana_per_damage', 0.01))
                    ctx.gain_mana(target, m_gain)
                else:
                    m_gain = min(42.5, pre_mit * self.a.get('other_pre_mana_per_damage', 0.003) + amount * self.a.get('other_mana_per_damage', 0.005))
                    ctx.gain_mana(target, m_gain)

                items19.on_damage_resolved(source, target, dealt, kind, attack, meta, ctx)
                if side_traits is not None:
                    traits19.on_damage_resolved(source, target, dealt, kind, attack, meta, side_traits[source.side], side_traits[target.side], ctx)
                    augments19.on_damage_resolved(source, target, dealt, kind, attack, meta, side_augments[source.side], side_augments[target.side], ctx)

                if before > 0 and target.hp <= 0:
                    items19.on_kill(source, target, overkill, ctx)
                    items19.on_death(target, ctx)
                    if mode == 'skills':
                        th = self.handlers.get(target.api, {})
                        if 'on_lethal' in th and th['on_lethal'](target, source, ctx):
                            continue
                        kill_meta = {**meta, 'raw_amount': raw_amount, 'overkill': overkill}
                        sh = self.handlers.get(source.api, {})
                        if 'on_kill' in sh:
                            sh['on_kill'](source, target, attack, kill_meta, ctx)
                        if side_traits is not None:
                            traits19.on_kill(source, target, side_traits[source.side], side_traits[target.side], ctx)
                            augments19.on_kill(source, target, side_augments[source.side], side_augments[target.side], side_traits[source.side], side_traits[target.side], ctx)
                        for opp in ctx.alive(1 - target.side):
                            oh = self.handlers.get(opp.api, {})
                            if 'on_enemy_death' in oh:
                                oh['on_enemy_death'](opp, target, ctx)
                        for ally in ctx.alive(target.side):
                            ah = self.handlers.get(ally.api, {})
                            if 'on_ally_death' in ah:
                                ah['on_ally_death'](ally, target, ctx)

            if record and tick % 2 == 0:
                frames.append(self.frame(now, units, effects))
        if record:
            frames.append(self.frame(limit, units, effects))
        return None, limit, frames

    @staticmethod
    def path_step(start, target, attack_range, blocked, rng):
        queue = deque([(start, None)])
        visited = {start}
        while queue:
            pos, first = queue.popleft()
            if pos != start and distance(pos, target) <= attack_range:
                return first
            neighbors = NEIGHBORS[pos][:]
            rng.shuffle(neighbors)
            for cell in neighbors:
                if cell in visited or cell in blocked:
                    continue
                visited.add(cell)
                queue.append((cell, first or cell))
        return None

    @staticmethod
    def frame(now, units, effects=()):
        return {
            'time': round(now, 2),
            'effects': [dict(effect) for effect in effects],
            'units': [{
                'id': u.id, 'side': u.side, 'name': u.name, 'apiName': u.api, 'star': u.star,
                'items': list(u.items.elements()),
                'pos': list(u.pos),
                'hp': round(u.hp, 1),
                'max_hp': round(u.max_hp, 1),
                'base_max_hp': round(u.base_max_hp, 1),
                'bonus_hp': round(u.max_hp - u.base_max_hp, 1),
                'item_bonus_hp': round(u.item_bonus_hp, 1),
                'trait_bonus_hp': round(u.trait_bonus_hp, 1),
                'augment_bonus_hp': round(u.augment_bonus_hp, 1),
                'skill_bonus_hp': round(u.passive_bonus_hp + u.skill_bonus_hp + sum(a for a, e in u.temp_hp_buffs if e > now + EPS), 1),
                'is_summon': bool(u.state.get('is_summon')),
                'shield': round(sum(s[0] for s in u.shields), 1),
                'healing': round(u.healing, 1),
                'mana': round(u.mana, 1),
                'max_mana': u.max_mana,
                'start_mana': round(u.start_mana, 1),
                'casts': u.casts,
                'damage': round(u.damage, 1),
                'stunned': u.stunned_until > now + EPS,
                'burning': u.burn_until > now + EPS,
                'untargetable': u.untargetable_until > now + EPS,
                'invuln': u.state.get('invuln_until', 0.0) > now + EPS,
            } for u in units],
        }
