"""Shared manifest for locally bundled, original champion portraits."""
import json
from functools import lru_cache
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[1] / 'frontend/assets/set19'


@lru_cache(maxsize=2)
def records(kind='champions'):
    return {r['apiName']: r for r in json.loads((DIRECTORY / kind / 'sources.json').read_text(encoding='utf-8'))['images']}


def portrait_path(api, kind='champions'):
    record = records(kind).get(api)
    return DIRECTORY / kind / record['file'] if record else None


def portrait_url(api, kind='champions'):
    record = records(kind).get(api)
    return '/static/assets/set19/' + kind + '/' + record['file'] if record else ''
