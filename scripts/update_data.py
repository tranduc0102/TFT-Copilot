"""Update the current season pack, Vietnamese labels and statistical knowledge.

python scripts/update_data.py --dry-run
python scripts/update_data.py

All downloads and validation finish in scratch before any runtime files change.
No network requests run in the chat/render path. Restart the backend afterwards.
"""
import argparse
import concurrent.futures
import contextlib
import hashlib
import html
import json
import math
import os
import re
import shutil
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

import yaml

try:
    from . import build_pack as pack_builder, build_search_index as search_builder, build_vi_localization as vi_builder
except ImportError:
    import build_pack as pack_builder
    import build_search_index as search_builder
    import build_vi_localization as vi_builder

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.data_bundle import text_sha256, verify_bundle
URLS = {
    "cdragon_zh_cn": "https://raw.communitydragon.org/latest/cdragon/tft/zh_cn.json",
    "cdragon_vi_vn": "https://raw.communitydragon.org/latest/cdragon/tft/vi_vn.json",
    "planner": "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/tftchampions-teamplanner.json",
    "tactics_comps": "https://tactics.tools/team-compositions",
    "tactics_items": "https://tactics.tools/items",
    "tactics_units": "https://tactics.tools/units",
    "metatft_items": "https://api-hc.metatft.com/tft-comps-api/unit_items_processed",
    "metatft_augments": "https://api-hc.metatft.com/tft-stat-api/augments_tiers",
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def fetch_source(pair):
    name, url = pair
    request = urllib.request.Request(url, headers={"User-Agent": "TFT-Copilot/1.0 (manual data updater)"})
    with urllib.request.urlopen(request, timeout=90) as response:
        body = response.read()
        modified = response.headers.get("Last-Modified")
    metadata = {"url": url, "fetched_at": utc_now(), "sha256": hashlib.sha256(body).hexdigest(), "last_modified": modified}
    if name.startswith("tactics_"):
        page = body.decode("utf-8")
        match = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
        patch = re.search(r'/info/patch-notes/(\d+\.\d+[a-z]?)', page)
        if not match or not patch:
            raise ValueError(f"{name}: unrecognized page or missing patch")
        payload = json.loads(match.group(1))["props"]["pageProps"]
        metadata["patch"] = patch.group(1)
    else:
        payload = json.loads(body)
    return name, payload, metadata


def download_all(set_number=18):
    payloads, sources = {}, {}
    urls = dict(URLS)
    if set_number >= 19:
        urls = {name: url for name, url in urls.items() if not name.startswith('cdragon_') and name != 'planner'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        for name, payload, metadata in executor.map(fetch_source, urls.items()):
            payloads[name], sources[name] = payload, metadata
            print(f"Downloaded {name}", flush=True)
    if set_number >= 19:
        from scripts.tactics_pack import download
        payloads['tactics_game'], game_sources = download(set_number)
        sources.update(game_sources)
    return payloads, sources


def validate_sources(data, sources, set_number):
    if set_number >= 19:
        if data['tactics_game']['season'] != set_number:
            raise ValueError('tactics.tools: requested season is absent')
    else:
        for name in ["cdragon_zh_cn", "cdragon_vi_vn"]:
            if not any(s.get("mutator") == f"TFTSet{set_number}" for s in data[name]["setData"]):
                raise ValueError(f"{name}: requested season is absent")
    patches = {sources[name]["patch"] for name in ["tactics_comps", "tactics_units", "tactics_items"]}
    for name in ["metatft_items", "metatft_augments"]:
        if data[name].get("tft_set") != f"TFTSet{set_number}" or data[name].get("queue_id") != 1100:
            if set_number >= 19 and name == 'metatft_items':
                data['_exclude_metatft_items'] = 'MetaTFT item feed has a different season or queue; omitted'
                continue
            raise ValueError(f"{name}: wrong season or queue")
    adjustment = data["metatft_items"].get("region_patch_adjustment", {})
    selected_patch = adjustment.get("selected_patch", {}).get("patch")
    global_patch = adjustment.get("global_patch", {}).get("patch")
    if set_number >= 19 and len(patches) == 1:
        if patches != {selected_patch} or selected_patch != global_patch:
            data['_exclude_metatft_items'] = 'MetaTFT item feed has a different patch; omitted'
        selected_patch = next(iter(patches))
        if not selected_patch.startswith(f'{set_number}.'):
            raise ValueError('tactics.tools patch does not match requested season')
    elif not selected_patch or selected_patch != global_patch or patches != {selected_patch}:
        raise ValueError(f"Source patches disagree: tactics={patches}, MetaTFT={selected_patch}/{global_patch}")
    apertures = [data[name]["aperture"] for name in ["tactics_comps", "tactics_units", "tactics_items"]]
    if any(a != apertures[0] for a in apertures) or apertures[0].get("queue") != 1100:
        raise ValueError("tactics.tools snapshots use different filters")
    if not data["tactics_comps"]["initialData"].get("groups"):
        raise ValueError("No composition statistics returned")
    # Reject stale snapshots rather than relabeling an old cache as today's data.
    updated = [data[n]["statsData"]["lastUpdated"] for n in ["tactics_units", "tactics_items"]]
    updated += [data[n]["updated"] / 1000 for n in ["metatft_items", "metatft_augments"]
                if not (n == 'metatft_items' and data.get('_exclude_metatft_items'))]
    now = datetime.now(timezone.utc).timestamp()
    if any(not -300 <= now - timestamp < 72 * 3600 for timestamp in updated):
        raise ValueError("A source snapshot is older than 72 hours or dated in the future")
    return selected_patch


class Mapper:
    def __init__(self, raw, season, champions, traits, items, augments, legacy=None):
        self.raw = {r["apiName"]: r["name"] for r in [*raw["items"], *season["champions"], *season["traits"]]}
        self.set_number = season["number"]
        self.names = {
            "unit": {r["name"] for r in champions}, "trait": {r["name"] for r in traits},
            "item": {r["name"] for arr in items.values() for r in arr}, "augment": {r["name"] for r in augments},
        }
        self.exact = {
            "unit": {r["apiName"]: r["name"] for r in champions},
            "trait": {r["apiName"]: r["name"] for r in traits},
            "item": {r["apiName"]: r["name"] for arr in items.values() for r in arr},
            "augment": {r["apiName"]: r["name"] for r in augments},
        }
        self.unmapped = set()
        self.casefold = {kind: {api.casefold(): name for api, name in entries.items()}
                         for kind, entries in self.exact.items()}
        self.other_season = set()
        self.legacy = legacy or {}
        self.aliases_used = {}
        base_codes = {r["name"]: r.get("planner_code") for r in champions}
        self.codes = {r["name"]: r.get("planner_code") or base_codes.get(r.get("form_of")) for r in champions}

    def team_code(self, team, set_number):
        codes = [self.codes[name] for name in team]
        if not 1 <= len(codes) <= 10 or any(not code for code in codes):
            raise ValueError("Invalid team code for a meta composition")
        return "02" + "".join(f"{code:03X}" for code in codes + [0] * (10 - len(codes))) + f"TFTSet{set_number}"

    def get(self, kind, api, required=False):
        seasons = {int(n) for n in re.findall(r"(?<!\d)(\d{2})(?:_|$)", api)}
        if kind == "unit" and seasons and self.set_number not in seasons:
            self.other_season.add(api)
            if required:
                raise ValueError(f"Wrong-season unit in a required composition: {api}")
            return None
        source_api = vi_builder.ALIASES.get(api, api)
        name = self.exact[kind].get(api) or self.casefold[kind].get(api.casefold()) or self.raw.get(source_api)
        if name not in self.names[kind] and api in self.legacy.get(kind, {}):
            name = self.legacy[kind][api]
            if name in self.names[kind]:
                self.aliases_used[kind + ":" + api] = name
        if name in self.names[kind]:
            return name
        self.unmapped.add(kind + ":" + api)
        if required:
            raise ValueError(f"Unmapped required {kind}: {api}")
        return None


def metrics(record, *, counts=False):
    count = record["count"]
    place = record["place"]
    top4, win = record["top4"], record.get("won", record.get("win"))
    if not isinstance(count, int) or count <= 0 or not math.isfinite(place) or not 1 <= place <= 8:
        raise ValueError("Invalid sample size or average placement")
    if counts:
        if not all(isinstance(v, int) for v in [top4, win]) or not 0 <= win <= top4 <= count:
            raise ValueError("Invalid top-four or win count")
        top4, win = 100 * top4 / count, 100 * win / count
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 100 for v in [top4, win]):
        raise ValueError("Invalid top-four or win percentage")
    if win > top4:
        raise ValueError("Win percentage cannot exceed top-four percentage")
    return {"games": count, "avg_placement": round(place, 4), "top4_pct": round(top4, 2), "win_pct": round(win, 2)}


def normalize_meta(data, sources, patch, set_number, mapper):
    comps = []
    for position, group in enumerate(data["tactics_comps"]["initialData"]["groups"], 1):
        stats = group["full"]
        variants = sorted(stats["comps"], key=lambda c: c["count"], reverse=True)
        primary = variants[0]
        representative = metrics(primary, counts=True)
        team = [mapper.get("unit", uid, required=True) for uid in primary["units"]]
        core = []
        for uid, _ in stats.get("carryUnits", [])[:4]:
            unit = mapper.get("unit", uid, required=True)
            builds = [r for r in stats.get("unitItems", []) if r["unitId"] == uid]
            builds.sort(key=lambda r: -r["count"])
            bis = [name for r in builds[:3] if (name := mapper.get("item", r["itemId"]))]
            core.append({"name": unit, "bis": bis})
        title = " / ".join(c["name"] for c in core[:2]) or " / ".join(team[:2])
        comps.append({"id": f"tactics-{position}", "name": title, **metrics(stats, counts=True),
                      "team": team, "core": core, "team_code": mapper.team_code(team, set_number), "source": "tactics.tools",
                      "scope": "composition_group", "representative_board_games": representative["games"],
                      "representative_board_avg_placement": representative["avg_placement"]})
    units = []
    for api, record in data["tactics_units"]["statsData"]["units"].items():
        name = mapper.get("unit", api)
        if name:
            top_items = [n for i in record.get("topItems", []) if (n := mapper.get("item", i))]
            units.append({"name": name, **metrics(record), "top_items": top_items, "source": "tactics.tools"})
    items = []
    for record in data["tactics_items"]["statsData"]["items"]:
        name = mapper.get("item", record["itemId"])
        if name:
            carriers = [n for uid, _ in record.get("topUsers", []) if (n := mapper.get("unit", uid))]
            items.append({"name": name, **metrics(record), "top_users": carriers, "source": "tactics.tools"})
    tiers = []
    for row in data["metatft_augments"]["content"]["content"]["tierList"]:
        for entry in row["content"]:
            if entry.get("type") == "augment" and (name := mapper.get("augment", entry["id"])):
                if not any(a["name"] == name for a in tiers):
                    tiers.append({"name": name, "tier": row["label"], "source": "MetaTFT", "kind": "expert_tier"})
    popular = []
    for api, record in ({} if data.get('_exclude_metatft_items') else data["metatft_items"]["units"]).items():
        if name := mapper.get("unit", api):
            choices = [n for r in record.get("items", [])[:5] if (n := mapper.get("item", r["itemName"]))]
            popular.append({"name": name, "items": choices, "games": record["count"], "source": "MetaTFT", "kind": "popular_items"})
    if len(units) < 50 or len(items) < 50 or len(tiers) < 100 or (len(popular) < 50 and not data.get('_exclude_metatft_items')):
        raise ValueError("Insufficient mapped data; refusing a partial update")
    aperture = data["tactics_comps"]["aperture"]
    # The current page explicitly defaults to Diamond+. Do not infer unknown enums.
    if aperture["rankGroup"] != 1:
        raise ValueError("Unexpected tactics.tools rank filter; re-check page labels")
    source_info = [
        {"name": "tactics.tools", "url": URLS["tactics_comps"], "patch": patch, "rank": "Diamond+",
         "queue": "Ranked", "region": "global", "client_patch_id": aperture["patch"],
         "games": data["tactics_units"]["statsData"]["totalEntries"],
         "composition_samples": data["tactics_comps"]["initialData"]["count"],
         "updated_at": datetime.fromtimestamp(data["tactics_units"]["statsData"]["lastUpdated"], timezone.utc).isoformat()},
        {"name": "MetaTFT", "url": "https://www.metatft.com/augments", "patch": patch,
         "rank": "not specified by source", "queue": "Ranked", "region": "global",
         "augment_rating": "expert tier list, not measured win rate",
         "augment_patch": "not specified by source; season only",
         "author": data["metatft_augments"]["content"].get("author", {}).get("gameName", "unspecified"),
         "updated_at": datetime.fromtimestamp(data["metatft_augments"]["updated"] / 1000, timezone.utc).isoformat()},
    ]
    return {"schema_version": 1, "set": set_number, "patch": patch, "updated_at": utc_now(),
            "sources": source_info, "comps": comps, "units": units, "items": items,
            "augment_tiers": tiers, "popular_items": popular,
            "unmapped_optional": sorted(mapper.unmapped),
            "excluded_other_season": sorted(mapper.other_season),
            "mapped_legacy_ids": mapper.aliases_used,
            "excluded_sources": [data['_exclude_metatft_items']] if data.get('_exclude_metatft_items') else [],
            "note": "Source filters differ. Do not average their statistics. Popular items are not necessarily best items. Expert tiers are not win-rate measurements. The MetaTFT augment feed identifies the season but does not state an exact patch for its expert ratings."}


def render_meta(meta):
    lines = [f"# S{meta['set']} meta — patch {meta['patch']}",
             f"Snapshot: {meta['updated_at']}",
             "Primary source: tactics.tools, Ranked, Diamond+, global. MetaTFT is supplemental; its rank filter is unspecified.",
             "Use lookup_meta for exact statistics and current augment expert tiers.",
             "Do not mix source filters or treat popular items / expert tiers as causal win-rate gains.",
             "These statistics are observations, not guarantees. Adapt to the player's actual board, items and economy.", ""]
    for comp in sorted(meta["comps"], key=lambda c: c["avg_placement"]):
        lines += [f"## {comp['name']} (avg {comp['avg_placement']}, top4 {comp['top4_pct']}%, win {comp['win_pct']}%, n={comp['games']})",
                  "Team: " + ", ".join(comp["team"])]
        lines += [(f"Carry {c['name']}; common items: {', '.join(c['bis'])}" if c['bis']
                   else f"Carry {c['name']}; item-build data unavailable for this group.") for c in comp["core"]]
    return "\n".join(lines) + "\n"


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


@contextlib.contextmanager
def builder_paths(stage, set_number):
    changes = [(pack_builder, "ROOT", stage), (pack_builder, "SET_NUMBER", set_number),
               (pack_builder, "SET_MUTATOR", f'TFTSet{set_number}'),
               (pack_builder, "PACK_DIR", stage / f"data/packs/set{set_number}"),
               (vi_builder, "ROOT", stage), (search_builder, "PACK", stage / f"data/packs/set{set_number}"),
               (search_builder, "ALIAS_FILE", stage / "data/aliases_cn.json")]
    old = [(module, key, getattr(module, key)) for module, key, _ in changes]
    try:
        for module, key, value in changes:
            setattr(module, key, value)
        yield
    finally:
        for module, key, value in old:
            setattr(module, key, value)


def prepare_bundle(stage, data, sources, patch, set_number):
    if set_number >= 19:
        return prepare_tactics_bundle(stage, data, sources, patch, set_number)
    active = ROOT / f"data/packs/set{set_number}"
    pack = stage / f"data/packs/set{set_number}"
    pack.mkdir(parents=True)
    for relative in ["data/aliases_cn.json", "data/emblem_recipes.json", "knowledge/general_strategy.md", f"data/packs/set{set_number}/summoned_units.json"]:
        destination = stage / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, destination)
    write_json(stage / "data/raw/tftchampions-teamplanner.json", data["planner"])
    raw = data["cdragon_zh_cn"]
    season = next(s for s in raw["setData"] if s["mutator"] == f"TFTSet{set_number}")
    with builder_paths(stage, set_number):
        champions = pack_builder.extract_champions(season)
        traits = pack_builder.extract_traits(season, champions)
        # First extract all registered items. Restore only exclusions that have no
        # positive observation in the selected global stats (absence is not proof).
        all_items = pack_builder.extract_items(raw, season)
        by_api = {r["apiName"]: r["name"] for r in raw["items"]}
        observed = {by_api[r["itemId"]] for r in data["tactics_items"]["statsData"]["items"] if r["count"] > 0 and r["itemId"] in by_api}
        overrides = json.loads((ROOT / "data/pool_overrides.json").read_text(encoding="utf-8"))
        restored = sorted({name for group in overrides["exclude"].values() for name in group if name in observed})
        overrides = {"region": "global", "patch": patch, "checked_at": utc_now(),
                     "note": "Legacy exclusions retained unless positive game observations prove the item exists in global stats. Unobserved items are not automatically declared unavailable.",
                     "restored_from_positive_observations": restored,
                     "exclude": {category: [name for name in names if name not in observed] for category, names in overrides["exclude"].items()}}
        write_json(stage / "data/pool_overrides.json", overrides)
        items = {category: [r for r in entries if r["name"] not in overrides["exclude"].get(category, [])] for category, entries in all_items.items()}
        augments = pack_builder.extract_augments(raw, season)
        old_records = {kind: json.loads((active / f"{filename}.json").read_text(encoding="utf-8"))
                       for kind, filename in [("unit", "champions"), ("trait", "traits"), ("item", "items"), ("augment", "augments")]}
        old_records["item"] = [r for group in old_records["item"].values() for r in group]
        legacy = {kind: {r["apiName"]: r["name"] for r in entries} for kind, entries in old_records.items()}
        mapper = Mapper(raw, season, champions, traits, items, augments, legacy)
        meta = normalize_meta(data, sources, patch, set_number, mapper)
        for filename, payload in [("champions", champions), ("traits", traits), ("items", items), ("augments", augments), ("meta_raw", meta)]:
            write_json(pack / f"{filename}.json", payload)
        built_at = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
        version = {"built_at": built_at, "set": set_number, "locale": "zh_cn", "patch": patch,
                   "meta_sources": meta["sources"], "download_sources": sources}
        write_json(pack / "version.json", version)
        (stage / "knowledge/resident_pack.md").write_text(pack_builder.build_resident_pack(champions, traits, items, built_at + " / " + patch), encoding="utf-8")
        (stage / "knowledge/meta_comps.md").write_text(render_meta(meta), encoding="utf-8")
        write_json(stage / "scratch/vi.json", data["cdragon_vi_vn"])
        write_json(stage / "scratch/zh.json", raw)
        vi_builder.build(stage / "scratch/vi.json", stage / "scratch/zh.json", set_number)
        localization = json.loads((pack / "localization.vi.json").read_text(encoding="utf-8"))
        old_localization = json.loads((active / "localization.vi.json").read_text(encoding="utf-8")) if (active / "localization.vi.json").exists() else {}
        old_labels = {**old_localization.get("retired_names", {}), **old_localization.get("names", {})}
        localization["retired_names"] = {n: label for n, label in old_labels.items() if n not in localization["names"]}
        write_json(pack / "localization.vi.json", localization)
        search_builder.main()
        old_champions = json.loads((active / "champions.json").read_text(encoding="utf-8"))
        old_by_name = {r["name"]: r for r in old_champions}
        changed_stats = [c["name"] for c in champions if c["name"] in old_by_name and c["stats"] != old_by_name[c["name"]]["stats"]]
        missing_codes = [c["name"] for c in champions if not c.get("planner_code") and not c.get("form_of")]
        if missing_codes:
            raise ValueError(f"Missing team codes for base champions: {missing_codes}")
        labels = json.loads((pack / "localization.vi.json").read_text(encoding="utf-8"))["names"]
        stat_changes = [{"name": c["name"], "display_name": labels[c["name"]],
                         "stats": {key: {"old": old_by_name[c["name"]]["stats"][key], "new": value}
                                   for key, value in c["stats"].items() if value != old_by_name[c["name"]]["stats"][key]}}
                        for c in champions if c["name"] in changed_stats]
        report = {"patch": patch, "set": set_number, "updated_at": utc_now(),
                  "champion_changes": pack_builder.diff_packs(old_champions, champions), "champions_with_changed_stats": changed_stats,
                  "counts": {"champions": len(champions), "augments": len(augments), "items": sum(map(len, items.values())),
                             "comps": len(meta["comps"]), "unit_stats": len(meta["units"]), "item_stats": len(meta["items"]), "augment_tiers": len(meta["augment_tiers"])},
                  "restored_items": restored, "unmapped_optional": meta["unmapped_optional"]}
        report["entity_changes"] = {}
        for kind, updated in [("unit", champions), ("trait", traits), ("item", [r for arr in items.values() for r in arr]), ("augment", augments)]:
            old_names = {r["name"] for r in old_records[kind]}
            new_names = {r["name"] for r in updated}
            report["entity_changes"][kind] = {"added": sorted(new_names - old_names), "removed": sorted(old_names - new_names)}
        report["stat_changes"] = stat_changes
        report["excluded_other_season_count"] = len(meta["excluded_other_season"])
        write_json(pack / "update_report.json", report)
        artifacts = [p for folder in [pack, stage / "knowledge"] for p in folder.iterdir() if p.is_file() and p.name != "version.json"]
        artifacts.append(stage / "data/pool_overrides.json")
        version["artifacts_sha256"] = {p.relative_to(stage).as_posix(): text_sha256(p.read_bytes()) for p in artifacts}
        write_json(pack / "version.json", version)
    return report


