"""Separate static S19 catalog coverage from executable combat mechanics."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def coverage(season=19):
    spec = json.loads((ROOT / 'simulation/upstream.json').read_text(encoding='utf-8'))
    pack = ROOT / f'data/packs/set{season}'
    version = json.loads((pack / 'version.json').read_text(encoding='utf-8'))
    rules = json.loads((ROOT / 'simulation/set19.json').read_text(encoding='utf-8')) if season == 19 else {'skills': {}, 'items': {}}
    loc = json.loads((pack / 'localization.vi.json').read_text(encoding='utf-8')) if (pack / 'localization.vi.json').exists() else {}
    descs = loc.get('descriptions', {})
    groups = {}
    passive_total = 0
    passive_impl = 0
    for kind in ['champions', 'traits', 'items', 'augments']:
        data = json.loads((pack / (kind + '.json')).read_text(encoding='utf-8'))
        rows = [row for group in data.values() for row in group] if isinstance(data, dict) else data
        implemented = (
            rules['skills'] if kind == 'champions'
            else rules.get('traits', {}) if kind == 'traits'
            else rules['items'] if kind == 'items'
            else rules.get('augments', {})
        )
        entries = []
        for row in rows:
            api = row['apiName']
            if kind == 'augments':
                aug_meta = implemented.get(api, {})
                status = 'experimental_partial' if aug_meta.get('kind') == 'combat' else 'missing'
                entry = {'apiName': api, 'catalog_available': True, 'combat_implementation': status, 'augment_kind': aug_meta.get('kind', 'economy')}
            else:
                entry = {'apiName': api, 'catalog_available': True,
                         'combat_implementation': 'experimental_partial' if api in implemented else 'missing'}
            if kind == 'champions':
                desc = descs.get(api, row.get('ability_desc', ''))
                has_passive = ('Nội Tại' in desc or 'Nội tại' in desc or '被动' in row.get('ability_desc', ''))
                entry['has_passive'] = has_passive
                entry['passive_implementation'] = ('experimental_partial' if api in implemented else 'missing') if has_passive else 'none'
                if has_passive:
                    passive_total += 1
                    if api in implemented:
                        passive_impl += 1
            entries.append(entry)
        groups[kind] = entries
    aug_rules = rules.get('augments', {})
    combat_augs = sum(1 for a in aug_rules.values() if a.get('kind') == 'combat')
    return {'set': season, 'patch': version['patch'], 'source_commit': spec['commit'],
            'upstream_mechanics_sets': spec['mechanics_sets'],
            'catalog_entities': sum(len(rows) for rows in groups.values()),
            'implemented_combat_entities': 0, 'live_calibrated': False,
            'simulation_available': season == 19, 'complete_mechanics_available': False,
            'experimental_skill_entities': len(rules['skills']),
            'experimental_trait_entities': len(rules.get('traits', {})),
            'experimental_item_entities': len(rules['items']),
            'experimental_augment_entities': len(aug_rules),
            'experimental_combat_augment_entities': combat_augs,
            'passive_champions_total': passive_total, 'experimental_passive_entities': passive_impl,
            'basic_champion_entities': len(groups['champions']) if season == 19 else 0, 'runtime_llm_calls': 0,
            'reason': f'Engine nguồn chỉ có mùa 6/6.5. Mô hình S19 cục bộ có kỹ năng/nội tại/tộc-hệ, {len(rules["items"])} trang bị và {combat_augs}/{len(aug_rules)} lõi giao tranh thử nghiệm; chưa đối chiếu trận thật.',
            'entities': groups}


def status_text(season=19):
    report = coverage(season)
    groups = report['entities']
    if season == 19:
        return (f"Mục Giả lập trận chiến: {report['experimental_skill_entities']}/{len(groups['champions'])} kỹ năng & nội tại, "
                f"{report['experimental_trait_entities']}/{len(groups['traits'])} tộc/hệ, "
                f"{report['experimental_item_entities']}/{len(groups['items'])} trang bị và "
                f"{report['experimental_combat_augment_entities']}/{len(groups['augments'])} lõi giao tranh thử nghiệm; "
                'chưa xác nhận bằng trận thật.')
    return f'Mô phỏng S{season}: chưa hỗ trợ.'
