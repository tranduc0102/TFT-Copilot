"""Download pinned legacy simulator and install its frozen dependencies."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.source import DEFAULT_SOURCE, SPEC, apply_patches, git, verify_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--skip-install', action='store_true')
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', 'clone', '--depth', '1', SPEC['repository'], str(source)], check=True)
        if git(source, 'rev-parse', 'HEAD') != SPEC['commit']:
            subprocess.run(['git', '-C', str(source), 'fetch', '--depth', '1', 'origin', SPEC['commit']], check=True)
            subprocess.run(['git', '-C', str(source), 'checkout', '--detach', SPEC['commit']], check=True)
    verify_source(source, allow_unpatched=True)
    apply_patches(source)
    if not args.skip_install:
        npx = shutil.which('npx.cmd') or shutil.which('npx')
        if not npx:
            raise RuntimeError('Install Node.js with npm first.')
        subprocess.run([npx, '--yes', 'pnpm@' + SPEC['pnpm_version'], 'install',
                        '--frozen-lockfile', '--ignore-scripts'], cwd=source, check=True)
    print('Ready: ' + str(source))
    print('Combat mechanics: sets 6/6.5 only. S19 is unsupported; no live calibration.')


if __name__ == '__main__':
    main()
