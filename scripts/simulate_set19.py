"""S19 experimental model, independent of legacy engine installation and LLM."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.season19 import Season19


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--trials', type=int, default=100)
    parser.add_argument('--seed', type=int, default=1901)
    parser.add_argument('--mode', choices=['basic', 'skills'], default='skills')
    parser.add_argument('--seconds', type=float, default=60)
    args = parser.parse_args()
    if args.input.stat().st_size > 100000:
        parser.error('Input too large')
    boards = json.loads(args.input.read_text(encoding='utf-8-sig'))
    result = Season19().simulate(
        boards['own'], boards['enemy'],
        own_augments=boards.get('own_augments'),
        enemy_augments=boards.get('enemy_augments'),
        trials=args.trials, seed=args.seed, mode=args.mode, max_seconds=args.seconds,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"S19 experimental: {result['own_wins']}W / {result['enemy_wins']}L / {result['draws']} draws / {result['unresolved']} unresolved")
    print(f"Compute: {result['compute_seconds']:.3f}s; runtime LLM calls: 0; not live calibrated")
    print('Saved: ' + str(args.output.resolve()))


if __name__ == '__main__':
    main()
