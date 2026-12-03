"""Small reproducible legacy controls; not a complete roster or S19 simulation."""
import argparse
import copy
import json
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.coverage import coverage
from simulation.source import DEFAULT_SOURCE

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--trials', type=int, default=1000)
    parser.add_argument('--output', type=Path, default=ROOT / 'scratch/simulator-benchmark.json')
    args = parser.parse_args()
    base = json.loads((ROOT / 'examples/simulator-set6.5.json').read_text(encoding='utf-8'))
    base['trials'] = args.trials
    swapped = copy.deepcopy(base); swapped['own'], swapped['enemy'] = swapped['enemy'], swapped['own']
    geared = copy.deepcopy(base); geared['own'][0]['items'] = [44, 39, 19]
    front = copy.deepcopy(base); front['own'][0]['pos'] = [0, 3]
    mirror = copy.deepcopy(base); mirror['enemy'] = copy.deepcopy(mirror['own'])
    results = []
    with tempfile.TemporaryDirectory(prefix='tft-benchmark-') as directory:
        for name, request in [('baseline', base), ('repeat', base), ('swapped', swapped),
                              ('own_three_items', geared), ('own_front_row', front), ('mirror', mirror)]:
            filename = Path(directory) / 'input.json'
            filename.write_text(json.dumps(request), encoding='utf-8')
            completed = subprocess.run(['node', str(ROOT / 'simulation/runner.mjs'), '--source', str(args.source.resolve()),
                                        '--input', str(filename)], capture_output=True, encoding='utf-8', timeout=240, check=True)
            result = json.loads(completed.stdout)
            results.append({'case': name, 'input': request, 'result': result})
            print(f"{name}: {result['own_wins']}W/{result['enemy_wins']}L/{result['timeouts']} unresolved; {result['compute_seconds']:.3f}s compute", flush=True)
    a, b = [dict(r['result']) for r in results[:2]]
    a.pop('compute_seconds'); b.pop('compute_seconds')
    if a != b:
        raise RuntimeError('Repeated seed is not deterministic')
    report = {'generated_at': datetime.now(timezone.utc).isoformat(),
              'environment': {'platform': platform.platform(), 'processor': platform.processor(),
                              'node': subprocess.check_output(['node', '--version'], encoding='utf-8').strip()},
              'scope': 'Six legacy controls only; NOT every champion/interaction and NOT S19 or live-game accuracy.',
              'runtime_llm_calls': 0, 'determinism_check': 'passed', 'cases': results, 'active_set_audit': coverage(19)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Saved: ' + str(args.output.resolve()))


if __name__ == '__main__':
    main()
