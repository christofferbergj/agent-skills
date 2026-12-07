import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'sandbox-install.py'

# Stands in for the Skills CLI. It records its arguments and environment to
# RECORD, then resolves folders as the real CLI does: the shared copy under
# $HOME/.agents/skills and Claude's link under ${CLAUDE_CONFIG_DIR:-$HOME/.claude}.
# It reports FAIL as failed and writes to LEAK, whatever HOME is.
FAKE_NPX = textwrap.dedent('''\
    import json, os, sys
    from pathlib import Path
    args = sys.argv[1:]
    Path(RECORD).write_text(json.dumps({'args': args, 'env': dict(os.environ), 'cwd': os.getcwd()}))
    shared = Path(os.environ['HOME'], '.agents', 'skills')
    claude = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path(os.environ['HOME'], '.claude'), 'skills')
    report = []
    for skill in sorted(Path(args[args.index('add') + 1]).glob('skills/*/*/SKILL.md')):
        name = skill.parent.name
        (shared / name).mkdir(parents=True)
        (shared / name / 'SKILL.md').write_text(skill.read_text())
        claude.mkdir(parents=True, exist_ok=True)
        (claude / name).symlink_to(shared / name)
        if name == FAIL:
            report.append({'name': name, 'status': 'failed', 'error': 'EACCES: permission denied'})
        else:
            report.append({'name': name, 'status': 'installed'})
    if LEAK:
        Path(LEAK).parent.mkdir(parents=True, exist_ok=True)
        Path(LEAK).write_text('leaked')
    print(json.dumps(report))
''')


def listing(root):
    """Every path under root, mapped to its link target, its contents, or 'dir'."""
    entries = {}
    for folder, folders, files in os.walk(root):
        for name in folders + files:
            path = Path(folder, name)
            if path.is_symlink():
                entries[str(path)] = os.readlink(path)
            else:
                entries[str(path)] = path.read_text() if path.is_file() else 'dir'
    return entries


