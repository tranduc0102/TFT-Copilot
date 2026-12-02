"""Localized reference data and descriptive statistics, independent of the UI."""
import html
import json
import math
import unicodedata
from pathlib import Path

import yaml
from backend.knowledge import Knowledge

ROOT = Path(__file__).resolve().parents[1]
KINDS = {'comps': 'Đội hình', 'units': 'Tướng', 'items': 'Trang bị',
         'augments': 'Lõi', 'traits': 'Tộc / hệ'}


def search_text(value):
    value = unicodedata.normalize('NFD', str(value).lower().replace('đ', 'd'))
    return ''.join(ch for ch in value if unicodedata.category(ch) != 'Mn')


def win_interval(win_pct, games):
    """Approximate Wilson 95% interval; percentages in the feed are rounded."""
    if games <= 0 or not 0 <= win_pct <= 100:
        raise ValueError('Invalid observed win statistics')
    p, z = win_pct / 100, 1.959963984540054
    denominator = 1 + z * z / games
    centre = (p + z * z / (2 * games)) / denominator
    margin = z * math.sqrt(p * (1 - p) / games + z * z / (4 * games * games)) / denominator
    return max(0, (centre - margin) * 100), min(100, (centre + margin) * 100)


class Catalog:
    def __init__(self, season=None):
        if season is None:
            season = yaml.safe_load((ROOT / 'config.yaml').read_text(encoding='utf-8'))['set']
        self.kn = Knowledge(season)
        self.meta, self.version = self.kn.meta_stats, self.kn.version
        self.vi = json.loads((ROOT / f'data/packs/set{season}/localization.vi.json').read_text(encoding='utf-8'))
        self.entries = {}
        by_stat = {kind: {row['name']: row for row in self.meta.get(kind, [])}
                   for kind in ['units', 'items', 'augment_tiers']}
        for row in self.meta.get('comps', []):
            self.add('comps', row, row, 'comp:' + row['team_code'])
        for kind, rows in [('units', self.kn.champions), ('traits', self.kn.traits),
                           ('augments', self.kn.augments),
                           ('items', [r for group in self.kn.items.values() for r in group])]:
            for row in rows:
                stat_kind = 'augment_tiers' if kind == 'augments' else kind
                self.add(kind, row, by_stat.get(stat_kind, {}).get(row['name']), kind + ':' + row['apiName'])

    def name(self, canonical):
        return self.vi['names'].get(canonical, canonical)

    def title(self, entry):
        row = entry['data']
        return ' / '.join(self.name(c['name']) for c in row['core'][:2]) if entry['kind'] == 'comps' else self.name(row['name'])

    def add(self, kind, data, stats, key):
        entry = {'key': key, 'kind': kind, 'data': data, 'stats': stats}
        text = self.title(entry) + ' ' + data.get('name', '')
        if kind == 'comps':
            text += ' ' + ' '.join(data['team']) + ' ' + ' '.join(self.name(n) for n in data['team'])
        else:
            text += ' ' + ' '.join(self.name(n) for n in data.get('traits', []))
        entry['search'] = search_text(text)
        self.entries[key] = entry

    def query(self, kind='comps', text='', minimum=100, sort='avg_placement', pins=None):
        query = search_text(text)
        rows = [e for e in self.entries.values() if (kind == 'pins' and e['key'] in (pins or []) or e['kind'] == kind)
                and query in e['search']]
        if kind in ['comps', 'units', 'items']:
            # Unmeasured records remain searchable when the sample filter is zero.
            rows = [e for e in rows if (e['stats'] or {}).get('games', 0) >= minimum]
        if sort in ('win_pct', 'top4_pct', 'avg_placement'):
            sign = 1 if sort == 'avg_placement' else -1
            rows.sort(key=lambda e: (e['stats'] is None or sort not in e['stats'],
                                    sign * (e['stats'] or {}).get(sort, 0), self.title(e)))
        else:
            rows.sort(key=self.title)
        return rows

    def details(self, entry):
        """Escaped HTML: public descriptions are content, never markup/code."""
        row, kind = entry['data'], entry['kind']
        esc = lambda text: html.escape(str(text))
        names = lambda values: ', '.join(self.name(n) for n in values)
        blocks = []
        if kind == 'comps':
            blocks += [('Nhóm đội hình • nhiều biến thể', names(row['team'])),
                       ('Bàn đại diện', f"{row['representative_board_games']:,} trận · Hạng TB {row['representative_board_avg_placement']:.2f}"),
                       ('Cách đọc', 'Tỷ lệ thắng và top 4 phía trên thuộc cả nhóm. Bàn đại diện có mẫu riêng; nguồn chưa cung cấp tỷ lệ thắng riêng của bàn này.')]
        else:
            description = self.vi.get('descriptions', {}).get(row['apiName'], '')
            if kind == 'units':
                st = row['stats']
                blocks += [('Tộc / hệ', names(row['traits'])),
                           ('Chỉ số cơ bản', f"{row['cost']} vàng · Máu {st['hp']} · AD {st['ad']} · AS {st['as']} · Năng lượng {st['mana']}"),
                           (self.vi.get('ability_names', {}).get(row['apiName'], 'Kỹ năng'), description)]
                if row.get('unlock'):
                    blocks += [('🔒 Mở khóa • điều kiện nguồn bằng tiếng Anh', '\n'.join(row['unlock'])
                                + (f"\nCấp mở khóa: {row['unlock_level']}" if row.get('unlock_level') else ''))]
            elif kind == 'items':
                if row.get('composition'):
                    blocks.append(('Công thức', ' + '.join(self.name(n) for n in row['composition'])))
                blocks.append(('Hiệu ứng', description))
            elif kind == 'augments':
                tier = {'银': 'Bạc', '金': 'Vàng', '彩': 'Kim cương'}.get(row.get('tier'), '')
                blocks += [('Phẩm chất', tier), ('Hiệu ứng', description)]
                blocks.append(('Đánh giá chuyên gia', 'MetaTFT • tier ' + entry['stats']['tier'] if entry['stats'] else 'Chưa có xếp hạng khớp trong snapshot.'))
                blocks.append(('Giới hạn', 'Tier chuyên gia không phải tỷ lệ thắng. Nguồn không cung cấp tỷ lệ thắng lõi để hiển thị.'))
            elif kind == 'traits':
                blocks += [('Mốc kích hoạt', ' / '.join(map(str, row['thresholds']))), ('Hiệu ứng', description)]
        stats = entry['stats'] or {}
        if stats.get('top_items'):
            blocks.append(('Trang bị thường gặp trong dữ liệu', names(stats['top_items'])))
        if stats.get('top_users'):
            blocks.append(('Tướng thường mang', names(stats['top_users'])))
        if 'games' in stats:
            low, high = win_interval(stats['win_pct'], stats['games'])
            blocks.append(('Độ bất định của mẫu', f"Khoảng 95% xấp xỉ của tỷ lệ thắng quan sát: {low:.1f}–{high:.1f}%. "
                           'Tính từ tỷ lệ đã làm tròn; không phải xác suất thắng trận hiện tại.'))
            if stats['games'] < 300:
                blocks.append(('Mẫu nhỏ', 'Dưới 300 trận. Kết quả dễ dao động; đừng chọn chỉ vì tỷ lệ thắng cao.'))
            blocks.append(('Nguồn thống kê', f"{stats['source']} · patch {self.meta['patch']} · Ranked · Diamond+ · toàn cầu. "
                           'Đây là mối liên hệ trong dữ liệu, không chứng minh tướng/trang bị tự làm tăng tỷ lệ thắng.'))
        return ''.join('<h3>' + esc(title) + '</h3><p>' + esc(body).replace('\n', '<br>') + '</p>'
                       for title, body in blocks if body)
