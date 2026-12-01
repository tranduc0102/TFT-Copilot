"""Build display-only Vietnamese labels without changing canonical season data.

python scripts/build_vi_localization.py --vi scratch/cdragon_vi_vn.json --zh scratch/cdragon_zh_cn.json
Sources: https://raw.communitydragon.org/latest/cdragon/tft/{vi_vn,zh_cn}.json
Descriptions are used only if the source Chinese description matches the bundled
pack, preventing a newer patch's numbers from replacing this pack's effects.
"""
import argparse
import json
from pathlib import Path

try:
    from .build_pack import clean_desc
except ImportError:
    from build_pack import clean_desc

ROOT = Path(__file__).resolve().parent.parent

# IDs renamed upstream; these aliases affect labels only.
ALIASES = {
    "DA_18_OneTwoFive": "DA_OneTwoFive",
    "DA_18_BigGrabBag": "DA_BigGrabBag",
    "DA_18_BranchingOut": "DA_BranchingOut",
    "DA_18_BranchingOutPlus": "DA_BranchingOutPlus",
}
# Retired augment and hand-maintained summons absent from CDragon. These are
# explicitly manual translations, not claimed to be official client labels.
MANUAL = {
    "DA_NestingDollsPlus": {"name": "Búp Bê Lồng Nhau", "desc": "Khi một tướng tử trận trong giao tranh, triệu hồi một bản sao giảm 1 sao, chỉ có @HealthMultiplier*100@% Máu. Nhận 3 lượt đổi lõi miễn phí."},
    "DA_Elderwood18_StonebarkTree": {"name": "Cây Vỏ Đá"},
    "DA_Elderwood18_Lifeblossom": {"name": "Hoa Sự Sống"},
    "DA_Elderwood18_Protector": {"name": "Vệ Binh Rừng Sâu"},
}


def index(payload, set_number):
    season = next(s for s in payload["setData"] if s["mutator"] == f"TFTSet{set_number}")
    return {r["apiName"]: r for r in [*payload["items"], *season["champions"], *season["traits"]]}


def description(record):
    effects = record.get("effects")
    return clean_desc(record.get("desc", ""), effects if isinstance(effects, dict) else None)


def build(vi_path, zh_path, set_number=18):
    vi = index(json.loads(vi_path.read_text(encoding="utf-8")), set_number)
    zh = index(json.loads(zh_path.read_text(encoding="utf-8")), set_number)
    pack = ROOT / "data/packs" / f"set{set_number}"
    names, descriptions, missing, coverage = {}, {}, [], {}
    for kind in ["champions", "traits", "items", "augments", "summoned_units"]:
        records = json.loads((pack / f"{kind}.json").read_text(encoding="utf-8"))
        if kind == "summoned_units":
            records = records["units"]
        elif isinstance(records, dict):
            records = [r for group in records.values() for r in group]
        coverage[kind] = len(records)
        for record in records:
            api = record["apiName"]
            source_api = ALIASES.get(api, api)
            translated = MANUAL.get(api) or vi.get(source_api)
            if not translated or not translated.get("name"):
                missing.append(api)
                continue
            names[record["name"]] = translated["name"]
            if api in MANUAL:
                if translated.get("desc"):
                    descriptions[api] = translated["desc"]
                continue
            original = record.get("desc")
            if not original:
                continue
            # A duplicate API entry can carry different effects. Compare the
            # exact cleaned text before accepting its Vietnamese description.
            source = zh.get(source_api, {})
            if description(source) == original:
                descriptions[api] = description(translated)
            else:
                for candidate_api, candidate in zh.items():
                    if candidate.get("name") == record["name"] and description(candidate) == original:
                        localized = vi.get(candidate_api)
                        if localized:
                            descriptions[api] = description(localized)
                            break
    if missing:
        raise ValueError(f"Missing Vietnamese labels: {missing}")
    output = {
        "locale": "vi_vn", "set": set_number,
        "source": "https://raw.communitydragon.org/latest/cdragon/tft/vi_vn.json",
        "manual_labels": list(MANUAL), "aliases": ALIASES, "coverage": coverage,
        "names": names, "descriptions": descriptions,
    }
    destination = pack / "localization.vi.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {destination}: {len(names)} labels, {len(descriptions)} matching descriptions; coverage={coverage}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vi", type=Path, required=True)
    parser.add_argument("--zh", type=Path, required=True)
    args = parser.parse_args()
    build(args.vi, args.zh)
