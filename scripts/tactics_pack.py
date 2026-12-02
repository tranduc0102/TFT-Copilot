"""Build a season pack from tactics.tools' public, localized game catalog.

The remote scripts are parsed as data only; no JavaScript is executed. Fail
closed if their format, season membership or required fields change.
"""
import hashlib
import html
import json
import re
import urllib.request
from datetime import datetime, timezone

from .build_pack import clean_desc


class LiteralReader:
    """Small parser for the JSON-like catalog literals (!0/!1 and bare keys)."""
    def __init__(self, text, pos=0):
        self.text, self.pos = text, pos

    def value(self):
        s = self.text
        while self.pos < len(s) and s[self.pos].isspace():
            self.pos += 1
        start = self.pos
        ch = s[start:start + 1]
        if ch in ('{', '['):
            end, result = ('}', {}) if ch == '{' else (']', [])
            self.pos += 1
            if s[self.pos:self.pos + 1] == end:
                self.pos += 1
                return result
            while True:
                if ch == '{':
                    if s[self.pos:self.pos + 1] == '"':
                        key, length = json.JSONDecoder().raw_decode(s[self.pos:])
                        self.pos += length
                        if s[self.pos:self.pos + 1] != ':':
                            raise ValueError('Unsupported catalog key')
                        self.pos += 1
                    else:
                        match = re.match(r'(?:[A-Za-z_$][\w$]*|\d+):', s[self.pos:])
                        if not match:
                            raise ValueError('Unsupported catalog key')
                        self.pos += len(match[0])
                        key = match[0][:-1]
                    result[key] = self.value()
                else:
                    result.append(self.value())
                token = s[self.pos:self.pos + 1]
                self.pos += 1
                if token == end:
                    return result
                if token != ',':
                    raise ValueError('Unsupported catalog expression')
        if ch == '"':
            value, length = json.JSONDecoder().raw_decode(s[start:])
            self.pos += length
            return value
        for token, value in [('!0', True), ('!1', False), ('null', None)]:
            if s.startswith(token, start):
                self.pos += len(token)
                return value
        number = re.match(r'-?\d+(?:\.\d+)?', s[start:])
        if number:
            self.pos += len(number[0])
            return json.loads(number[0])
        raise ValueError('Unsupported catalog expression')


def parse_static(text, season, locale=None):
    if locale is None:
        match = re.search(rf'window\.data{season}\s*=\s*JSON\.parse\(`(.*?)`\)', text, re.S)
        if not match:
            raise ValueError('Unrecognized tactics.tools game data')
        data = json.loads(match[1])
        if not all(data.get(key) for key in ['units', 'traits', 'items', 'augments']):
            raise ValueError('Incomplete game data')
        return data
    result = {}
    for group in ['Units', 'Traits', 'Items', 'Augments']:
        match = re.search(rf'window\.s{season}{group}i18n\s*=\s*(\{{)', text)
        if not match:
            raise ValueError(f'Missing {locale}/{group} localization')
        result[group.lower()] = json.JSONDecoder().raw_decode(text[match.start(1):])[0]
    return result


def download(season):
    sources = {}
    def fetch(name, url):
        request = urllib.request.Request(url, headers={'User-Agent': 'TFT-Copilot/1.0 (manual data updater)'})
        with urllib.request.urlopen(request, timeout=90) as response:
            body = response.read()
        sources[name] = {'url': url, 'sha256': hashlib.sha256(body).hexdigest(),
                         'fetched_at': datetime.now(timezone.utc).isoformat()}
        return body.decode('utf-8')
    page = fetch('tactics_catalog_page', 'https://tactics.tools/info/units')
    app = re.search(r'src="([^"]+/_app-[^"]+\.js)"', page)
    if not app:
        raise ValueError('Cannot locate tactics.tools catalog')
    app_url = app[1] if app[1].startswith('https://') else 'https://tactics.tools' + app[1]
    catalog = fetch('tactics_catalog', app_url)
    base = f'https://ap.tft.tools/static/s{season}'
    data = parse_static(fetch('tactics_game_data', base + '/data.js'), season)
    locales = {loc: parse_static(fetch('tactics_locale_' + loc, base + '/' + loc + '.js'), season, loc)
               for loc in ['zh', 'vie', 'en']}
    return {'season': season, 'data': data, 'catalog': catalog, 'locales': locales}, sources


def catalog_entry(catalog, api, marker):
    match = re.search(r'(?<![\w])' + re.escape(api) + re.escape(marker), catalog)
    if not match:
        raise ValueError(f'Missing catalog metadata: {api}')
    return LiteralReader(catalog, match.start() + len(api) + 1).value()


