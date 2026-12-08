import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from helpers import reviewed_update

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'rtb-financial-ui-design/scripts/rtb_design_deps.py'
FAKE = ROOT / 'tests/fixtures/fake_staged.py'
A = 'a' * 40
B = 'b' * 40


class StagedInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        (self.home / '.codex').mkdir()
        dep = dict(id='base', name='base', skill='base', skill_path='skills/base',
                   owner='rtb-financial-ui-design', priority='base', requires_authorization=False,
                   install_method='skills-cli', source='example/repo', reviewed_commit=A,
                   trust='official', type='skill', agents=['codex', 'claude-code'])
        self.manifest = {'self': {'name': 'design'},
                         'agent_discovery': {'codex': ['~/.agents/skills'], 'claude-code': ['~/.claude/skills']},
                         'dependencies': [dep]}
        self.mf = self.home / 'manifest.json'
        self.write_manifest()
        cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, FAKE, kind)
        self.env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(self.home), RTB_UI_DESIGN_HOME=str(self.home / 'state'),
                        RTB_UI_DESIGN_MANIFEST=str(self.mf), RTB_UI_DESIGN_GIT_CMD=cmd('git'),
                        RTB_UI_DESIGN_SKILLS_CMD=cmd('skills'), RTB_UI_DESIGN_AUDIT_CMD='')

    def write_manifest(self):
        self.mf.write_text(json.dumps(self.manifest), encoding='utf-8')

    def install(self):
        return subprocess.run([sys.executable, str(CLI), 'install'], env=self.env, capture_output=True, text=True)

    def calls(self):
        return [json.loads(line) for line in (self.home / 'calls.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_update_requires_exact_sha_approval_after_content_review(self):
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        before = (self.home / '.agents/skills/base/SKILL.md').read_bytes()
        command = [sys.executable, str(CLI), 'update', 'base', '--max-age', '0', '--json']
        pending = subprocess.run(command, env=self.env, capture_output=True, text=True)
        self.assertEqual(pending.returncode, 0, (pending.stdout, pending.stderr))
        action = json.loads(pending.stdout)['actions'][0]
        self.assertIn('review required', action['status'])
        diff = Path(action['review_path'])
        self.assertIn('+new instructions', diff.read_text())
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_bytes(), before)
        bad = subprocess.run(command + ['--approve', 'c' * 40], env=self.env, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1, (bad.stdout, bad.stderr))
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_bytes(), before)
        approved = subprocess.run(command + ['--approve', B], env=self.env, capture_output=True, text=True)
        self.assertEqual(approved.returncode, 0, (approved.stdout, approved.stderr))
        self.assertIn('updated', approved.stdout)
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)

    def test_approval_without_review_file_does_not_mutate_skills(self):
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        skill = self.home / '.agents/skills/base/SKILL.md'
        before = skill.read_bytes()
        adds = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--approve', B], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, (result.stdout, result.stderr))
        self.assertIn('approval requires matching', result.stdout)
        self.assertFalse((self.home / 'state/reviews/base-bbbbbbb.diff').exists())
        self.assertEqual(skill.read_bytes(), before)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), adds)

    def test_legacy_backup_requires_pinned_revision_match(self):
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        update = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(update.returncode, 0, update.stdout)
        meta_path = next((self.home / 'state/backups/base').glob('*/meta.json'))
        meta = json.loads(meta_path.read_text())
        for item in meta['copies']:
            item.pop('hash', None)
        meta_path.write_text(json.dumps(meta))
        rollback = subprocess.run([sys.executable, str(CLI), 'rollback', 'base'], env=self.env, capture_output=True, text=True)
        self.assertEqual(rollback.returncode, 0, (rollback.stdout, rollback.stderr))
        self.assertIn('restored verified revision aaaaaaa', rollback.stdout)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertTrue(record['installed_hash'].startswith('v2:'))

    def test_legacy_backup_rejects_missing_commit_and_damaged_copy(self):
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        self.assertEqual(reviewed_update(self, self.home, self.env, B, '--max-age', '0').returncode, 0)
        meta_path = next((self.home / 'state/backups/base').glob('*/meta.json'))
        meta = json.loads(meta_path.read_text())
        for item in meta['copies']:
            item.pop('hash', None)
        original = dict(meta['record'])
        meta['record'].pop('installed_commit', None)
        meta['record'].pop('commit', None)
        meta_path.write_text(json.dumps(meta))
        def rollback():
            return subprocess.run([sys.executable, str(CLI), 'rollback', 'base', '--to', meta_path.parent.name], env=self.env, capture_output=True, text=True)
        result = rollback()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('legacy backup requires installed commit', result.stdout + result.stderr)
        meta['record'] = original
        meta_path.write_text(json.dumps(meta))
        (meta_path.parent / meta['copies'][0]['key'] / 'extra').write_text('damage')
        result = rollback()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('legacy backup does not match', result.stdout + result.stderr)
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)

    def test_legacy_baseline_is_unknown_and_verified_before_update(self):
        self.assertEqual(self.install().returncode, 0)
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        data['deps']['base']['installed_hash'] = 'legacy-digest'
        state.write_text(json.dumps(data))
        check = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=self.env, capture_output=True, text=True)
        self.assertIn('unknown-baseline', check.stdout)
        self.assertNotIn('locally-modified', check.stdout)
        self.env['FAKE_HEAD'] = B
        update = reviewed_update(self, self.home, self.env, B, '--max-age', '0', '--json')
        self.assertEqual(update.returncode, 0, (update.stdout, update.stderr))
        record = json.loads(state.read_text())['deps']['base']
        self.assertTrue(record['installed_hash'].startswith('v2:'))
        self.assertEqual(record['installed_commit'], B)
        checkouts = [c[-1] for c in self.calls() if c[:1] == ['git'] and len(c) > 3 and c[3] == 'checkout']
        self.assertIn(A, checkouts[1:])

    def test_modified_legacy_baseline_refused_even_with_force(self):
        self.assertEqual(self.install().returncode, 0)
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        data['deps']['base']['installed_hash'] = 'legacy-digest'
        state.write_text(json.dumps(data))
        (self.home / '.agents/skills/base/SKILL.md').write_text('---\nname: base\n---\nmodified')
        self.env['FAKE_HEAD'] = B
        before = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        update = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0', '--force'], env=self.env, capture_output=True, text=True)
        self.assertEqual(update.returncode, 1, update.stdout)
        self.assertIn('legacy baseline', update.stdout)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), before)

    def test_later_claude_is_reported_but_not_targeted(self):
        self.assertEqual(self.install().returncode, 0)
        (self.home / '.claude').mkdir()
        self.env['FAKE_HEAD'] = B
        dry = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0', '--dry-run', '--json'], env=self.env, capture_output=True, text=True)
        live = reviewed_update(self, self.home, self.env, B, '--max-age', '0', '--json')
        self.assertEqual((dry.returncode, live.returncode), (0, 0), (dry.stdout, live.stdout))
        for result in (dry, live):
            self.assertIn('claude-code', json.dumps(json.loads(result.stdout)['actions'][0]['new_agents']))
        add = [call for call in self.calls() if call[:2] == ['skills', 'add']][-1]
        self.assertEqual(add[add.index('-a') + 1:], ['codex'])
        self.assertFalse((self.home / '.claude/skills/base').exists())

    def test_gentle_shell_is_covered_by_recorded_canonical_agent(self):
        self.assertEqual(self.install().returncode, 0)
        (self.home / '.gentle-shell').mkdir()
        self.manifest['dependencies'][0]['agents'] += ['gentle-shell']
        self.manifest['agent_discovery']['gentle-shell'] = ['~/.agents/skills']
        self.write_manifest()
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        data['deps']['base']['agents'].append('gentle-shell')
        state.write_text(json.dumps(data))
        self.env['FAKE_HEAD'] = B
        dry = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0', '--dry-run', '--json'], env=self.env, capture_output=True, text=True)
        self.assertEqual(dry.returncode, 0, dry.stdout)
        self.assertIn('covered by canonical ~/.agents/skills', dry.stdout)
        result = reviewed_update(self, self.home, self.env, B, '--max-age', '0', '--json')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('covered by canonical ~/.agents/skills', result.stdout)
        add = [c for c in self.calls() if c[:2] == ['skills', 'add']][-1]
        self.assertEqual(add[add.index('-a') + 1:], ['codex'])

    def test_install_from_real_packed_git(self):
        import shutil
        git = shutil.which('git')
        if not git:
            self.skipTest('git unavailable')
        source = self.home / 'source'
        source.mkdir()
        def git_call(*args):
            return subprocess.run([git, '-C', str(source), *args], check=True, capture_output=True, text=True).stdout.strip()
        git_call('init')
        git_call('config', 'user.email', 'test@example.com')
        git_call('config', 'user.name', 'Test')
        (source / 'skills/base').mkdir(parents=True)
        (source / 'skills/base/SKILL.md').write_text('---\nname: base\n---\n', encoding='utf-8')
        git_call('add', '.')
        git_call('commit', '-m', 'fixture')
        git_call('gc')
        self.manifest['dependencies'][0]['reviewed_commit'] = git_call('rev-parse', 'HEAD')
        self.write_manifest()
        self.env.update(FAKE_REAL_GIT=git, FAKE_REAL_SOURCE=source.as_uri())
        result = self.install()
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n')
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], self.manifest['dependencies'][0]['reviewed_commit'])
        self.assertEqual(list((self.home / 'state/staging').iterdir()), [])

    def test_install_survives_cleanup_failure(self):
        runner = self.home / 'runner.py'
        runner.write_text(
            'import runpy, sys\n'
            f'sys.path.insert(0, {str(CLI.parent)!r})\n'
            'from rtb_design import staging\n'
            'def fail(*args, **kwargs): raise OSError("forced cleanup failure")\n'
            'staging.shutil.rmtree = fail\n'
            f'sys.argv = [{str(CLI)!r}, "install"]\n'
            f'runpy.run_path({str(CLI)!r}, run_name="__main__")\n', encoding='utf-8')
        result = subprocess.run([sys.executable, str(runner)], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn('forced cleanup failure', result.stderr)
        self.assertTrue((self.home / '.agents/skills/base/SKILL.md').exists())
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], A)
        self.assertEqual(len(list((self.home / 'state/staging').iterdir())), 1)

    def test_unreviewed_head_installs_reviewed_content_from_local_checkout(self):
        self.env['FAKE_HEAD'] = B
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertIn('newer upstream available; review required before update', result.stdout)
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(encoding='utf-8'), '---\nname: base\n---\n' + A)
        record = json.loads((self.home / 'state/state.json').read_text(encoding='utf-8'))['deps']['base']
        self.assertEqual(record['installed_commit'], A)
        add = next(call for call in self.calls() if call[:2] == ['skills', 'add'])
        self.assertNotEqual(add[2], 'example/repo')
        self.assertFalse(Path(add[2]).exists())
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in self.calls()))

    def test_changing_head_cannot_change_reviewed_content(self):
        self.env['FAKE_HEAD_SEQUENCE'] = ','.join((A, B, A))
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(encoding='utf-8'), '---\nname: base\n---\n' + A)
        self.assertEqual(json.loads((self.home / 'state/state.json').read_text())['deps']['base']['installed_commit'], A)

    def test_staging_cleanup_on_checkout_failure(self):
        self.env['FAKE_CHECKOUT_FAIL'] = '1'
        result = self.install()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stderr, '')
        clones = [call for call in self.calls() if call[:2] == ['git', 'clone']]
        self.assertTrue(clones, 'expected a staged clone')
        self.assertFalse(Path(clones[0][-1]).exists())
        self.assertFalse((self.home / '.agents/skills/base').exists())
        self.assertFalse((self.home / 'state/state.json').exists())

    def test_install_rejects_external_link_target(self):
        (self.home / '.codex').rmdir()
        (self.home / '.claude').mkdir()
        self.env['FAKE_EXTERNAL_TARGET'] = '1'
        result = self.install()
        self.assertEqual(result.returncode, 1, (result.stdout, result.stderr))
        self.assertIn('linked skill target', result.stdout)
        state = self.home / 'state/state.json'
        self.assertFalse(state.exists())
        outside = self.home / 'external/base/SKILL.md'
        self.assertEqual(outside.read_text(), '---\nname: base\n---\n' + A)
        link = self.home / '.claude/skills/base'
        if os.name == 'nt':
            self.assertTrue(link.is_junction())
        else:
            self.assertTrue(link.is_symlink())

    def test_claude_only_records_canonical_target(self):
        (self.home / '.codex').rmdir()
        (self.home / '.claude').mkdir()
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        paths = json.loads((self.home / 'state/state.json').read_text())['deps']['base']['paths']
        self.assertIn(str(self.home / '.agents/skills/base'), paths)
        self.assertIn(str(self.home / '.claude/skills/base'), paths)

    def test_lock_recreated_and_unrelated_entries_preserved(self):
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        lock = self.home / '.agents/.skill-lock.json'
        data = json.loads(lock.read_text())
        self.assertEqual(data['version'], 3)
        self.assertEqual(data['dismissed'], {})
        self.assertIn('base', data['skills'])

    def test_update_review_gate_blocks_script_without_acceptance(self):
        self.assertEqual(self.install().returncode, 0)
        self.env.update(FAKE_HEAD=B, FAKE_REVIEW_SCRIPT='1')
        before = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        result = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), before + 1)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn('helper.py', result.stderr)

    def test_update_uses_pinned_cache_despite_new_head(self):
        import time
        self.assertEqual(self.install().returncode, 0)
        (self.home / 'state/checks.json').write_text(json.dumps({'base': {'commit': B, 'timestamp': time.time()}}))
        self.env['FAKE_HEAD'] = 'c' * 40
        result = reviewed_update(self, self.home, self.env, B)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn('Pre-install review', result.stderr)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], B)
        self.assertEqual(record['source'], 'example/repo')
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in self.calls()))

    def test_update_refuses_nested_junction_even_with_force(self):
        self.assertEqual(self.install().returncode, 0)
        outside = self.home / 'outside'
        outside.mkdir()
        (outside / 'secret').write_text('outside')
        link = self.home / '.agents/skills/base/assets'
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        self.env['FAKE_HEAD'] = B
        before = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0', '--force'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, (result.stdout, result.stderr))
        self.assertIn('manual action required', result.stdout)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), before)
        self.assertFalse((self.home / 'state/backups/base').exists())

    def test_update_refuses_stale_recorded_destination_before_backup(self):
        self.assertEqual(self.install().returncode, 0)
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        stale = self.home / 'stale/base'
        stale.mkdir(parents=True)
        (stale / 'SKILL.md').write_text((self.home / '.agents/skills/base/SKILL.md').read_text())
        data['deps']['base']['paths'].append(str(stale))
        state.write_text(json.dumps(data))
        self.env['FAKE_HEAD'] = B
        before = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('invalid recorded destination', result.stdout)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), before)
        self.assertFalse((self.home / 'state/backups/base').exists())

    def test_claude_only_update(self):
        (self.home / '.codex').rmdir()
        (self.home / '.claude').mkdir()
        self.manifest['dependencies'][0]['agents'] = ['codex', 'claude-code', 'pi', 'gentle-shell']
        self.manifest['agent_discovery'].update({'pi': ['~/.agents/skills'], 'gentle-shell': ['~/.agents/skills']})
        self.write_manifest()
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        result = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn('Pre-install review', result.stderr)
        self.assertEqual((self.home / '.claude/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], B)
        add = [call for call in self.calls() if call[:2] == ['skills', 'add']][-1]
        self.assertEqual(add[add.index('-a') + 1:], ['claude-code'])
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in self.calls()))

    def test_concurrent_foreign_lock_entry_cannot_redirect_update(self):
        self.assertEqual(self.install().returncode, 0)
        self.env.update(FAKE_HEAD=B, FAKE_REREGISTER='1')
        result = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn('Pre-install review', result.stderr)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual((record['source'], record['installed_commit']), ('example/repo', B))
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        calls = self.calls()
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in calls))
        self.assertTrue(all(call[2] != 'foreign/repo' for call in calls if call[:2] == ['skills', 'add']))

    def test_failed_install_preserves_junction_created_during_staging(self):
        self.manifest['agent_discovery']['codex'].append('~/.codex/skills')
        self.write_manifest()
        self.env.update(FAKE_ADD_FAIL='1', FAKE_RACE_LINK='1')
        result = self.install()
        self.assertEqual(result.returncode, 1, result.stdout)
        link = self.home / '.codex/skills/base'
        self.assertTrue(os.path.islink(link) or getattr(link, 'is_junction', lambda: False)())
        self.assertFalse((self.home / '.agents/skills/base').exists())

    def test_failed_install_preserves_concurrent_alternate_directory(self):
        self.manifest['agent_discovery']['codex'].append('~/.codex/skills')
        self.write_manifest()
        self.env.update(FAKE_ADD_FAIL='1', FAKE_RACE_DEST='1')
        result = self.install()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual((self.home / '.codex/skills/base/foreign').read_text(), 'other installer')
        self.assertFalse((self.home / '.agents/skills/base').exists())

    def test_failure_restores_old_lock_and_preserves_unrelated(self):
        lock = self.home / '.agents/.skill-lock.json'
        lock.parent.mkdir(parents=True)
        original = {'version': 3, 'skills': {'base': {'source': 'old'}, 'other': {'source': 'other'}}, 'dismissed': {}}
        lock.write_text(json.dumps(original))
        self.env['FAKE_ADD_FAIL'] = '1'
        result = self.install()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stderr, '')
        self.assertEqual(json.loads(lock.read_text()), original)
        self.assertFalse((self.home / '.agents/skills/base').exists())
        clones = [call for call in self.calls() if call[:2] == ['git', 'clone']]
        self.assertTrue(clones, 'expected a staged clone')
        self.assertFalse(Path(clones[0][-1]).exists())
        self.assertFalse((self.home / 'state/state.json').exists())


