"""Separate static S19 catalog coverage from executable combat mechanics."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def coverage(season=19):
    spec = json.loads((ROOT / 'simulation/upstream.json').read_text(encoding='utf-8'))
    pack = ROOT / f'data/packs/set{season}'
    version = json.loads((pack / 'version.json').read_text(encoding='utf-8'))
    rules = json.loads((ROOT / 'simulation/set19.json').read_text(encoding='utf-8')) if season == 19 else {'skills': {}, 'items': {}}
    groups = {}
    for kind in ['champions', 'traits', 'items', 'augments']:
        data = json.loads((pack / (kind + '.json')).read_text(encoding='utf-8'))
        rows = [row for group in data.values() for row in group] if isinstance(data, dict) else data
        implemented = rules['skills'] if kind == 'champions' else rules['items'] if kind == 'items' else {}
        groups[kind] = [{'apiName': row['apiName'], 'catalog_available': True,
                         'combat_implementation': 'experimental_partial' if row['apiName'] in implemented else 'missing'} for row in rows]
    return {'set': season, 'patch': version['patch'], 'source_commit': spec['commit'],
            'upstream_mechanics_sets': spec['mechanics_sets'],
            'catalog_entities': sum(len(rows) for rows in groups.values()),
            'implemented_combat_entities': 0, 'live_calibrated': False,
            'simulation_available': season == 19, 'complete_mechanics_available': False,
            'experimental_skill_entities': len(rules['skills']), 'experimental_item_entities': len(rules['items']),
            'basic_champion_entities': len(groups['champions']) if season == 19 else 0, 'runtime_llm_calls': 0,
            'reason': 'Engine nguồn chỉ có mùa 6/6.5. Mô hình S19 cục bộ có đánh thường và một phần kỹ năng/trang bị; chưa tính tộc/hệ, lõi hoặc đối chiếu trận thật.',
            'entities': groups}


def status_text(season=19):
    report = coverage(season)
    groups = report['entities']
    if season == 19:
        return (f"Mục Giả lập trận chiến: mô hình đánh thường {len(groups['champions'])} tướng, "
                f"{report['experimental_skill_entities']} kỹ năng và {report['experimental_item_entities']} đồ thử nghiệm. "
                'Chưa tính tộc/hệ, lõi; chưa xác nhận bằng trận thật.')
    return f'Mô phỏng S{season}: chưa hỗ trợ.'
