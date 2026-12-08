import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_update_uses_pinned_cache_despite_new_head(self):
        import time
        self.assertEqual(self.install().returncode, 0)
        (self.home / 'state/checks.json').write_text(json.dumps({'base': {'commit': B, 'timestamp': time.time()}}))
        self.env['FAKE_HEAD'] = 'c' * 40
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base'], env=self.env, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], B)
        self.assertEqual(record['source'], 'example/repo')
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in self.calls()))

    def test_claude_only_update(self):
        (self.home / '.codex').rmdir()
        (self.home / '.claude').mkdir()
        self.assertEqual(self.install().returncode, 0)
        self.env['FAKE_HEAD'] = B
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0'], env=self.env, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        self.assertEqual((self.home / '.claude/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual(record['installed_commit'], B)
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in self.calls()))

    def test_concurrent_foreign_lock_entry_cannot_redirect_update(self):
        self.assertEqual(self.install().returncode, 0)
        self.env.update(FAKE_HEAD=B, FAKE_REREGISTER='1')
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0'], env=self.env, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        self.assertEqual((record['source'], record['installed_commit']), ('example/repo', B))
        self.assertEqual((self.home / '.agents/skills/base/SKILL.md').read_text(), '---\nname: base\n---\n' + B)
        calls = self.calls()
        self.assertFalse(any(call[:2] == ['skills', 'update'] for call in calls))
        self.assertTrue(all(call[2] != 'foreign/repo' for call in calls if call[:2] == ['skills', 'add']))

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


if __name__ == '__main__':
    unittest.main()