class SandboxInstall(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()
        self.library = self.base / 'library'
        for name in ('alpha', 'beta'):
            folder = self.library / 'skills' / 'tools' / name
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(f'---\nname: {name}\n---\n')

        self.home = self.base / 'home'
        (self.home / '.agents/skills/old').mkdir(parents=True)
        (self.home / '.agents/skills/old/SKILL.md').write_text('installed\n')
        # A lock kept elsewhere and linked in, and a seat whose skills live outside the other folders.
        (self.base / 'dotfiles').mkdir()
        (self.base / 'dotfiles/skill-lock.json').write_text('{"skills": {"old": {}}}\n')
        (self.home / '.agents/.skill-lock.json').symlink_to(self.base / 'dotfiles/skill-lock.json')
        (self.home / '.claude/skills').mkdir(parents=True)
        (self.home / '.claude/skills/old').symlink_to(self.home / '.agents/skills/old')
        (self.home / '.claude_seat').mkdir()
        (self.base / 'seat-skills').mkdir()
        (self.home / '.claude_seat/skills').symlink_to(self.base / 'seat-skills')
        (self.home / '.codex/skills').mkdir(parents=True)
        self.tmp = self.base / 'tmp'
        self.tmp.mkdir()

        self.bin = self.base / 'bin'
        self.bin.mkdir()
        self.npx = self.bin / 'npx'
        self.record = self.base / 'record.json'
        self.env = {
            **os.environ,
            'PATH': f'{self.bin}{os.pathsep}{os.environ["PATH"]}',
            'HOME': str(self.home),
            'TMPDIR': str(self.tmp),
            'CLAUDE_CONFIG_DIR': str(self.home / '.claude_seat'),
            'CODEX_HOME': str(self.home / '.codex'),
            'XDG_STATE_HOME': str(self.base / 'state'),
        }

    def tearDown(self):
        self.temporary.cleanup()

    def run_script(self, leak=None, fail=None, shim=False):
        self.npx.write_text(f'#!{sys.executable}\nRECORD, LEAK, FAIL = {str(self.record)!r}, {leak!r}, {fail!r}\n{FAKE_NPX}')
        self.npx.chmod(0o755)
        if shim:
            self.add_mise_shim()
        # The real Skills CLI must never run here, since it writes into the real agent folders.
        search = os.pathsep.join(str(self.base / entry) for entry in self.env['PATH'].split(os.pathsep))
        self.assertEqual(Path(shutil.which('npx', path=search)).resolve(), self.mise if shim else self.npx)
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.library)],
            cwd=self.base, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def add_mise_shim(self):
        """Make PATH only a mise-style npx shim: a link to mise, which knows no version under the sandbox home."""
        tools, shims = self.base / 'mise', self.base / 'shims'
        tools.mkdir()
        shims.mkdir()
        self.mise = tools / 'mise'
        self.mise.write_text(textwrap.dedent(f'''\
            #!{sys.executable}
            import sys
            from pathlib import Path
            if Path(sys.argv[0]).name == 'mise' and sys.argv[1:] == ['which', 'npx']:
                print({str(self.npx)!r})
            else:
                sys.exit('mise ERROR No version is set for shim: npx')
        '''))
        self.mise.chmod(0o755)
        (shims / 'npx').symlink_to(self.mise)
        self.env['PATH'] = str(shims)

    def test_installs_into_a_sandbox_home_without_the_callers_agent_folders(self):
        real = listing(self.home)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(listing(self.home), real)

        sandbox = Path(result.stdout.split('Sandbox home: ', 1)[1].splitlines()[0])
        self.assertEqual(sandbox.parent, self.tmp)
        self.assertIn(f'Installed 2 skills in {sandbox}/.agents/skills\n', result.stdout)
        for name in ('alpha', 'beta'):
            self.assertTrue((sandbox / '.agents/skills' / name / 'SKILL.md').is_file())
            self.assertTrue((sandbox / '.claude/skills' / name).is_symlink())

        record = json.loads(self.record.read_text())
        self.assertEqual(record['env']['HOME'], str(sandbox))
        self.assertEqual(record['cwd'], str(sandbox))
        for variable in ('CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'XDG_STATE_HOME'):
            self.assertNotIn(variable, record['env'])
        self.assertEqual(record['args'][record['args'].index('--agent') + 1:], ['claude-code', 'codex', '--json'])

    def test_fails_and_names_each_real_path_an_install_changes(self):
        leaks = {
            self.home / '.claude_seat/skills/leaked': 'absent -> file ',
            self.home / '.claude/skills/leaked': 'absent -> file ',
            self.home / '.agents/skills/old/SKILL.md': 'file ',
            self.home / '.agents/.skill-lock.json': 'link ',
            self.base / 'state/skills/.skill-lock.json': 'absent -> file ',
        }
        for leak, change in leaks.items():
            with self.subTest(leak=leak):
                result = self.run_script(leak=str(leak))
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f'{leak}: {change}', result.stderr)
                self.assertIn(str(self.tmp), result.stderr)

    def test_ignores_files_beside_the_skill_folders(self):
        result = self.run_script(leak=str(self.home / '.agents/AGENTS.md'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_accepts_paths_relative_to_the_callers_folder(self):
        self.env['PATH'] = os.pathsep.join(['bin', os.environ['PATH']])
        self.env['CLAUDE_CONFIG_DIR'] = 'home/.claude_seat'
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Installed 2 skills in ', result.stdout)

    def test_runs_the_real_npx_behind_a_mise_shim(self):
        result = self.run_script(shim=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Installed 2 skills in ', result.stdout)

    def test_fails_when_the_install_reports_a_failed_skill(self):
        result = self.run_script(fail='beta')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('Failed to install beta: EACCES: permission denied', result.stderr)


if __name__ == '__main__':
    unittest.main()