def prepare_tactics_bundle(stage, data, sources, patch, set_number):
    from scripts.tactics_pack import build
    pack = stage / f'data/packs/set{set_number}'
    pack.mkdir(parents=True)
    champions, traits, items, augments, localization = build(data['tactics_game'], set_number)
    raw = {'items': [r for group in items.values() for r in group] + augments}
    season = {'number': set_number, 'champions': champions, 'traits': traits}
    mapper = Mapper(raw, season, champions, traits, items, augments)
    meta = normalize_meta(data, sources, patch, set_number, mapper)
    for filename, payload in [('champions', champions), ('traits', traits), ('items', items),
                              ('augments', augments), ('localization.vi', localization), ('meta_raw', meta),
                              ('summoned_units', {'units': []})]:
        write_json(pack / f'{filename}.json', payload)
    built_at = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    strategy = (ROOT / 'knowledge/general_strategy.md').read_text(encoding='utf-8')
    strategy = strategy.replace('，拉克丝形态为其可变羁绊 +2 计数', '')
    strategy = strategy.replace('转职纹章为对应羁绊 +1 计数', '转职纹章按当季规则计数；S19 K/DA 按携带者星级计数，其余固定羁绊 +1')
    strategy += ('\nSeason-specific rules: Locked units require their listed unlock condition. '
                 'Do not assume they can be bought immediately. Read unlock fields via lookup_details. '
                 'S19 K/DA thresholds count total star levels, not champion count. '
                 'Pass stars aligned with units, and emblem_stars aligned with emblems, to verify_comp. '
                 'Do not count a K/DA emblem on a native K/DA champion twice. '
                 'Other static traits count distinct champions. Akali forms are mutually exclusive. '
                 'Collab and other dynamic traits require the player to supply their current assignments; '
                 'verify_comp counts static traits only. Do not invent shop odds or unlock conditions.\n')
    (pack / 'general_strategy.md').write_text(strategy, encoding='utf-8')
    with builder_paths(stage, set_number):
        (pack / 'resident_pack.md').write_text(pack_builder.build_resident_pack(champions, traits, items, built_at + ' / ' + patch), encoding='utf-8')
        search_builder.main()
    (pack / 'meta_comps.md').write_text(render_meta(meta), encoding='utf-8')
    report = {'set': set_number, 'patch': patch, 'updated_at': utc_now(),
              'counts': {'champions': len(champions), 'traits': len(traits), 'augments': len(augments),
                         'items': sum(map(len, items.values())), 'unlocks': sum(bool(c['unlock']) for c in champions),
                         **{key: len(meta[key]) for key in ['comps', 'units', 'augment_tiers', 'popular_items']}},
              'unmapped_optional': meta['unmapped_optional'],
              'excluded_sources': meta['excluded_sources'],
              'excluded_other_season_count': len(meta['excluded_other_season']),
              'source': 'tactics.tools public S19 catalog; no S18 models, pool overrides or recipes reused',
              'limitations': ['Image recognition model supports S18 only',
                             'Unlock conditions are supplied by the source in English',
                             'Dynamic trait assignments must be supplied by the player']}
    write_json(pack / 'update_report.json', report)
    version = {'set': set_number, 'patch': patch, 'built_at': built_at, 'locale': 'zh_cn',
               'game_data_source': 'tactics.tools', 'download_sources': sources, 'meta_sources': meta['sources'],
               'artifacts_sha256': {p.relative_to(stage).as_posix(): text_sha256(p.read_bytes())
                                    for p in pack.iterdir() if p.is_file()}}
    write_json(pack / 'version.json', version)
    verify_bundle(stage, version)
    return report


