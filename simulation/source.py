"""Reproducible external source checkout. Never overwrite unknown modifications."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / 'upstream.json').read_text(encoding='utf-8'))
PATCHES = json.loads((HERE / 'patches.json').read_text(encoding='utf-8'))
DEFAULT_SOURCE = HERE.parent / 'scratch/simulator-upstream'


def git(source, *args):
    return subprocess.check_output(['git', '-C', str(source), *args], encoding='utf-8').strip()


def digest(text):
    return hashlib.sha256(text.replace('\r\n', '\n').encode()).hexdigest()


def verify_source(source, allow_unpatched=False):
    if git(source, 'rev-parse', 'HEAD') != SPEC['commit']:
        raise ValueError('Simulator HEAD differs from the pinned revision.')
    allowed = {p['path'] for p in PATCHES}
    changed = set(git(source, 'diff', '--name-only', 'HEAD').splitlines())
    unknown = changed - allowed
    untracked = git(source, 'ls-files', '--others', '--exclude-standard')
    if unknown or untracked:
        raise ValueError(f'Unexpected source modifications: {sorted(unknown)} {untracked}')
    for patch in PATCHES:
        value = digest((Path(source) / patch['path']).read_text(encoding='utf-8'))
        valid = [patch['patched_sha256']]
        if allow_unpatched:
            valid.append(patch['original_sha256'])
        if value not in valid:
            raise ValueError('Unexpected content: ' + patch['path'])


def apply_patches(source):
    verify_source(source, allow_unpatched=True)
    # Verify every file before modifying any file.
    for patch in PATCHES:
        filename = Path(source) / patch['path']
        text = filename.read_text(encoding='utf-8')
        if digest(text) == patch['patched_sha256']:
            continue
        if text.count(patch['before']) != 1:
            raise ValueError('Patch context mismatch: ' + patch['path'])
        updated = text.replace(patch['before'], patch['after'], 1)
        if digest(updated) != patch['patched_sha256']:
            raise ValueError('Patch checksum mismatch: ' + patch['path'])
        filename.write_text(updated, encoding='utf-8', newline='\n')
    verify_source(source)
