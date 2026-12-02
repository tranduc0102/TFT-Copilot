"""Compare explicitly supplied boards. No invented combat win probability.

Coordinates are local to each side: row 0 is the front, row 3 the back,
columns run left to right from that player's perspective.
"""
from collections import Counter
from .catalog import search_text


def canonical(catalog, name, kind):
    candidates = [e['data']['name'] for e in catalog.entries.values()
                  if e['kind'] == kind and search_text(name) in
                  (search_text(e['data']['name']), search_text(catalog.title(e)))]
    if len(set(candidates)) != 1:
        raise ValueError('Tên không khớp hoặc chưa rõ: ' + str(name))
    return candidates[0]


def validate_board(catalog, board):
    if not isinstance(board, list) or len(board) > 28:
        raise ValueError('Bàn đấu phải là danh sách tối đa 28 ô.')
    result, occupied, exclusive, names = [], set(), {}, set()
    for unit in board:
        if not isinstance(unit, dict):
            raise ValueError('Mỗi tướng phải có tên, sao, vị trí và đồ.')
        name = canonical(catalog, unit.get('unit', ''), 'units')
        if name in names:
            raise ValueError('Bản so sánh thử nghiệm chưa hỗ trợ hai tướng trùng tên trên cùng bàn.')
        names.add(name)
        entry = catalog.kn.index[name][1]
        star, pos, items = unit.get('star', 1), unit.get('pos'), unit.get('items', [])
        if type(star) is not int or not 1 <= star <= 4:
            raise ValueError('Số sao phải từ 1 đến 4.')
        if not isinstance(pos, list) or len(pos) != 2 or any(type(v) is not int for v in pos) or not (0 <= pos[0] < 4 and 0 <= pos[1] < 7):
            raise ValueError('Vị trí cần [hàng 0–3, cột 0–6], hàng 0 là tiền tuyến.')
        if tuple(pos) in occupied:
            raise ValueError('Hai tướng không thể cùng một ô.')
        occupied.add(tuple(pos))
        if not isinstance(items, list) or len(items) > 3:
            raise ValueError('Mỗi tướng có tối đa 3 trang bị.')
        items = [canonical(catalog, name, 'items') for name in items]
        group = entry.get('exclusive_group')
        if group and group in exclusive and exclusive[group] != name:
            raise ValueError('Không thể dùng đồng thời hai dạng ' + group + '.')
        if group:
            exclusive[group] = name
        result.append({'unit': name, 'star': star, 'pos': pos[:], 'items': items})
    return result


def trait_counts(catalog, board):
    counts, seen = Counter(), set()
    traits = {t['apiName']: t['name'] for t in catalog.kn.traits}
    for unit in board:
        name = unit['unit']
        if name in seen:
            continue
        seen.add(name)
        entry = catalog.kn.index[name][1]
        native = set(entry['traits'])
        contributed = native.copy()
        for item in unit['items']:
            contributed.update(traits[t] for t in catalog.kn.index[item][1].get('traits', []) if t in traits)
        for trait in contributed:
            api = next(t['apiName'] for t in catalog.kn.traits if t['name'] == trait)
            counts[trait] += unit['star'] if api == 'DA_KDA19' else 1
    return counts


def battlefield_position(pos, enemy=False):
    row, col = pos
    return (3 - row, 6 - col) if enemy else (4 + row, col)


def hex_distance(first, second):
    def axial(pos):
        row, col = pos
        return col - (row - (row & 1)) // 2, row
    a, b = axial(first), axial(second)
    dq, dr = a[0] - b[0], a[1] - b[1]
    return max(abs(dq), abs(dr), abs(dq + dr))


def compare(catalog, own, enemy):
    own, enemy = validate_board(catalog, own), validate_board(catalog, enemy)
    if not own or not enemy:
        raise ValueError('Cần ít nhất một tướng ở mỗi bên để so sánh.')
    def summary(board):
        counts = trait_counts(catalog, board)
        traits = []
        for trait in catalog.kn.traits:
            count = counts.get(trait['name'], 0)
            if count:
                traits.append({'name': trait['name'], 'count': count,
                               'active': max((t for t in trait['thresholds'] if t <= count), default=0)})
        return {'units': len(board), 'stars': dict(Counter(u['star'] for u in board)),
                'items': sum(len(u['items']) for u in board),
                'front': sum(u['pos'][0] <= 1 for u in board),
                'back': sum(u['pos'][0] >= 2 for u in board), 'traits': traits}
    positioning, gear = [], []
    for side, board, opponents in [('own', own, enemy), ('enemy', enemy, own)]:
        for unit in board:
            entry = catalog.kn.index[unit['unit']][1]
            stat = next((r for r in catalog.meta.get('units', []) if r['name'] == unit['unit']), {})
            common = stat.get('top_items', [])
            gear.append({'side': side, 'unit': unit['unit'], 'items': unit['items'],
                         'common_matches': [name for name in unit['items'] if name in common],
                         'common_items': common})
            if entry['stats']['range'] > 1:
                pos = battlefield_position(unit['pos'], side == 'enemy')
                nearest = min(hex_distance(pos, battlefield_position(o['pos'], side != 'enemy')) for o in opponents)
                positioning.append({'side': side, 'unit': unit['unit'], 'nearest_enemy_hexes': nearest,
                                    'back_row': unit['pos'][0] >= 2, 'base_range': entry['stats']['range']})
    own_summary, enemy_summary = summary(own), summary(enemy)
    return {'own': own_summary, 'enemy': enemy_summary,
            'difference': {key: own_summary[key] - enemy_summary[key] for key in ['units', 'items', 'front', 'back']},
            'gear': gear, 'positioning': positioning,
            'win_probability': None,
            'probability_reason': 'Chưa có mô phỏng giao tranh S19 đã kiểm chứng. Không suy ra % thắng từ tổng sao, đồ hoặc tỷ lệ thắng meta.',
            'limits': ['Chưa mô phỏng kỹ năng, mana, AI chọn mục tiêu, trang bị hay hiệu ứng tộc/hệ trong giao tranh.',
                       'Khoảng cách là hình học lúc bắt đầu; không dự đoán địch sẽ chọn đánh ai.',
                       'Collab, nâng cấp trong trận, lõi và các điều kiện mở khóa cần được kiểm tra riêng.',
                       'Đồ thường gặp là thống kê chung, không phải điểm tăng tỷ lệ thắng.']}