def publish(stage):
    targets = [p for folder in [stage / "data/packs", stage / "knowledge"] for p in folder.rglob("*") if p.is_file()]
    targets.extend(p for p in [stage / 'data/pool_overrides.json', stage / 'config.yaml'] if p.exists())
    targets.sort(key=lambda p: 2 if p.name == 'config.yaml' else 1 if p.name == 'version.json' else 0)
    backup = {}
    temporary_files = []
    try:
        for source in targets:
            relative = source.relative_to(stage)
            destination = (ROOT / relative).resolve()
            if not destination.is_relative_to(ROOT.resolve()):
                raise ValueError("Update target escapes project directory")
            backup[destination] = destination.read_bytes() if destination.exists() else None
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix=".data-update-", suffix=".tmp", dir=destination.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(source.read_bytes())
            temporary_files.append(temporary)
            os.replace(temporary, destination)
    except Exception:
        for destination, original in backup.items():
            if original is None:
                destination.unlink(missing_ok=True)
            else:
                destination.write_bytes(original)
        raise
    finally:
        for temporary in temporary_files:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument('--set', type=int, dest='set_number', help='Build and activate this season after validation')
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    set_number = args.set_number or config.get("set", 18)
    scratch = ROOT / "scratch"
    scratch.mkdir(exist_ok=True)
    lock = scratch / "data-update.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.close(descriptor)
        data, sources = download_all(set_number)
        patch = validate_sources(data, sources, set_number)
        with tempfile.TemporaryDirectory(prefix="data-update-", dir=scratch) as temporary:
            stage = Path(temporary).resolve()
            report = prepare_bundle(stage, data, sources, patch, set_number)
            # Activate a requested season only after the complete pack validates.
            config_text = (ROOT / 'config.yaml').read_text(encoding='utf-8')
            config_text = re.sub(r'^set:\s*\d+', f'set: {set_number}', config_text, flags=re.M)
            (stage / 'config.yaml').write_text(config_text, encoding='utf-8')
            if not args.dry_run:
                publish(stage)
            write_json(scratch / "last-data-update-report.json", report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            print("Dry run validated; runtime files unchanged." if args.dry_run else "Published data bundle. Restart the backend to load it.")
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
