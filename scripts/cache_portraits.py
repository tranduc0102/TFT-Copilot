"""Cache original S19 champion portraits for offline web/native display."""
import concurrent.futures
import argparse
import hashlib
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--items', action='store_true')
    args = parser.parse_args()
    kind = 'items' if args.items else 'champions'
    destination = ROOT / 'frontend/assets/set19' / kind
    destination.mkdir(parents=True, exist_ok=True)
    units = json.loads((ROOT / f'data/packs/set19/{kind}.json').read_text(encoding='utf-8'))
    if args.items: units = [row for group in units.values() for row in group]
    def fetch(unit):
        url = unit['icon']
        if not url.startswith('https://ap.tft.tools/img/'):
            raise ValueError('Unexpected portrait host: ' + url)
        request = urllib.request.Request(url, headers={'User-Agent': 'TFT-Copilot local portrait cache'})
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = response.read(1048577)
        if len(payload) > 1048576:
            raise ValueError('Oversized image: ' + unit['apiName'])
        image = Image.open(io.BytesIO(payload))
        extension = {'JPEG': 'jpg', 'WEBP': 'webp', 'PNG': 'png'}.get(image.format)
        if not extension or max(image.size) > 2048:
            raise ValueError('Unsupported portrait: ' + unit['apiName'])
        width, height = image.size; image.verify()
        filename = unit['apiName'] + '.' + extension
        temporary = destination / (filename + '.tmp'); temporary.write_bytes(payload)
        temporary.replace(destination / filename)
        return {'apiName': unit['apiName'], 'source': url, 'file': filename,
                'sha256': hashlib.sha256(payload).hexdigest(), 'bytes': len(payload), 'width': width, 'height': height}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        records = list(pool.map(fetch, units))
    manifest = {'set': 19, 'note': 'Original artwork from tactics.tools catalog. Characters and artwork belong to Riot Games; cached for local display.', 'images': records}
    (destination / 'sources.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f"Cached {len(records)} original portraits; {sum(r['bytes'] for r in records):,} bytes")


if __name__ == '__main__': main()
