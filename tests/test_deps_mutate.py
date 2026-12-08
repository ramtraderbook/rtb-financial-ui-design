import json
import os
import time
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / 'rtb-financial-ui-design/scripts/rtb_design_deps.py'


class MutationTests(unittest.TestCase):
    def test_doctor_offline_reports_skipped_npx(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home,
                       RTB_UI_DESIGN_HOME=str(Path(home) / 'state'),
                       RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'doctor', '--offline'],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn('npx=skipped (offline)', result.stdout)
            self.assertEqual(result.stderr, '')

    def test_update_accepts_force_and_offline(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home,
                       RTB_UI_DESIGN_HOME=str(Path(home) / 'state'),
                       RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'update', '--force', '--offline'],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, '')

    def test_install_idempotency_delegation_optional_and_dry_run(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': []}
            for name, owner, priority, auth in [('base', 'rtb-financial-ui-design', 'base', False), ('optional', 'rtb-financial-ui-design', 'optional', True), ('shared', 'rtb-financial-ui-audit', 'base', False)]:
                manifest['dependencies'].append(dict(id=name, name=name, skill=name, owner=owner, priority=priority, requires_authorization=auth, install_method='skills-cli', source='example/repo', trust='official', type='skill', agents=['codex']))
            manifest_file = home / 'manifest.json'
            manifest_file.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(manifest_file), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD=cmd('audit'))
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), 'install', *args], env=env, capture_output=True, text=True)
            before = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            result = run('--dry-run')
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertEqual(before, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file()})
            result = run()
            self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
            record = json.loads((home / 'state/state.json').read_text())['deps']['base']
            self.assertEqual(record['commit'], 'abc123')
            self.assertTrue(record['installed_hash'])
            self.assertTrue(record['installed_at'])
            self.assertTrue((Path(record['paths'][0]) / 'SKILL.md').is_file())
            self.assertFalse((home / '.agents/skills/optional').exists())
            self.assertIn('audit update --json', (home / 'calls').read_text())
            before_update = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p != home / 'calls'}
            update_result = subprocess.run([sys.executable, str(CLI), 'update', '--dry-run', '--offline'], env=env, capture_output=True, text=True)
            self.assertEqual(update_result.returncode, 0, update_result.stderr)
            self.assertIn('audit update --json --dry-run --offline', (home / 'calls').read_text())
            self.assertEqual(before_update, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p != home / 'calls'})
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('already installed', result.stdout)
            self.assertEqual((home / 'calls').read_text().count('skills add '), 1)
            result = run('--include', 'optional')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((home / '.agents/skills/optional/SKILL.md').exists())
            env['RTB_UI_DESIGN_AUDIT_CMD'] = ''
            self.assertIn('delegated: rtb-financial-ui-audit not available; run its installer', run().stdout)

    def test_install_verifies_each_existing_discovery_directory(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex/skills').mkdir(parents=True)
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills', '~/.codex/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('verification failed', result.stdout)
            self.assertFalse((home / 'state/state.json').exists())

    def test_update_and_rollback(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD=cmd('audit'))
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            result = run('install')
            self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
            skill = home / '.agents/skills/base/SKILL.md'
            original = skill.read_bytes()
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('up-to-date', result.stdout)
            env['FAKE_COMMIT'] = 'new456'
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(skill.read_bytes(), original)
            self.assertTrue(list((home / 'state/backups/base').glob('*/meta.json')))
            result = run('rollback')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('base', result.stdout)
            result = run('rollback', 'base')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(skill.read_bytes(), original)
            self.assertNotIn('skills update -', (home / 'calls').read_text())
            stamps = sorted(p.name for p in (home / 'state/backups/base').iterdir())
            result = run('rollback', 'base', '--to', stamps[1])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(skill.read_bytes(), original)
            skill.write_text('---\nname: base\n---\nmodified\n', encoding='utf-8')
            env['FAKE_COMMIT'] = 'another789'
            before = skill.read_bytes()
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('locally modified', result.stdout)
            self.assertEqual(skill.read_bytes(), before)
            backups_before = len(list((home / 'state/backups/base').iterdir()))
            result = run('update', 'base', '--max-age', '0', '--force')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertGreater(len(list((home / 'state/backups/base').iterdir())), backups_before)
            before = skill.read_bytes()
            env['FAKE_COMMIT'] = 'failure999'
            env['FAKE_UPDATE_FAIL'] = '1'
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('rolled-back:', result.stdout)
            self.assertEqual(skill.read_bytes(), before)
            env.pop('FAKE_UPDATE_FAIL')
            env['FAKE_FAILURE'] = '1'
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('unreachable', result.stdout)
            result = run('update', 'base', '--offline')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('offline', result.stdout)
            self.assertEqual(skill.read_bytes(), before)

    def test_restore_copy_failure_preserves_original(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skill'
            target.mkdir()
            (target / 'SKILL.md').write_text('original', encoding='utf-8')
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('dep', {'paths': [str(target)]})
                (target / 'SKILL.md').write_text('current', encoding='utf-8')
                with mock.patch.object(backup.shutil, 'copytree', side_effect=OSError('injected copy failure')):
                    with self.assertRaises(OSError):
                        backup.restore('dep', stamp)
                self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), 'current')

    def test_concurrent_processes_exclude_each_other(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='', FAKE_SLEEP='2')
            command = [sys.executable, str(CLI), 'install']
            first = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            deadline = time.monotonic() + 10
            while not (home / 'calls').exists() and time.monotonic() < deadline:
                time.sleep(.02)
            second = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10)
            stdout, stderr = first.communicate(timeout=10)
            self.assertEqual(sorted([first.returncode, second.returncode]), [0, 3], (stdout, stderr, second.stdout, second.stderr))
            self.assertIn('another rtb-design-deps operation is running', second.stderr)

    def test_multiple_copies_restore_after_verification_failure(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            (home / '.claude').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills'], 'claude-code': ['~/.claude/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', trust='official', type='skill', agents=['codex', 'claude-code'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            self.assertEqual(run('install').returncode, 0)
            paths = [home / '.agents/skills/base/SKILL.md', home / '.claude/skills/base/SKILL.md']
            original = [p.read_bytes() for p in paths]
            env.update(FAKE_COMMIT='new456', FAKE_BAD_NAME='1')
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('rolled-back:', result.stdout)
            self.assertEqual([p.read_bytes() for p in paths], original)
            metadata = next((home / 'state/backups/base').glob('*/meta.json'))
            self.assertEqual(len(json.loads(metadata.read_text())['copies']), 2)

    def test_kernel_lock_and_crash_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            state = home / 'state'
            lock = state / 'lock'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(state), RTB_UI_DESIGN_AUDIT_CMD='')
            holder = subprocess.Popen([sys.executable, str(Path(__file__).parent / 'fixtures/lock_holder.py'), str(lock)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertEqual(holder.stdout.readline().strip(), 'ready')
                result = subprocess.run([sys.executable, str(CLI), 'install', '--offline'], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 3, result.stderr)
                self.assertIn('pid ' + str(holder.pid) + ' since ', result.stderr)
                dry = subprocess.run([sys.executable, str(CLI), 'install', '--offline', '--dry-run'], env=env, capture_output=True, text=True)
                self.assertEqual(dry.returncode, 0, dry.stderr)
            finally:
                holder.kill()
                holder.communicate(timeout=10)
            result = subprocess.run([sys.executable, str(CLI), 'install', '--offline'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(lock.is_file())

    def test_restore_cleanup_failure_warns(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skill'
            target.mkdir()
            (target / 'SKILL.md').write_text('backup', encoding='utf-8')
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('dep', {'paths': [str(target)]})
                (target / 'SKILL.md').write_text('current', encoding='utf-8')
                rmtree = backup.shutil.rmtree
                def failing_remove(path, *args, **kwargs):
                    if '.rtb-old-' in Path(path).name:
                        raise OSError('injected cleanup failure')
                    return rmtree(path, *args, **kwargs)
                with mock.patch.object(backup.shutil, 'rmtree', failing_remove):
                    with self.assertWarnsRegex(RuntimeWarning, 'injected cleanup failure'):
                        backup.restore('dep', stamp)
                self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), 'backup')

    def test_restore_swap_failure_preserves_original(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skill'
            target.mkdir()
            (target / 'SKILL.md').write_text('original', encoding='utf-8')
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('dep', {'paths': [str(target)]})
                (target / 'SKILL.md').write_text('current', encoding='utf-8')
                rename = Path.rename
                def failing_rename(path, dest):
                    if '.rtb-new-' in path.name:
                        raise OSError('injected swap failure')
                    return rename(path, dest)
                with mock.patch.object(Path, 'rename', failing_rename):
                    with self.assertRaisesRegex(OSError, 'injected swap failure'):
                        backup.restore('dep', stamp)
                self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), 'current')


if __name__ == '__main__':
    unittest.main()
