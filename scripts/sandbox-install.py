#!/usr/bin/env python3
"""Install the skill library into a throwaway home and fail if any real install changed.

Skills CLI finds each agent's folder from HOME and from variables such as
CLAUDE_CONFIG_DIR and XDG_STATE_HOME, so the install runs with a
new temporary HOME and only the variables in KEEP. Every real skill folder and
lock it could reach for AGENTS is snapshotted before and after, file contents
included; a difference is printed and exits 1, as does a failure in the
install's report. The sandbox stays for inspection.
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
# guarded() lists these agents' folders; change the two together.
AGENTS = ['claude-code', 'codex']
# An allowlist, since any other inherited variable may point the CLI back at a real folder.
KEEP = (
    'PATH', 'TMPDIR', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TERM', 'NODE_EXTRA_CA_CERTS',
    'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy',
)
ABSENT = 'absent'


def guarded(home):
    """The real skill folders and lock an install for AGENTS could write, by default and by variable."""
    # Codex's global skills share .agents/skills.
    paths = {home / '.agents/skills', home / '.agents/.skill-lock.json', home / '.claude/skills'}
    # The CLI trims CLAUDE_CONFIG_DIR but takes XDG_STATE_HOME as it is.
    for value in (os.environ.get('CLAUDE_CONFIG_DIR', '').strip(), os.environ.get('XDG_STATE_HOME', '')):
        if value:
            paths.add(Path(value) / 'skills')
    return paths


def describe(path):
    """What is at path: a link with its target and what that holds, a folder, a file's mode and hash, or nothing."""
    if path.is_symlink():
        target = Path(os.path.realpath(path))
        # realpath leaves a link loop unresolved; describe it as absent rather than recurse.
        return f'link {os.readlink(path)} to {ABSENT if target.is_symlink() else describe(target)}'
    if path.is_dir():
        return 'dir'
    if path.is_file():
        return f'file {path.stat().st_mode & 0o777:o} {hashlib.sha256(path.read_bytes()).hexdigest()}'
    return ABSENT


def snapshot(paths):
    """Each path and everything under it, following a linked path but no link below it."""
    state = {}
    for path in paths:
        state[str(path)] = describe(path)
        for folder, folders, files in os.walk(path):
            state.update((str(Path(folder, name)), describe(Path(folder, name))) for name in folders + files)
    return state


def node_folder():
    """The folder of the node PATH runs, asked of node itself, since a version manager's shim may need the caller's HOME."""
    node = shutil.which('node')
    if not node:
        return None
    return Path(subprocess.run([node, '-p', 'process.execPath'], stdout=subprocess.PIPE, text=True, check=True).stdout.strip()).parent


def load_check_installs():
    spec = importlib.util.spec_from_file_location('check_installs', Path(__file__).with_name('check-installs.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('source', nargs='?', type=Path, default=ROOT, help='library checkout to install (default: this repository)')
    source = parser.parse_args().source.resolve()
    folder = node_folder()
    if not folder:
        parser.error('node is not on PATH')
    env = {name: os.environ[name] for name in KEEP if name in os.environ}
    # npx starts node through its shebang, so node's folder goes first. The install runs in the sandbox,
    # so each entry is anchored to the caller's folder; join, unlike abspath, keeps '..' after a link.
    entries = [str(folder), *env.get('PATH', '').split(os.pathsep)]
    env['PATH'] = os.pathsep.join(os.path.join(os.getcwd(), entry) for entry in entries)
    if not shutil.which('npx', path=env['PATH']):
        parser.error('npx is not on PATH')
    check_installs = load_check_installs()

    paths = guarded(Path.home())
    before = snapshot(paths)
    sandbox = tempfile.mkdtemp(prefix='skills-sandbox-')
    env['HOME'] = sandbox
    failures = check_installs.install(check_installs.install_command(str(source), AGENTS), env=env, cwd=sandbox)
    after = snapshot(paths)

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
