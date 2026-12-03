"""Local, explicit S19 experimental combat model. Never a live probability API.

The basic mode deliberately has no abilities. The skills mode requires a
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


def hex_line(start, end):
    """Center-to-center hex ray. Does not model continuous projectile width."""
    def cube(pos):
        col, row = pos; q = col - (row-(row & 1))//2
        return q, -q-row, row
    a, b = cube(start), cube(end); steps = distance(start, end)
    if not steps: return [start]
    result = []
    for i in range(steps+1):
        v = [a[j]+(b[j]-a[j])*i/steps for j in range(3)]
        rounded = [round(x) for x in v]
        largest = max(range(3), key=lambda j: abs(rounded[j]-v[j]))
        rounded[largest] = -sum(rounded[j] for j in range(3) if j != largest)
        q, _, row = rounded
        result.append((q+(row-(row & 1))//2, row))
    return result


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
    ap: float = 100
    crit: float = .25
    crit_multiplier: float = 1.4
    mana_regen: float = 0
    damage_reduction: float = 0
    base_attack_speed: float = 1
    attack_at: float = 0
    move_at: float = 0
    locked_until: float = 0
    mana_locked_until: float = 0
    stunned_until: float = 0
    weaken_until: float = 0
    armor_shred_until: float = 0
    mr_shred_until: float = 0
    target: object = None
    attacks: int = 0
    casts: int = 0
    damage: float = 0
    healing: float = 0
    shielding: float = 0
    shields: list = field(default_factory=list)


class Season19:
    def __init__(self):
        pack = ROOT / 'data/packs/set19'
        self.rules = json.loads((ROOT / 'simulation/set19.json').read_text(encoding='utf-8'))
        for name, expected in self.rules['catalog_sha256'].items():
            if hashlib.sha256((pack / name).read_text(encoding='utf-8').encode()).hexdigest() != expected:
                raise ValueError('Dữ liệu mùa 19 đã đổi. Cần cập nhật bộ quy tắc mô phỏng trước khi chạy: ' + name)
        self.champions = json.loads((pack / 'champions.json').read_text(encoding='utf-8'))
        self.names = json.loads((pack / 'localization.vi.json').read_text(encoding='utf-8'))['names']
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
        self.a = self.rules['assumptions']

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
            groups.add(unit.get('exclusive_group')); names.add(unit['apiName']); occupied.add(tuple(pos))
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
            if mode == 'skills' and api not in self.rules['skills']:
                raise ValueError('Chưa có kỹ năng thử nghiệm: ' + self.names.get(unit['name'], unit['name']) + '. Chọn chế độ Chỉ đánh thường hoặc tướng đã hỗ trợ.')
            if mode == 'skills' and any(len(values) < star for values in self.rules['skills'][api]['values']):
                raise ValueError('Chưa có thông số kỹ năng ở mức sao đã chọn.')
            result.append({'data': unit, 'star': star, 'pos': pos[:], 'items': selected, 'side': side})
        return result

    def fighter(self, entry, identity):
        data, star, side = entry['data'], entry['star'], entry['side']
        st, row, col = data['stats'], *entry['pos']
        start, mana = map(float, st['mana'].split('/'))
        hp = st['hp'] * self.a['hp_per_star'] ** (star - 1)
        f = Fighter(identity, side, self.names.get(data['name'], data['name']), data['apiName'], star,
                    (6 - col, 3 - row) if side else (col, 4 + row), hp, hp,
                    st['ad'] * self.a['ad_per_star'] ** (star - 1), st['as'], st['armor'], st['mr'],
                    st['range'], start, mana, Counter(entry['items']), self.rules['skills'].get(data['apiName'], {}).get('role', 'marksman'))
        sums = Counter()
        for item in entry['items']:
            sums.update(self.rules['items'][item]['stats'])
        f.max_hp += sums['scaleHealth']; f.hp = f.max_hp
        f.max_hp *= 1 + .18 * f.items['DA_WarmogsArmor'] + .06 * f.items['DA_DragonsClaw']; f.hp = f.max_hp
        f.ad *= (1 + sums['scaleAD'] / 100) * (1 + .15 * f.items['DA_Deathblade'])
        f.ap = (100 + sums['scaleAP']) * (1 + .15 * f.items['DA_RabadonsDeathcap'])
        f.attack_speed *= 1 + sums['scaleAS'] / 100
        f.base_attack_speed = st['as']
        f.armor += sums['scaleArmor']; f.mr += sums['scaleMR']
        f.mana_regen = sums['TFTManaRegen'] + (2 if f.role == 'caster' else 0)
        f.crit = min(1, self.a['crit_chance'] + sums['scaleCrit'] / 100)
        f.crit_multiplier = self.a['crit_multiplier']
        precision = f.items['DA_JeweledGauntlet'] + f.items['DA_InfinityEdge']
        f.crit_multiplier += max(0, precision - 1) * .1
        f.damage_reduction = sums['scaleDR'] / 100
        f.mana = min(f.max_mana, f.mana + 10 * f.items['DA_BlueBuff'])
        return f

    def simulate(self, own, enemy, *, trials=100, seed=1901, mode='skills', max_seconds=60,
                 progress=None, cancelled=None):
        if mode not in ['basic', 'skills']:
            raise ValueError('Chế độ cần là basic hoặc skills.')
        if type(trials) is not int or not 1 <= trials <= 1000 or type(seed) is not int or not 0 <= seed <= 4294967295:
            raise ValueError('Số lượt 1–1000, seed 0–4294967295.')
        if type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or not 1 <= max_seconds <= 120:
            raise ValueError('Giới hạn giao tranh cần 1–120 giây.')
        prepared = self.prepare(own, 0, mode) + self.prepare(enemy, 1, mode)
        totals, wins, draws, unresolved, elapsed_total = {}, [0, 0], 0, 0, 0
        replay = None; started = time.perf_counter()
        for trial in range(trials):
            if cancelled and cancelled():
                raise Cancelled('Đã dừng mô phỏng.')
            units = [self.fighter(entry, i) for i, entry in enumerate(prepared)]
            outcome, seconds, frames = self.combat(units, random.Random((seed + trial) & 0xFFFFFFFF),
                                                    mode, max_seconds, trial == 0, cancelled)
            if outcome in (0, 1): wins[outcome] += 1
            elif outcome == 'draw': draws += 1
            else: unresolved += 1
            elapsed_total += seconds
            if trial == 0: replay = frames
            for f in units:
                row = totals.setdefault(f.id, {'side': f.side, 'unit': f.name, 'apiName': f.api,
                    'star': f.star, 'damage': 0, 'healing': 0, 'shielding': 0, 'attacks': 0, 'casts': 0, 'remaining_hp': 0})
                for key, value in [('damage', f.damage), ('healing', f.healing), ('shielding', f.shielding),
                                   ('attacks', f.attacks), ('casts', f.casts), ('remaining_hp', f.hp)]:
                    row[key] += value / trials
            if progress and ((trial + 1) % 5 == 0 or trial + 1 == trials): progress(trial + 1, trials)
        percent = None if unresolved else wins[0] * 100 / trials
        interval = None
        if percent is not None:
            p, z = wins[0] / trials, 1.959963984540054
            den = 1 + z*z/trials; centre = (p + z*z/(2*trials))/den
            margin = z*math.sqrt(p*(1-p)/trials + z*z/(4*trials*trials))/den
            interval = [max(0, (centre-margin)*100), min(100, (centre+margin)*100)]
        return {'set': 19, 'patch': self.rules['patch'], 'model_version': self.rules['model_version'],
                'mode': mode, 'trials': trials, 'seed': seed, 'own_wins': wins[0], 'enemy_wins': wins[1],
                'draws': draws, 'unresolved': unresolved, 'model_win_pct': percent, 'model_sampling_interval_95': interval,
                'live_win_probability': None, 'live_calibrated': False, 'runtime_llm_calls': 0,
                'mean_combat_seconds': elapsed_total / trials, 'compute_seconds': time.perf_counter() - started,
                'units': list(totals.values()), 'replay': replay,
                'limitations': self.limitations(mode), 'assumptions': self.a.copy(),
                'input': {'own': own, 'enemy': enemy}, 'catalog_sha256': self.rules['catalog_sha256']}

    def limitations(self, mode):
        return [('Chỉ đánh thường; toàn bộ kỹ năng và nội tại tướng bị tắt.' if mode == 'basic' else
                 '7 kỹ năng thử nghiệm; timing và đường đạn được đơn giản hóa. Elise xét kẻ chặn đầu tiên trên đường hex, chưa tính bề rộng/tốc độ đạn thật.'),
                'Chưa tính hiệu ứng tộc/hệ, lõi, mở khóa, nâng cấp trong trận, trang bị ngoài danh sách hỗ trợ hoặc sức mạnh tích lũy từ vòng trước.',
                'Mana nhận khi bị đánh, nhịp di chuyển, khóa mana/tung chiêu, chí mạng và tăng chỉ số theo sao dùng tham số mô hình chưa hiệu chuẩn S19.',
                'Mô hình chọn địch gần nhất, va chạm ô và BFS; chưa áp dụng ưu tiên mục tiêu theo vai trò hay đạn bay thật.',
                'Chưa có overtime; hết thời gian được tính chưa phân định. % chỉ thuộc mô hình, chưa được đối chiếu trận thật.']

    def combat(self, units, rng, mode, limit, record, cancelled):
        dt = self.a['tick_seconds']; frames = []; pending = []; events = []; effects = []
        def alive(side=None): return [u for u in units if u.hp > 0 and (side is None or u.side == side)]
        def gain_mana(f, amount, now):
            if f.max_mana and now >= f.mana_locked_until:
                f.mana = min(f.max_mana, f.mana + amount)
        def heal(f, amount):
            amount = max(0, min(amount, f.max_hp - f.hp)); f.hp += amount; f.healing += amount
        def shield(f, amount, until, owner):
            f.shields.append([amount, until]); owner.shielding += amount
        def value(f, index): return self.rules['skills'][f.api]['values'][index][f.star - 1] * f.ap / 100
        def hit(source, target, amount, kind='magic', attack=False, stun=0, chain=False):
            events.append((source, target, amount, kind, attack, stun, chain))
        def nearby(target, team, radius=1): return [f for f in alive(team) if distance(f.pos, target.pos) <= radius]
        def mark(kind, source, target=None, radius=0):
            if record:
                effects.append({'kind': kind, 'side': source.side, 'source': list(source.pos),
                    'center': list((target or source).pos), 'radius': radius, 'expires': now+.6})
        for tick in range(math.ceil(limit / dt) + 1):
            now = tick * dt
            effects[:] = [effect for effect in effects if effect['expires'] > now][-128:]
            if cancelled and tick % 10 == 0 and cancelled(): raise Cancelled('Đã dừng mô phỏng.')
            living = alive()
            teams = {u.side for u in living}
            if len(teams) < 2:
                outcome = next(iter(teams)) if teams else 'draw'
                if record: frames.append(self.frame(now, units, effects))
                return outcome, now, frames
            if tick == math.ceil(limit / dt): break
            events.clear()
            for u in living:
                u.shields[:] = [s for s in u.shields if s[1] > now and s[0] > 0]
                if tick and now >= u.mana_locked_until: gain_mana(u, u.mana_regen * dt, now)
                if tick and tick % 10 == 0:
                    heal(u, (u.max_hp-u.hp)*.02*u.items['DA_SpiritVisage'])
                    if tick % 20 == 0: heal(u, u.max_hp*.025*u.items['DA_DragonsClaw'])
                    if tick % 50 == 0: u.ap += 20*u.items['DA_ArchangelsStaff']
                    if mode == 'skills' and u.api == 'DA_Kennen19':
                        mark('pulse', u, radius=1)
                        for enemy in nearby(u, 1-u.side): hit(u, enemy, value(u, 1))
            # Randomize movement arbitration, independently of team insertion order.
            order = living[:]; rng.shuffle(order)
            for u in order:
                if now < max(u.stunned_until, u.locked_until): continue
                enemies = alive(1-u.side)
                if u.target not in enemies:
                    nearest = min(distance(u.pos, e.pos) for e in enemies)
                    u.target = rng.choice([e for e in enemies if distance(u.pos, e.pos) == nearest])
                target = u.target
                if distance(u.pos, target.pos) > u.attack_range:
                    if now >= u.move_at:
                        blocked = {f.pos for f in living if f is not u}
                        step = self.path_step(u.pos, target.pos, u.attack_range, blocked, rng)
                        if step is not None: u.pos = step
                        u.move_at = now + self.a['move_seconds_per_hex']
                    continue
                if mode == 'skills' and u.max_mana > 0 and u.mana >= u.max_mana:
                    u.mana = 0; u.casts += 1
                    u.locked_until = now + self.a['cast_lock_seconds']
                    u.mana_locked_until = now + self.a['mana_lock_seconds']
                    u.attack_at = max(u.attack_at, u.locked_until)
                    if u.api == 'DA_Elise19':
                        if u.casts == 1:
                            added = value(u, 0); u.max_hp += added; u.hp += added
                        else: heal(u, value(u, 2))
                        most = max(e.damage for e in enemies)
                        target = rng.choice([e for e in enemies if e.damage == most])
                        target = first_intercept(u.pos, target, enemies)
                        mark('web', u, target)
                        hit(u, target, value(u, 1), stun=1.5)
                    elif u.api == 'DA_Lillia19':
                        mark('swing', u, target, radius=1)
                        heal(u, value(u, 0))
                        for e in nearby(target, 1-u.side):
                            hit(u, e, value(u, 1)); e.weaken_until = now + 5
                    elif u.api == 'DA_Neeko19':
                        mark('confetti', u, target)
                        for _ in range(3): hit(u, target, value(u, 0))
                    elif u.api == 'DA_Taric19':
                        mark('shield', u)
                        shield(u, value(u, 0), now+4, u)
                        allies = [a for a in nearby(u, u.side, 2) if a is not u and a.hp < a.max_hp]
                        if allies:
                            ally = min(allies, key=lambda a: a.hp/a.max_hp)
                            shield(ally, value(u, 0), now+4, u); mark('shield', u, ally)
                    elif u.api == 'DA_Ziggs19':
                        mark('bomb', u, target, radius=1)
                        hit(u, target, value(u, 1))
                        for e in nearby(target, 1-u.side):
                            if e is not target: hit(u, e, value(u, 2))
                    elif u.api == 'DA_Karthus19':
                        pending.append((now + .5, u, target, value(u, 0)))
                    continue
                if now >= u.attack_at:
                    crit = rng.random() < u.crit
                    hit(u, target, u.ad*(u.crit_multiplier if crit else 1), 'physical', attack=True)
                    u.attacks += 1
                    mana = {'tank': 5, 'caster': 7, 'marksman': 10}.get(u.role, 10)
                    mana += 5*u.items['DA_SpearOfShojin'] + (4 if crit else 2)*u.items['DA_NashorsTooth']
                    gain_mana(u, mana, now)
                    rage = .07 * int(now) * u.items['DA_GuinsoosRageblade']
                    u.attack_at = now + 1 / min(5, u.attack_speed + u.base_attack_speed*rage)
                    if mode == 'skills' and u.api == 'DA_Ziggs19': hit(u, target, value(u, 0))
            future = []
            for at, source, target, amount in pending:
                if at > now: future.append((at, source, target, amount)); continue
                if source.hp > 0:
                    if target.hp <= 0:
                        available = alive(1-source.side)
                        if not available: continue
                        target = rng.choice(available)
                    hit(source, target, amount, chain=True)
                    mark('blast', source, target)
            pending = future
            # Every attack intent was generated before damage/deaths are resolved,
            # so two lethal attacks in this tick can produce a draw.
            rng.shuffle(events)
            for source, target, amount, kind, attack, stun, chain in events:
                if target.hp <= 0: continue
                raw_amount = amount
                if mode == 'skills' and target.api == 'DA_Kennen19': amount = max(0, amount - 7 - value(target, 0))
                if kind == 'magic' and source.items['DA_JeweledGauntlet'] + source.items['DA_InfinityEdge'] and rng.random() < source.crit:
                    amount *= source.crit_multiplier
                amp = 1 if source.weaken_until <= now else .9
                if attack and source.items['DA_LastWhisper']: target.armor_shred_until = now + 3
                if source.items['DA_VoidStaff']: target.mr_shred_until = now + 5
                resistance = target.armor*(.7 if target.armor_shred_until > now else 1) if kind == 'physical' else target.mr*(.7 if target.mr_shred_until > now else 1)
                targeting = sum(e.target is target for e in living if e.side != target.side)
                resistance += 10*targeting*target.items['DA_GargoyleStoneplate']
                amount *= resistance_multiplier(resistance) * amp * (1-target.damage_reduction)
                before = target.hp; left = amount
                for s in target.shields:
                    absorbed = min(s[0], left); s[0] -= absorbed; left -= absorbed
                target.hp = max(0, target.hp-left)
                source.damage += min(amount, before + max(0, amount-left))
                if target.role == 'tank': gain_mana(target, amount*self.a['tank_mana_per_damage'], now)
                if stun: target.stunned_until = max(target.stunned_until, now+stun)
                if before > 0 and target.hp <= 0:
                    if mode == 'skills' and source.api == 'DA_Neeko19' and not attack: source.ap += 1
                    if chain:
                        enemies = alive(1-source.side)
                        if enemies: pending.append((now+.5, source, rng.choice(enemies), raw_amount*.7))
            if record and tick % 5 == 0: frames.append(self.frame(now, units, effects))
        if record: frames.append(self.frame(limit, units, effects))
        return None, limit, frames

    @staticmethod
    def path_step(start, target, attack_range, blocked, rng):
        queue = deque([(start, None)]); visited = {start}
        while queue:
            pos, first = queue.popleft()
            if pos != start and distance(pos, target) <= attack_range: return first
            neighbors = NEIGHBORS[pos][:]; rng.shuffle(neighbors)
            for cell in neighbors:
                if cell in visited or cell in blocked: continue
                visited.add(cell); queue.append((cell, first or cell))
        return None

    @staticmethod
    def frame(now, units, effects=()):
        return {'time': round(now, 2), 'effects': [dict(effect) for effect in effects], 'units': [{'id': u.id, 'side': u.side, 'name': u.name, 'apiName': u.api, 'star': u.star,
                'items': list(u.items.elements()),
                'pos': list(u.pos), 'hp': round(u.hp, 2), 'max_hp': round(u.max_hp, 2),
                'shield': round(sum(s[0] for s in u.shields), 2), 'mana': round(u.mana, 2),
                'max_mana': u.max_mana, 'casts': u.casts} for u in units]}
