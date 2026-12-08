import json
import os
import time
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from helpers import reviewed_update

CLI = Path(__file__).resolve().parents[1] / 'rtb-financial-ui-design/scripts/rtb_design_deps.py'


class MutationTests(unittest.TestCase):
    def test_update_targets_only_agents_recorded_at_install(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills'], 'claude-code': ['~/.claude/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex', 'claude-code'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            self.assertEqual(run('install').returncode, 0)
            (home / '.claude').mkdir()
            env['FAKE_HEAD'] = 'b' * 40
            result = run('update', 'base', '--dry-run', '--json', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('claude-code', json.loads(result.stdout)['actions'][0]['status'])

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
                manifest['dependencies'].append(dict(id=name, name=name, skill=name, owner=owner, priority=priority, requires_authorization=auth, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/' + name, trust='official', type='skill', agents=['codex']))
            manifest_file = home / 'manifest.json'
            manifest_file.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(manifest_file), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='"%s" "%s" audit' % (sys.executable, Path(__file__).parent / 'fixtures/fake_mutate.py'))
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), 'install', *args], env=env, capture_output=True, text=True)
            before = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            result = run('--dry-run')
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertEqual(before, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file()})
            result = run()
            self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
            record = json.loads((home / 'state/state.json').read_text())['deps']['base']
            self.assertEqual(record['installed_commit'], 'a' * 40)
            self.assertTrue(record['installed_hash'])
            self.assertTrue(record['installed_at'])
            self.assertTrue((Path(record['paths'][0]) / 'SKILL.md').is_file())
            self.assertFalse((home / '.agents/skills/optional').exists())
            self.assertIn('audit update --json', (home / 'calls').read_text())
            before_update = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p not in (home / 'calls', home / 'calls.jsonl')}
            update_result = subprocess.run([sys.executable, str(CLI), 'update', '--dry-run', '--offline'], env=env, capture_output=True, text=True)
            self.assertEqual(update_result.returncode, 0, update_result.stderr)
            self.assertIn('audit check --json --max-age 360 --offline', (home / 'calls').read_text())
            self.assertNotIn('audit update --json --dry-run --offline', (home / 'calls').read_text())
            self.assertEqual(before_update, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p not in (home / 'calls', home / 'calls.jsonl')})
            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('already installed', result.stdout)
            self.assertEqual(sum(json.loads(line)[:2] == ['skills', 'add'] for line in (home / 'calls.jsonl').read_text().splitlines()), 1)
            result = run('--include', 'optional')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((home / '.agents/skills/optional/SKILL.md').exists())
            env['RTB_UI_DESIGN_AUDIT_CMD'] = ''
            self.assertIn('delegated: rtb-financial-ui-audit not available; run its installer', run().stdout)

    def test_install_accepts_alternative_discovery_directory(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex/skills').mkdir(parents=True)
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills', '~/.codex/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('installed', result.stdout)
            record = json.loads((home / 'state/state.json').read_text())['deps']['base']
            self.assertEqual(record['paths'], [str(home / '.agents/skills/base')])

    def test_update_and_rollback(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            result = run('install')
            self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
            skill = home / '.agents/skills/base/SKILL.md'
            original = skill.read_bytes()
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('up-to-date', result.stdout)
            env['FAKE_HEAD'] = 'b' * 40
            result = reviewed_update(self, home, env, 'b' * 40, '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(skill.read_bytes(), original)
            self.assertTrue(list((home / 'state/backups/base').glob('*/meta.json')))
            result = run('rollback')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('base', result.stdout)
            result = run('rollback', 'base')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(skill.read_bytes(), original)
            self.assertFalse(any(json.loads(line)[:2] == ['skills', 'update'] for line in (home / 'calls.jsonl').read_text().splitlines()))
            stamps = sorted(p.name for p in (home / 'state/backups/base').iterdir())
            result = run('rollback', 'base', '--to', stamps[1])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotEqual(skill.read_bytes(), original)
            skill.write_text('---\nname: base\n---\nmodified\n', encoding='utf-8')
            env['FAKE_HEAD'] = 'c' * 40
            before = skill.read_bytes()
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('locally modified', result.stdout)
            self.assertEqual(skill.read_bytes(), before)
            backups_before = len(list((home / 'state/backups/base').iterdir()))
            result = reviewed_update(self, home, env, 'c' * 40, '--max-age', '0', '--force')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertGreater(len(list((home / 'state/backups/base').iterdir())), backups_before)
            before = skill.read_bytes()
            env['FAKE_HEAD'] = 'd' * 40
            env['FAKE_ADD_FAIL'] = '1'
            result = reviewed_update(self, home, env, 'd' * 40, '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('restored backup', result.stdout)
            self.assertEqual(skill.read_bytes(), before)
            env.pop('FAKE_ADD_FAIL')
            env['FAKE_FAILURE'] = '1'
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('unreachable', result.stdout)
            result = run('update', 'base', '--offline')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('offline', result.stdout)
            self.assertEqual(skill.read_bytes(), before)

    def test_shared_selective_update_does_not_delegate(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_AUDIT_CMD='"%s" "%s" audit' % (sys.executable, fake))
            result = subprocess.run([sys.executable, str(CLI), 'update', 'playwright'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('shared dependency owned by rtb-financial-ui-audit; run: rtb-ui-update update', result.stdout)
            self.assertFalse((home / 'calls').exists())

    def test_update_noop_advances_approved_commit(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            dep = dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dep]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            self.assertEqual(subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True).returncode, 0)
            env.update(FAKE_HEAD='b' * 40, FAKE_CONTENT_SHA='a' * 40)
            result = reviewed_update(self, home, env, 'b' * 40, '--max-age', '0')
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            self.assertIn('Pre-install review', result.stderr)
            self.assertNotIn('restored backup', result.stdout)
            self.assertEqual(json.loads((home / 'state/state.json').read_text())['deps']['base']['installed_commit'], 'b' * 40)
            check = subprocess.run([sys.executable, str(CLI), 'check', '--json', '--max-age', '0'], env=env, capture_output=True, text=True)
            self.assertEqual((check.returncode, check.stderr), (0, ''))
            self.assertNotEqual(json.loads(check.stdout)['dependencies'][0]['update_status'], 'outdated')

    def test_offline_legacy_rollback_never_clones_or_changes_state(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            dep = dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])
            mf = home / 'manifest.json'
            mf.write_text(json.dumps({'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dep]}))
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            self.assertEqual(subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True).returncode, 0)
            env['FAKE_HEAD'] = 'b' * 40
            self.assertEqual(reviewed_update(self, home, env, 'b' * 40, '--max-age', '0').returncode, 0)
            meta = next((home / 'state/backups/base').glob('*/meta.json'))
            data = json.loads(meta.read_text())
            data['copies'][0]['hash'] = 'legacy'
            meta.write_text(json.dumps(data))
            before = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p != home / 'state/lock'}
            result = subprocess.run([sys.executable, str(CLI), 'rollback', 'base', '--to', meta.parent.name, '--offline'], env=env, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', 'rollback failed: legacy backup verification requires network; rerun without --offline\n'))
            self.assertEqual(before, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and p != home / 'state/lock'})

    def test_update_rejects_one_unchanged_copy(self):
        from types import SimpleNamespace
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core, update
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            paths = [home / 'one/base', home / 'two/base']
            for path, content in zip(paths, ('old', 'new')):
                path.mkdir(parents=True)
                (path / 'SKILL.md').write_text('---\nname: base\n---\n' + content, encoding='utf-8')
            record = {'paths': list(map(str, paths)), 'installed_hash': core.folder_hash(paths[0]), 'commit': 'old'}
            state = home / 'state'
            core.atomic_write(state / 'state.json', {'deps': {'base': record}})
            core.atomic_write(state / 'checks.json', {'base': {'commit': 'new', 'timestamp': time.time()}})
            core.atomic_write(home / '.agents/.skill-lock.json', {'skills': {'base': {'source': 'example/repo', 'sourceUrl': 'https://github.com/example/repo'}}})
            dep = dict(id='base', skill='base', owner='rtb-financial-ui-design', install_method='skills-cli', source='example/repo')
            manifest = {'agent_discovery': {'x': list(map(str, (p.parent for p in paths)))}, 'dependencies': [dep]}
            args = SimpleNamespace(ids=['base'], project=None, offline=False, max_age=1, force=True, dry_run=False)
            def run(*a, **kw):
                (paths[0] / 'SKILL.md').write_bytes((paths[1] / 'SKILL.md').read_bytes())
                return SimpleNamespace(returncode=0)
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', state), mock.patch.object(core, 'inventory', return_value=[{'paths': list(map(str, paths)), 'installed': {}}]), mock.patch.object(core, 'run', side_effect=run):
                output, code = update.update(manifest, args)
            self.assertEqual(code, 1, output)
            self.assertEqual(json.loads((state / 'state.json').read_text())['deps']['base']['commit'], 'old')
            self.assertTrue((paths[0] / 'SKILL.md').read_text().endswith('old'))

    def test_update_refuses_mismatched_lock_source(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            dep = dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dep]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            self.assertEqual(run('install').returncode, 0)
            state = home / 'state/state.json'
            data = json.loads(state.read_text())
            data['deps']['base']['source'] = 'other/repo'
            state.write_text(json.dumps(data), encoding='utf-8')
            before = (home / '.agents/skills/base/SKILL.md').read_bytes()
            env['FAKE_HEAD'] = 'b' * 40
            result = run('update', 'base', '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('source mismatch', result.stdout)
            self.assertEqual((home / '.agents/skills/base/SKILL.md').read_bytes(), before)
            self.assertEqual(json.loads(state.read_text())['deps']['base'], data['deps']['base'])
            calls = [json.loads(line) for line in (home / 'calls.jsonl').read_text().splitlines()]
            self.assertEqual(sum(call[:2] == ['skills', 'add'] for call in calls), 1)

    def test_install_requires_reviewed_head_or_explicit_acceptance(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            dep = dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dep]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            env['FAKE_HEAD'] = 'b' * 40
            result = subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
            self.assertIn('newer upstream available; review required before update', result.stdout)
            self.assertEqual((home / '.agents/skills/base/SKILL.md').read_text(encoding='utf-8'), '---\nname: base\n---\n' + 'a' * 40)
            self.assertEqual(json.loads((home / 'state/state.json').read_text())['deps']['base']['installed_commit'], 'a' * 40)

    def test_install_rejects_head_change_during_install(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            dep = dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='abc123', trust='official', type='skill', agents=['codex'])
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dep]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_mutate.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='', FAKE_COMMIT_AFTER_INSTALL='changed')
            result = subprocess.run([sys.executable, str(CLI), 'install'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertFalse((home / '.agents/skills/base').exists())
            lock = home / '.agents/.skill-lock.json'
            self.assertNotIn('base', json.loads(lock.read_text())['skills'] if lock.exists() else {})
            self.assertFalse((home / 'state/state.json').exists())

    def test_run_reports_tree_termination_failure(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core
        def termination_failure(process, job):
            process.kill()
            process.communicate()
            raise OSError('injected termination failure')
        with mock.patch.object(core, 'terminate_tree', side_effect=termination_failure):
            with self.assertRaisesRegex(core.ProcessTreeTerminationError, 'could not terminate child process tree'):
                core.run([sys.executable, '-c', 'import time; time.sleep(2)'], timeout=0.2)

    def test_update_keeps_backup_when_tree_termination_fails(self):
        from types import SimpleNamespace
        from contextlib import contextmanager
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core, update
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('---\nname: base\n---\nold\n', encoding='utf-8')
            record = {'paths': [str(target)], 'installed_hash': core.folder_hash(target), 'commit': 'a' * 40, 'source': 'example/repo'}
            state = home / 'state'
            core.atomic_write(state / 'state.json', {'deps': {'base': record}})
            core.atomic_write(state / 'checks.json', {'base': {'commit': 'b' * 40, 'timestamp': time.time()}})
            core.atomic_write(home / '.agents/.skill-lock.json', {'skills': {'base': {'source': 'example/repo', 'sourceUrl': 'https://github.com/example/repo'}}})
            (home / '.codex').mkdir()
            dep = dict(id='base', skill='base', skill_path='skills/base', owner='rtb-financial-ui-design', install_method='skills-cli', source='example/repo', agents=['codex'])
            audit = dict(id='shared', name='shared', owner='rtb-financial-ui-audit')
            later = dict(id='later', owner='rtb-financial-ui-design', install_method='skills-cli')
            manifest = {'agent_discovery': {'codex': [str(target.parent)]}, 'dependencies': [audit, dep, later]}
            args = SimpleNamespace(ids=['base'], project=None, offline=False, max_age=1, force=False, dry_run=False)
            @contextmanager
            def staged(*a):
                yield home, target, 'staged-hash'
            def fail(*a, **kw):
                if 'fetch' in a[0] or 'diff' in a[0]:
                    return SimpleNamespace(returncode=0, stdout='')
                (target / 'SKILL.md').write_text('possibly still writing', encoding='utf-8')
                raise core.ProcessTreeTerminationError('could not terminate child process tree')
            entries = [{}, {'paths': [str(target)], 'installed': {}}, {}]
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', state), mock.patch.object(core, 'inventory', return_value=entries), mock.patch.object(core, 'run', side_effect=fail), mock.patch.object(update.staging, 'stage', side_effect=staged), mock.patch.object(update.review, 'summarize', return_value=('review', [])), mock.patch.object(update.review, 'diff', return_value='complete diff'), mock.patch.object(update.backup, 'restore') as restore, mock.patch.object(core, 'audit_check') as audit_check:
                before = (target / 'SKILL.md').read_bytes()
                pending, pending_code = update.update(manifest, args)
                self.assertEqual(pending_code, 0, pending)
                self.assertEqual(pending['actions'][0]['status'], 'review required')
                self.assertTrue((state / 'reviews/base-bbbbbbb.diff').is_file())
                self.assertEqual((target / 'SKILL.md').read_bytes(), before)
                args.approve = 'b' * 40
                output, code = update.update(manifest, args)
                # Also exercise a blanket update: a reviewed candidate still must
                # stop before processing subsequent dependencies or shared audit.
                (target / 'SKILL.md').write_bytes(before)
                args.ids = []
                args.approve = None
                dep['reviewed_commit'] = 'b' * 40
                blanket, blanket_code = update.update(manifest, args)
                self.assertEqual(blanket_code, 1, blanket)
                self.assertIn('manual recovery required', str(blanket))
            restore.assert_not_called()
            audit_check.assert_not_called()
            self.assertEqual(code, 1, output)
            self.assertIn('manual recovery required', str(output))
            self.assertIn('could not terminate child process tree', str(output))
            self.assertEqual((target / 'SKILL.md').read_text(), 'possibly still writing')
            self.assertTrue(list((state / 'backups/base').glob('*/meta.json')))
            self.assertEqual(json.loads((state / 'state.json').read_text())['deps']['base'], record)

    def test_update_restores_files_when_state_write_fails(self):
        from types import SimpleNamespace
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core, update
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            old = '---\nname: base\n---\nold\n'
            (target / 'SKILL.md').write_text(old, encoding='utf-8')
            record = {'paths': [str(target)], 'installed_hash': core.folder_hash(target), 'commit': 'old'}
            dep = dict(id='base', skill='base', owner='rtb-financial-ui-design', install_method='skills-cli', source='example/repo')
            manifest = {'agent_discovery': {'x': [str(target.parent)]}, 'dependencies': [dep]}
            args = SimpleNamespace(ids=['base'], project=None, offline=False, max_age=1, force=False, dry_run=False)
            state = home / 'state'
            core.atomic_write(state / 'state.json', {'deps': {'base': record}})
            core.atomic_write(state / 'checks.json', {'base': {'commit': 'new', 'timestamp': time.time()}})
            lock_path = home / '.agents/.skill-lock.json'
            old_lock = {'source': 'example/repo', 'sourceUrl': 'https://github.com/example/repo', 'revision': 'old'}
            core.atomic_write(lock_path, {'skills': {'base': old_lock}})
            def run(*a, **kw):
                (target / 'SKILL.md').write_text('---\nname: base\n---\nnew\n', encoding='utf-8')
                core.atomic_write(lock_path, {'skills': {'base': dict(old_lock, revision='new')}})
                return SimpleNamespace(returncode=0)
            atomic = core.atomic_write
            def fail_state(path, data):
                if path == state / 'state.json':
                    raise OSError('injected state failure')
                return atomic(path, data)
            entry = {'paths': [str(target)], 'installed': {}}
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', state), mock.patch.object(core, 'inventory', return_value=[entry]), mock.patch.object(core, 'run', side_effect=run), mock.patch.object(core, 'atomic_write', side_effect=fail_state):
                output, code = update.update(manifest, args)
            self.assertEqual(code, 1, output)
            self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), old)
            self.assertEqual(json.loads(lock_path.read_text())['skills']['base'], old_lock)

    def test_restore_refuses_unrecorded_allowed_destination(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'one/base'
            victim = home / 'two/base'
            target.mkdir(parents=True)
            victim.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old', encoding='utf-8')
            (victim / 'SKILL.md').write_text('foreign', encoding='utf-8')
            manifest = {'agent_discovery': {'x': [str(target.parent), str(victim.parent)]}}
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target)]})
                meta_path = home / 'state/backups/base' / stamp / 'meta.json'
                meta = json.loads(meta_path.read_text())
                meta['copies'][0]['path'] = str(victim)
                meta['record']['paths'] = [str(victim)]
                meta_path.write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, 'invalid backup'):
                    backup.restore('base', stamp, manifest, 'base', [str(target)])
                self.assertEqual((victim / 'SKILL.md').read_text(), 'foreign')

    def test_backup_rejects_nested_junction(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            outside = home / 'outside'
            outside.mkdir()
            (outside / 'secret').write_text('outside')
            link = target / 'assets'
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(outside), str(link))
            else:
                link.symlink_to(outside, target_is_directory=True)
            if os.name == 'nt':
                self.assertTrue(link.is_junction())
            original = (outside / 'secret').read_bytes()
            with mock.patch.object(core, 'STATE', home / 'state'):
                with self.assertRaisesRegex(ValueError, 'manual action'):
                    backup.create('base', {'paths': [str(target)]})
                self.assertFalse((home / 'state/backups/base').exists())
            self.assertEqual((outside / 'secret').read_bytes(), original)
            self.assertFalse(any(home.glob('state/backups/**/secret')))

    def test_restore_refuses_corrupted_backup_content(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('---\nname: base\n---\n')
            (target / 'reference').write_text('original')
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target)]})
                saved = home / 'state/backups/base' / stamp / '0/reference'
                saved.write_text('corrupted')
                (target / 'reference').write_text('current')
                with self.assertRaisesRegex(ValueError, 'backup.*hash'):
                    backup.restore('base', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'base')
                self.assertEqual((target / 'reference').read_text(), 'current')

    def test_lock_entry_merge_retries_concurrent_change(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            lock = home / '.agents/.skill-lock.json'
            core.atomic_write(lock, {'skills': {'base': {'v': 1}, 'other': {'v': 1}}})
            original = backup.read_lock
            calls = [0]
            def read():
                data = original()
                calls[0] += 1
                if calls[0] == 1:
                    core.atomic_write(lock, {'skills': {'base': {'v': 1}, 'other': {'v': 2}, 'audit': {'foreign': True}}})
                return data
            with mock.patch.object(core, 'HOME', home), mock.patch.object(backup, 'read_lock', side_effect=read):
                backup.write_lock_entry('base', {'v': 3})
            self.assertEqual(json.loads(lock.read_text())['skills'], {'base': {'v': 3}, 'other': {'v': 2}, 'audit': {'foreign': True}})
            self.assertEqual(calls[0], 2)

    def test_restore_with_lock_corrupted_after_backup(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old')
            lock = home / '.agents/.skill-lock.json'
            core.atomic_write(lock, {'skills': {'base': {'v': 1}}})
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target)]}, 'base')
                (target / 'SKILL.md').write_text('new')
                lock.write_text('{')
                with self.assertWarnsRegex(RuntimeWarning, 'skills lock unreadable; left unchanged'):
                    backup.restore('base', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'base')
                self.assertEqual((target / 'SKILL.md').read_text(), 'old')
                self.assertEqual(lock.read_text(), '{')

    def test_backup_and_restore_with_unreadable_lock(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old')
            lock = home / '.agents/.skill-lock.json'
            lock.parent.mkdir(parents=True)
            lock.write_text('{')
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', home / 'state'):
                with self.assertWarnsRegex(RuntimeWarning, 'skills lock unreadable; left unchanged'):
                    stamp = backup.create('base', {'paths': [str(target)]}, 'base')
                (target / 'SKILL.md').write_text('new')
                with self.assertWarnsRegex(RuntimeWarning, 'skills lock unreadable; left unchanged'):
                    backup.restore('base', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'base')
                self.assertEqual((target / 'SKILL.md').read_text(), 'old')
                self.assertEqual(lock.read_text(), '{')

    def test_backup_restores_only_selected_lock_entry(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old', encoding='utf-8')
            lock = home / '.agents/.skill-lock.json'
            lock.parent.mkdir()
            core.atomic_write(lock, {'version': 3, 'skills': {'base': {'source': 'old'}, 'other': {'source': 'keep'}}})
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target)]}, 'base')
                core.atomic_write(lock, {'version': 3, 'skills': {'base': {'source': 'new'}, 'other': {'source': 'changed'}}})
                backup.restore('base', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'base')
                data = json.loads(lock.read_text())
                self.assertEqual(data['skills']['base']['source'], 'old')
                self.assertEqual(data['skills']['other']['source'], 'changed')

    def test_rollback_restores_exact_or_absent_lock_entry(self):
        from types import SimpleNamespace
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core, update
        for original in ({'source': 'old', 'revision': 'one', 'nested': {'x': 1}}, None):
            with self.subTest(original=original), tempfile.TemporaryDirectory() as root:
                home = Path(root)
                target = home / 'skills/base'
                target.mkdir(parents=True)
                (target / 'SKILL.md').write_text('---\nname: base\n---\nold\n', encoding='utf-8')
                lock_path = home / '.agents/.skill-lock.json'
                skills = {'other': {'value': 1}}
                if original is not None:
                    skills['base'] = original
                core.atomic_write(lock_path, {'skills': skills})
                record = {'paths': [str(target)], 'commit': 'old'}
                manifest = {'agent_discovery': {'x': [str(target.parent)]}, 'dependencies': [dict(id='base', skill='base', owner='rtb-financial-ui-design', install_method='skills-cli')]}
                with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', home / 'state'):
                    stamp = backup.create('base', record, 'base')
                    core.atomic_write(lock_path, {'skills': {'base': {'source': 'new'}, 'other': {'value': 2}}})
                    core.atomic_write(home / 'state/state.json', {'deps': {'base': record}})
                    args = SimpleNamespace(id='base', to=stamp, dry_run=False)
                    output, code = update.rollback(manifest, args)
                    self.assertEqual(code, 0, output)
                    actual = json.loads(lock_path.read_text())['skills']
                    self.assertEqual(actual.get('base'), original)
                    self.assertEqual(actual['other'], {'value': 2})

    def test_update_does_not_add_foreign_paths_to_backup(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills', '~/.codex/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            self.assertEqual(run('install').returncode, 0)
            foreign = home / '.codex/skills/base'
            foreign.mkdir(parents=True)
            (foreign / 'SKILL.md').write_text('foreign', encoding='utf-8')
            env['FAKE_HEAD'] = 'b' * 40
            result = reviewed_update(self, home, env, 'b' * 40, '--max-age', '0', '--force')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            meta = json.loads(next((home / 'state/backups/base').glob('*/meta.json')).read_text())
            self.assertNotIn(str(foreign), [item['path'] for item in meta['copies']])
            self.assertEqual((foreign / 'SKILL.md').read_text(), 'foreign')

    def test_restore_rejects_redirected_destination(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'skills/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old', encoding='utf-8')
            victim = home / 'other/base'
            victim.mkdir(parents=True)
            (victim / 'SKILL.md').write_text('victim', encoding='utf-8')
            manifest = {'agent_discovery': {'codex': [str(target.parent)]}}
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target)]})
                meta_path = home / 'state/backups/base' / stamp / 'meta.json'
                meta = json.loads(meta_path.read_text())
                meta['copies'][0]['path'] = str(victim)
                meta_path.write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, 'invalid backup'):
                    backup.restore('base', stamp, manifest, 'base')
                self.assertEqual((victim / 'SKILL.md').read_text(), 'victim')

    def test_restore_preserves_linked_skill(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import backup, core
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            target = home / 'canonical/base'
            target.mkdir(parents=True)
            (target / 'SKILL.md').write_text('old', encoding='utf-8')
            link = home / 'agent/base'
            link.parent.mkdir()
            try:
                if os.name == 'nt':
                    result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
                    if result.returncode:
                        self.skipTest('junction creation unavailable')
                else:
                    link.symlink_to(target, target_is_directory=True)
            except OSError:
                self.skipTest('link creation unavailable')
            with mock.patch.object(core, 'STATE', home / 'state'):
                stamp = backup.create('base', {'paths': [str(target), str(link)]})
                (target / 'SKILL.md').write_text('new', encoding='utf-8')
                backup.restore('base', stamp, {'agent_discovery': {'x': [str(target.parent), str(link.parent)]}}, 'base')
                self.assertEqual((link / 'SKILL.md').read_text(encoding='utf-8'), 'old')
                self.assertTrue(os.path.islink(link) or getattr(link, 'is_junction', lambda: False)())
                self.assertEqual(list(link.parent.glob('*.rtb-*')), [])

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
                        backup.restore('dep', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'skill')
                self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), 'current')

    def test_concurrent_processes_exclude_each_other(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / '.codex').mkdir()
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='', FAKE_SLEEP='2')
            command = [sys.executable, str(CLI), 'install']
            first = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            deadline = time.monotonic() + 10
            while not (home / 'calls.jsonl').exists() and time.monotonic() < deadline:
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
            manifest = {'self': {'name': 'design'}, 'agent_discovery': {'codex': ['~/.agents/skills'], 'claude-code': ['~/.claude/skills']}, 'dependencies': [dict(id='base', name='base', skill='base', owner='rtb-financial-ui-design', priority='base', requires_authorization=False, install_method='skills-cli', source='example/repo', reviewed_commit='a' * 40, skill_path='skills/base', trust='official', type='skill', agents=['codex', 'claude-code'])]}
            mf = home / 'manifest.json'
            mf.write_text(json.dumps(manifest), encoding='utf-8')
            fake = Path(__file__).parent / 'fixtures/fake_staged.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=root, RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_MANIFEST=str(mf), RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args], env=env, capture_output=True, text=True)
            self.assertEqual(run('install').returncode, 0)
            paths = [home / '.agents/skills/base/SKILL.md', home / '.claude/skills/base/SKILL.md']
            original = [p.read_bytes() for p in paths]
            env.update(FAKE_HEAD='b' * 40, FAKE_BAD_NAME='1')
            result = reviewed_update(self, home, env, 'b' * 40, '--max-age', '0')
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn('restored backup', result.stdout)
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
                        backup.restore('dep', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'skill')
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
                        backup.restore('dep', stamp, {'agent_discovery': {'x': [str(target.parent)]}}, 'skill')
                self.assertEqual((target / 'SKILL.md').read_text(encoding='utf-8'), 'current')


if __name__ == '__main__':
    unittest.main()