def build(source, season):
    if source['season'] != season:
        raise ValueError('Wrong game-data season')
    data, catalog, locales = (source[key] for key in ['data', 'catalog', 'locales'])
    zh, vi = locales['zh'], locales['vie']
    names, labels, descriptions, abilities = {}, {}, {}, {}
    # Canonical names must be unique within a kind (Akali has two distinct forms).
    for group, rows in data.items():
        if group not in zh:
            continue
        counts = {}
        for api in rows:
            label = zh[group][api]
            counts[label] = counts.get(label, 0) + 1
        for api in rows:
            name, label = zh[group][api], vi[group][api]
            if counts[name] > 1:
                if group == 'units':
                    suffix = 'K/DA' if 'KDA' in api else 'True Damage'
                else:
                    suffix = api  # stable disambiguation; never merge distinct augment IDs
                name, label = f'{name} ({suffix})', f'{label} ({suffix})'
            names[api] = name
            labels[name] = label
            if api + '_desc' in vi[group]:
                descriptions[api] = html.unescape(clean_desc(vi[group][api + '_desc']))
    champions = []
    for api, row in data['units'].items():
        info = catalog_entry(catalog, api, ':{tier:')
        if season * 10 not in info['sets'] or info.get('version') or info.get('special'):
            raise ValueError(f'Unsupported unit catalog variant: {api}')
        if len(info['traits']) != 1:
            raise ValueError(f'Ambiguous unit traits: {api}')
        stats = row['stats']
        code = int(row['code'], 16)
        if not 0 < code < 4096:
            raise ValueError(f'Invalid planner code: {api}')
        ability = zh['units']
        abilities[api] = vi['units'].get(api + '_ability', '')
        requirement = data.get('unlocks', {}).get(api, {})
        if bool(info.get('unlock')) != bool(requirement):
            raise ValueError(f'Missing unlock requirement: {api}')
        parts = requirement.get('parts', [])
        if requirement and (not isinstance(parts, list) or not parts or not all(isinstance(p, str) and p for p in parts)):
            raise ValueError(f'Invalid unlock conditions: {api}')
        champions.append({'name': names[api], 'apiName': api, 'cost': info.get('cost', info['tier']),
            'traits': [names[t] for t in info['traits'][0]],
            'ability_name': ability.get(api + '_ability', ''),
            'ability_desc': html.unescape(clean_desc(ability.get(api + '_desc', ''))),
            'stats': {'hp': stats['hp'], 'ad': stats['damage'], 'as': stats['attackSpeed'],
                      'armor': stats['armor'], 'mr': stats['magicResist'], 'range': stats['range'],
                      'mana': f"{stats['initialMana']}/{stats['mana']}"},
            'planner_code': code, 'icon': f'https://ap.tft.tools/img/s99/face/{api.lower()}.jpg',
            'unlock': parts, 'unlock_level': requirement.get('lvl'), 'unlock_locale': 'en',
            **({'exclusive_group': 'Akali'} if api in ['DA_AkaliKDA19', 'DA_Akali_TrueDamage19'] else {})})
    traits = []
    used = {t for c in champions for t in c['traits']}
    for api in data['traits']:
        versions = catalog_entry(catalog, api, ':[{sets:')
        versions = [v for v in versions if season * 10 in v['sets']]
        if len(versions) != 1:
            raise ValueError(f'Ambiguous trait season: {api}')
        info = versions[0]
        if len(info['tiers']) > len(info['styles']):
            raise ValueError(f'Invalid trait thresholds: {api}')
        traits.append({'name': names[api], 'apiName': api,
            'desc': html.unescape(clean_desc(zh['traits'].get(api + '_desc', ''))),
            'thresholds': info['tiers'], 'effects': [{'minUnits': n, 'style': s, 'variables': {}}
                for n, s in zip(info['tiers'], info['styles'])], 'in_use': names[api] in used, 'icon': ''})
    items = {cat: [] for cat in ['component', 'craftable', 'emblem', 'artifact', 'support', 'radiant']}
    # Recipes use one-based component slots, not the zero-based item IDs.
    components = {r['id'] + 1: api for api, r in data['items'].items() if 'Component' in r['tags']}
    # The catalog maps emblem IDs to traits, including exceptions to naming.
    marker = catalog.index('itemTraits:') + len('itemTraits:')
    mapping = catalog[marker:catalog.index('}', catalog.index(f'{season * 10}:{{', marker)) + 1]
    item_traits = catalog_entry(mapping, str(season * 10), ':{')
    for api, row in data['items'].items():
        tags = set(row['tags'])
        cat = next((cat for tag, cat in [('Component', 'component'), ('CraftableEmblem', 'emblem'),
            ('ElusiveEmblem', 'emblem'), ('Craftable', 'craftable'), ('Artifact', 'artifact'),
            ('Radiant', 'radiant')] if tag in tags), None)
        if cat is None:
            if row['from']:
                cat = 'craftable'  # Tactician's Crown/Cape/Shield
            else:
                continue  # consumables and special non-equippable objects
        trait_api = item_traits.get(api)
        if cat == 'emblem' and trait_api not in data['traits']:
            raise ValueError(f'Missing emblem trait: {api}')
        items[cat].append({'name': names[api], 'apiName': api,
            'desc': html.unescape(clean_desc(zh['items'].get(api + '_desc', ''))),
            'composition': [names[components[i]] for i in row['from']],
            'traits': [trait_api] if trait_api else [], 'unique': False,
            'icon': f'https://ap.tft.tools/img/items_s14/{api}.png'})
    augments = [{'name': names[api], 'apiName': api,
        'desc': html.unescape(clean_desc(zh['augments'][api + '_desc'])),
        'tier': {1: '银', 2: '金', 3: '彩'}[row['rank']], 'traits': [], 'icon': ''}
        for api, row in data['augments'].items()]
    localization = {'set': season, 'locale': 'vi_vn', 'names': labels,
                    'descriptions': descriptions, 'ability_names': abilities, 'retired_names': {}}
    return sorted(champions, key=lambda c: (c['cost'], c['name'])), traits, items, augments, localization
