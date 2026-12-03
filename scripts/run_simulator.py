"""Run the local legacy engine, or audit every current-season entity. No LLM."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.coverage import coverage
from simulation.source import DEFAULT_SOURCE

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--audit-set', type=int, choices=[19])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if bool(args.input) == bool(args.audit_set):
        parser.error('Choose --input or --audit-set 19')
    if args.audit_set:
        result = coverage(args.audit_set)
    else:
        completed = subprocess.run(['node', str(ROOT / 'simulation/runner.mjs'), '--source',
                                    str(args.source.resolve()), '--input', str(args.input.resolve())],
                                   capture_output=True, encoding='utf-8', timeout=240)
        if completed.returncode:
            raise RuntimeError(completed.stderr.strip())
        result = json.loads(completed.stdout)
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding='utf-8')
        print('Saved: ' + str(args.output.resolve()))
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