class CleanupTests(unittest.TestCase):
    def test_staging_rejects_linked_skill_file(self):
        from unittest import mock
        sys.path.insert(0, str(ROOT / 'rtb-financial-ui-design/scripts'))
        self.addCleanup(sys.path.remove, str(ROOT / 'rtb-financial-ui-design/scripts'))
        from rtb_design import staging
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / 'checkout'
            skill = repo / 'skills/base'
            skill.mkdir(parents=True)
            outside = Path(temp) / 'outside'
            outside.write_text('---\nname: base\n---\n')
            try:
                (skill / 'SKILL.md').symlink_to(outside)
            except OSError:
                self.skipTest('file symlink unavailable')
            result = mock.Mock(returncode=0, stdout=A)
            with mock.patch.object(staging.core, 'STATE', Path(temp)), \
                 mock.patch.object(staging.tempfile, 'mkdtemp', return_value=str(repo)), \
                 mock.patch.object(staging.core, 'run', return_value=result):
                with self.assertRaisesRegex(ValueError, 'link'):
                    with staging.stage({'id': 'base', 'skill_path': 'skills/base', 'skill': 'base', 'source': 'x/y'}, A):
                        pass

    def test_state_reverted_after_post_write_failure(self):
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest import mock
        sys.path.insert(0, str(ROOT / 'rtb-financial-ui-design/scripts'))
        self.addCleanup(sys.path.remove, str(ROOT / 'rtb-financial-ui-design/scripts'))
        from rtb_design import core, mutate
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home / '.codex').mkdir()
            state = home / 'state'
            dest = home / '.agents/skills/base'
            dep = dict(id='base', skill='base', skill_path='skills/base', owner='rtb-financial-ui-design', priority='base', install_method='skills-cli', source='x/y', reviewed_commit=A, agents=['codex'])
            manifest = {'dependencies': [dep], 'agent_discovery': {'codex': ['~/.agents/skills']}}
            args = SimpleNamespace(project=None, include=[], offline=False, dry_run=False)
            @contextmanager
            def stage(*_):
                yield home, home, 'hash'
            def run(cmd, **_):
                if 'add' in cmd:
                    dest.mkdir(parents=True)
                    (dest / 'SKILL.md').write_text('---\nname: base\n---\n')
                return SimpleNamespace(returncode=0, stdout=A)
            original = core.atomic_write
            failed = [False]
            def write(path, data):
                original(path, data)
                if path == state / 'state.json' and not failed[0]:
                    failed[0] = True
                    raise OSError('post-write failure')
            with mock.patch.object(core, 'HOME', home), mock.patch.object(core, 'STATE', state), \
                 mock.patch.object(core, 'inventory', return_value=[{'paths': []}]), \
                 mock.patch.object(core, 'run', side_effect=run), \
                 mock.patch.object(core, 'folder_hash', return_value='hash'), \
                 mock.patch.object(core, 'atomic_write', side_effect=write), \
                 mock.patch.object(mutate.staging, 'stage', side_effect=stage):
                _, code = mutate.install(manifest, args)
            self.assertEqual(code, 1)
            self.assertNotIn('base', json.loads((state / 'state.json').read_text())['deps'])
            self.assertFalse(dest.exists())

    def test_real_packed_git_cleanup(self):
        import shutil
        from unittest import mock
        git = shutil.which('git')
        if not git:
            self.skipTest('git unavailable')
        sys.path.insert(0, str(ROOT / 'rtb-financial-ui-design/scripts'))
        self.addCleanup(sys.path.remove, str(ROOT / 'rtb-financial-ui-design/scripts'))
        from rtb_design import staging
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source'
            source.mkdir()
            def run_git(*args):
                return subprocess.run([git, '-C', str(source), *args], check=True, capture_output=True, text=True).stdout.strip()
            run_git('init')
            run_git('config', 'user.email', 'test@example.com')
            run_git('config', 'user.name', 'Test')
            (source / 'skills/base').mkdir(parents=True)
            (source / 'skills/base/SKILL.md').write_text('---\nname: base\n---\n', encoding='utf-8')
            run_git('add', '.')
            run_git('commit', '-m', 'fixture')
            run_git('gc')
            sha = run_git('rev-parse', 'HEAD')
            original_run = staging.core.run
            def local_run(args, **kwargs):
                args = [source.as_uri() if arg == 'https://github.com/x/y' else arg for arg in args]
                return original_run(args, **kwargs)
            with mock.patch.object(staging.core, 'STATE', root / 'state'), \
                 mock.patch.object(staging.core, 'command', return_value=[git]), \
                 mock.patch.object(staging.core, 'run', side_effect=local_run):
                with staging.stage({'id': 'base', 'skill_path': 'skills/base', 'skill': 'base', 'source': 'x/y'}, sha) as (repo, skill, _):
                    self.assertTrue(list((repo / '.git/objects/pack').glob('*.idx')))
                    installed = root / 'installed'
                    shutil.copytree(skill, installed)
                self.assertFalse(repo.exists())
                self.assertTrue((installed / 'SKILL.md').exists())

    def test_cleanup_failure_does_not_override_success(self):
        from unittest import mock
        sys.path.insert(0, str(ROOT / 'rtb-financial-ui-design/scripts'))
        self.addCleanup(sys.path.remove, str(ROOT / 'rtb-financial-ui-design/scripts'))
        from rtb_design import staging
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / 'checkout'
            repo.mkdir()
            (repo / 'skills/base').mkdir(parents=True)
            result = mock.Mock(returncode=0, stdout=A)
            with mock.patch.object(staging.core, 'STATE', Path(temp)), \
                 mock.patch.object(staging.tempfile, 'mkdtemp', return_value=str(repo)), \
                 mock.patch.object(staging.core, 'run', return_value=result), \
                 mock.patch('rtb_design.mutate.verify', return_value=True), \
                 mock.patch.object(staging.shutil, 'rmtree', side_effect=OSError('denied')):
                with self.assertWarnsRegex(RuntimeWarning, 'checkout'):
                    with staging.stage({'id': 'base', 'skill_path': 'skills/base', 'skill': 'base', 'source': 'x/y'}, A):
                        pass


if __name__ == '__main__':
    unittest.main()
