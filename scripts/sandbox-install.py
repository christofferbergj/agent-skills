#!/usr/bin/env python3
"""Install the skill library into a throwaway home and fail if any real install changed.

Skills CLI finds each agent's folder from HOME and from variables such as
CLAUDE_CONFIG_DIR, CODEX_HOME, and XDG_STATE_HOME, so the install runs with a
new temporary HOME and only the variables in KEEP. The real folders it could
reach are snapshotted before and after; a difference is printed and exits 1,
as does a failure in the install's report. The sandbox stays for inspection.
"""

import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# An allowlist, since any other inherited variable may point the CLI back at a real folder.
KEEP = (
    'PATH', 'TMPDIR', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TERM', 'NODE_EXTRA_CA_CERTS',
    'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy',
)
ABSENT = 'absent'

Snapshot = dict[str, str]


def guarded(home):
    """The real folders an install could write to."""
    paths = {home / '.agents', home / '.agents/skills', home / '.local/state/skills'}
    paths.update(home.glob('.*/skills'))
    paths.update(home.glob('.config/*/skills'))
    for variable in ('CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'XDG_STATE_HOME'):
        if os.environ.get(variable, '').strip():
            paths.add(Path(os.environ[variable].strip()) / 'skills')
    return paths


def describe(path):
    """What is at path: a link and its target, a folder, a file and its hash, or nothing."""
    if path.is_symlink():
        return f'link {os.readlink(path)}'
    if path.is_dir():
        return 'dir'
    if path.is_file():
        return f'file {hashlib.sha256(path.read_bytes()).hexdigest()}'
    return ABSENT


def snapshot(home: Path) -> Snapshot:
    """Each guarded path and each of its children, following a linked folder to list its target."""
    state = {}
    for path in guarded(home):
        state[str(path)] = describe(path)
        if path.is_dir():
            state.update((str(child), describe(child)) for child in path.iterdir())
    return state


def real_npx():
    """npx's own path, since a mise shim, a link to mise, can't find its version under the sandbox home."""
    npx = shutil.which('npx')
    if npx and Path(npx).resolve().name == 'mise':
        npx = subprocess.run(['mise', 'which', 'npx'], stdout=subprocess.PIPE, text=True, check=True).stdout.strip()
    return npx


def load_check_installs():
    spec = importlib.util.spec_from_file_location('check_installs', Path(__file__).with_name('check-installs.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('source', nargs='?', type=Path, default=ROOT, help='library checkout to install (default: this repository)')
    parser.add_argument('--agent', nargs='+', default=['claude-code', 'codex'], help='agents to install for (default: claude-code codex)')
    arguments = parser.parse_args()
    source = arguments.source.resolve()
    npx = real_npx()
    if not npx:
        parser.error('npx is not on PATH')
    check_installs = load_check_installs()

    home = Path.home()
    before = snapshot(home)
    sandbox = tempfile.mkdtemp(prefix='skills-sandbox-')
    env = {name: os.environ[name] for name in KEEP if name in os.environ}
    env['HOME'] = sandbox
    env['PATH'] = os.pathsep.join([str(Path(npx).parent), env.get('PATH', '')])
    os.chdir(sandbox)
    command = [npx, *check_installs.install_command(str(source), arguments.agent)[1:]]
    failures = check_installs.install(command, env=env)
    after = snapshot(home)

    states = {path: (before.get(path, ABSENT), after.get(path, ABSENT)) for path in sorted(before.keys() | after.keys())}
    changed = [(path, old, new) for path, (old, new) in states.items() if old != new]
    if changed:
        print(f'Real installs changed while installing into the sandbox home {sandbox}:', file=sys.stderr)
        for path, old, new in changed:
            print(f'  {path}: {old} -> {new}', file=sys.stderr)
        return 1
    installed = Path(sandbox, '.agents/skills')
    count = sum((child / 'SKILL.md').is_file() for child in installed.iterdir()) if installed.is_dir() else 0
    print(f'Sandbox home: {sandbox}')
    print(f'Installed {count} skills in {installed}')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
