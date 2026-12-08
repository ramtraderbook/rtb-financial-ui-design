import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'rtb-financial-ui-design/scripts/rtb_design_deps.py'


class CoreTests(unittest.TestCase):
    def test_missing_and_stubs(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home,
                       RTB_UI_DESIGN_HOME=str(Path(home) / 'state'))
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertTrue(any(x['state'] == 'missing' for x in json.loads(result.stdout)['dependencies']))
            result = subprocess.run([sys.executable, str(CLI), 'install', '--offline'], env=dict(env, RTB_UI_DESIGN_AUDIT_CMD=''), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('skipped: offline', result.stdout)

    def test_offline_unknown_and_read_only_boundaries(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            state = home / 'state'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(state),
                       RTB_UI_DESIGN_AUDIT_CMD='', RTB_UI_DESIGN_SKILLS_CMD='"%s" "%s" skills' % (sys.executable, fake),
                       RTB_UI_DESIGN_GIT_CMD='"%s" "%s" git' % (sys.executable, fake), FAKE_CALLS=str(state / 'calls'))
            marker = home / 'unchanged.txt'
            marker.write_text('unchanged', encoding='utf-8')
            def snapshot():
                return {str(p.relative_to(home)): p.read_bytes() for p in home.rglob('*') if p.is_file() and state not in p.parents}
            original = snapshot()
            for args in (('status', '--offline'), ('doctor', '--offline'), ('discover', 'financial', '--offline'), ('check', '--offline'), ('check',)):
                before = snapshot()
                result = subprocess.run([sys.executable, str(CLI), *args, '--json'], env=env, capture_output=True, text=True)
                self.assertIn(result.returncode, (0, 1), result.stderr)
                self.assertEqual(snapshot(), before)
                if args == ('check', '--offline'):
                    entry = next(d for d in json.loads(result.stdout)['dependencies'] if d['id'] == 'financial-ui-patterns')
                    self.assertEqual((entry['update_status'], entry['reason']), ('unknown', 'offline'))
                    self.assertFalse(state.exists())
            self.assertEqual(snapshot(), original)

    def test_all_base_present_exit_zero(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            manifest = json.loads((ROOT / 'rtb-financial-ui-design/config/dependencies.json').read_text(encoding='utf-8'))
            for dep in manifest['dependencies']:
                if dep['priority'] == 'base':
                    path = home / '.agents/skills' / dep['skill']
                    path.mkdir(parents=True, exist_ok=True)
                    (path / 'SKILL.md').write_text('---\nname: ' + dep['skill'] + '\n---\n', encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_AUDIT_CMD='')
            for command in ('status', 'doctor'):
                result = subprocess.run([sys.executable, str(CLI), command, '--offline', '--json'], env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (0, ''))

    def test_resolver_and_project_axe(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            project = home / 'project'
            project.mkdir()
            (project / 'package.json').write_text(json.dumps({'devDependencies': {'@axe-core/playwright': '1.0'}}), encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json', '--project', str(project)], env=env, capture_output=True, text=True)
            entry = next(d for d in json.loads(result.stdout)['dependencies'] if d['id'] == 'axe-core')
            self.assertEqual(entry['state'], 'per-project')
            self.assertTrue(entry['project_present'])
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
            entry = next(d for d in json.loads(result.stdout)['dependencies'] if d['id'] == 'axe-core')
            self.assertEqual(entry['state'], 'per-project (no --project)')
            script = 'import sys; sys.dont_write_bytecode=True; sys.path.insert(0,sys.argv[1]); from rtb_design.core import resolve_command; print(resolve_command([sys.argv[2], "arg"])[0])'
            result = subprocess.run([sys.executable, '-c', script, str(CLI.parent), sys.executable], env=env, capture_output=True, text=True)
            self.assertEqual(result.stdout.strip(), sys.executable)

    def test_missing_design_check_latest(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / 'state'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(state), RTB_UI_DESIGN_AUDIT_CMD='',
                       RTB_UI_DESIGN_GIT_CMD='"%s" "%s" git' % (sys.executable, fake), FAKE_CALLS=str(state / 'calls'))
            result = subprocess.run([sys.executable, str(CLI), 'check', '--json'], env=env, capture_output=True, text=True)
            entry = next(d for d in json.loads(result.stdout)['dependencies'] if d['id'] == 'financial-ui-patterns')
            self.assertEqual(entry['update_status'], 'not installed; latest abc123')

    @unittest.skipUnless(os.name == 'nt', 'Windows batch execution')
    def test_windows_batch_command_on_path(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            (home / 'fake-skills.cmd').write_text('@echo off\r\necho fake/test@one 2 installs\r\necho https://skills.sh/fake/test/one\r\n', encoding='utf-8')
            env = dict(os.environ, PATH=str(home) + os.pathsep + os.environ.get('PATH', ''), RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_SKILLS_CMD='fake-skills')
            result = subprocess.run([sys.executable, str(CLI), 'discover', 'one', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(len(json.loads(result.stdout)['candidates']), 1, result.stdout)

    def test_doctor_shared_missing_warns_without_failure(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for name in ('financial-ui-patterns', 'financial-ui-styles', 'dashboard-design'):
                path = home / '.agents/skills' / name
                path.mkdir(parents=True)
                (path / 'SKILL.md').write_text('---\nname: ' + name + '\n---\n', encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_AUDIT_CMD='')
            result = subprocess.run([sys.executable, str(CLI), 'doctor', '--offline', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertIn('playwright', json.loads(result.stdout)['warnings'])

    def test_other_mcp_config_formats(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            files = {'.pi/agent/mcp.json': json.dumps({'mcpServers': {'playwright': {}}}),
                     '.codex/config.toml': '[mcp_servers.chrome-devtools]\ncommand = "test"\n',
                     '.claude.json': json.dumps({'mcpServers': {'axe-core': {}}})}
            for name, content in files.items():
                path = home / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'))
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            entries = {d['id']: d for d in json.loads(result.stdout)['dependencies']}
            for name in ('playwright', 'chrome-devtools-mcp'):
                self.assertEqual(entries[name]['configuration'], 'configured')
            self.assertEqual(entries['axe-core']['state'], 'per-project (no --project)')

    def test_active_gentle_store_version(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            for version in ('4.6.0', '5.1.0-main.abc', '5.0.0'):
                path = home / ('AppData/Local/pnpm/store/v1/links/@/gentle-pi/' + version + '/x/node_modules/gentle-pi/skills/design')
                path.mkdir(parents=True)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'))
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            entry = next(d for d in json.loads(result.stdout)['dependencies'] if d['id'] == 'gentle-design')
            self.assertEqual(entry['version'], '5.1.0')
            self.assertIn('5.1.0-main.abc', entry['active_path'])
            self.assertEqual(entry['stale_copies'], 2)
            self.assertNotIn('4.6.0', json.dumps(entry))

    def test_human_output_is_not_json(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(Path(home) / 'state'))
            result = subprocess.run([sys.executable, str(CLI), 'status'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('financial-ui-patterns', result.stdout)
            self.assertIn('Summary:', result.stdout)
            lines = result.stdout.splitlines()
            self.assertEqual(lines[0].index('STATE'), next(line for line in lines if line.startswith('financial-ui-patterns')).index('missing'))
            doctor = subprocess.run([sys.executable, str(CLI), 'doctor', '--offline'], env=env, capture_output=True, text=True)
            for label in ('Tools:', 'Agents:', 'Self:', 'Audit CLI:', 'Gentle-pi:', 'missing (owned by rtb-financial-ui-audit; run: rtb-ui-update install/update)'):
                self.assertIn(label, doctor.stdout)
            with self.assertRaises(ValueError):
                json.loads(result.stdout)

    def test_installed_modified_and_gentle_managed(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            state = home / 'state'
            skill = home / '.agents/skills/financial-ui-patterns'
            skill.mkdir(parents=True)
            (skill / 'SKILL.md').write_bytes(b'---\nname: financial-ui-patterns\n---\noriginal')
            gentle = home / 'AppData/Local/pnpm/store/v1/links/@/gentle-pi/1/x/node_modules/gentle-pi/skills/design'
            gentle.mkdir(parents=True)
            (gentle / 'SKILL.md').write_text('native', encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(state))
            def status():
                result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (1, ''))
                return {d['id']: d for d in json.loads(result.stdout)['dependencies']}
            entries = status()
            self.assertEqual(entries['financial-ui-patterns']['state'], 'installed')
            self.assertEqual(entries['financial-ui-patterns']['baseline'], 'unknown-baseline')
            self.assertTrue(entries['financial-ui-patterns']['agents']['codex'])
            self.assertEqual(entries['gentle-design']['state'], 'gentle-managed')
            state.mkdir()
            sys.path.insert(0, str(CLI.parent))
            from rtb_design import core
            digest = core.folder_hash(skill)
            (state / 'state.json').write_text(json.dumps({'deps': {'financial-ui-patterns': {'installed_hash': digest}}}), encoding='utf-8')
            self.assertEqual(status()['financial-ui-patterns']['state'], 'installed')
            second = home / '.claude/skills/financial-ui-patterns'
            second.mkdir(parents=True)
            original = (skill / 'SKILL.md').read_bytes()
            (second / 'SKILL.md').write_bytes(original)
            for broken in (skill, second):
                for contents in (None, b'---\nname: wrong\n---\n'):
                    descriptor = broken / 'SKILL.md'
                    if contents is None:
                        descriptor.unlink()
                    else:
                        descriptor.write_bytes(contents)
                    entry = status()['financial-ui-patterns']
                    self.assertEqual(entry['state'], 'incomplete')
                    self.assertEqual(entry['incomplete_paths'], [str(broken)])
                    descriptor.write_bytes(original)
            (skill / 'SKILL.md').write_bytes(b'---\nname: financial-ui-patterns\n---\nchanged')
            self.assertEqual(status()['financial-ui-patterns']['state'], 'locally-modified')

    def test_check_dry_run_and_rejects_selector(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            fake = ROOT / 'tests/fixtures/fake_command.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'),
                       RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD=cmd('audit'), FAKE_CALLS=str(home / 'calls'))
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), 'check', *args], env=env, capture_output=True, text=True)
            result = run('--dry-run')
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            self.assertIn('financial-ui-patterns', result.stdout)
            self.assertIn('would check', result.stdout)
            self.assertFalse((home / 'calls').exists())
            self.assertFalse((home / 'state/checks.json').exists())
            result = run('--json', 'financial-ui-patterns')
            self.assertEqual((result.returncode, result.stdout), (2, ''))
            self.assertIn('unrecognized arguments: financial-ui-patterns', result.stderr)
            self.assertFalse((home / 'calls').exists())
            self.assertFalse((home / 'state/checks.json').exists())

    def test_incomplete_skill_and_gentle_shell_detection(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            (home / '.gentle-shell').mkdir()
            skill = home / '.agents/skills/financial-ui-patterns'
            skill.mkdir(parents=True)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'), RTB_UI_DESIGN_AUDIT_CMD='')
            def run(*args):
                return subprocess.run([sys.executable, str(CLI), *args, '--json'], env=env, capture_output=True, text=True)
            for contents in (None, '---\nname: wrong\n---\n'):
                if contents:
                    (skill / 'SKILL.md').write_text(contents, encoding='utf-8')
                status = run('status')
                self.assertEqual(next(d for d in json.loads(status.stdout)['dependencies'] if d['id'] == 'financial-ui-patterns')['state'], 'incomplete')
                doctor = run('doctor', '--offline')
                self.assertEqual(doctor.returncode, 1)
                install = run('install', '--dry-run')
                actions = {a['id']: a['status'] for a in json.loads(install.stdout)['actions']}
                self.assertIn('incomplete', actions['financial-ui-patterns'])
                self.assertIn('planned:', actions['dashboard-design'])
                self.assertIn('codex', actions['dashboard-design'])
            (skill / 'SKILL.md').write_text('---\nname: financial-ui-patterns\n---\n', encoding='utf-8')
            status = run('status')
            self.assertEqual(next(d for d in json.loads(status.stdout)['dependencies'] if d['id'] == 'financial-ui-patterns')['state'], 'installed')

    def test_check_cache_offline_unreachable_and_delegation(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            state = home / 'state'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            cmd = lambda kind: '"%s" "%s" %s' % (sys.executable, fake, kind)
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(state),
                       RTB_UI_DESIGN_GIT_CMD=cmd('git'), RTB_UI_DESIGN_AUDIT_CMD=cmd('audit'), FAKE_CALLS=str(state / 'calls'))
            lock = home / '.agents/.skill-lock.json'
            lock.parent.mkdir()
            for name in ('financial-ui-patterns', 'financial-ui-styles'):
                (home / '.agents/skills' / name).mkdir(parents=True)
            lock.write_text(json.dumps({'version': 3, 'skills': {'financial-ui-patterns': {'commit': 'abc123'}, 'financial-ui-styles': {'commit': 'old'}}}), encoding='utf-8')
            def check(*args):
                result = subprocess.run([sys.executable, str(CLI), 'check', '--json', *args], env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                return {d['id']: d for d in json.loads(result.stdout)['dependencies']}
            first = check()
            self.assertEqual(first['financial-ui-patterns']['update_status'], 'up-to-date')
            self.assertEqual(first['financial-ui-styles']['update_status'], 'outdated')
            self.assertEqual(first['playwright']['update_status'], 'update_available')
            self.assertEqual(sum(line.startswith('git ') for line in (state / 'calls').read_text().splitlines()), 3)
            check()
            self.assertEqual(sum(line.startswith('git ') for line in (state / 'calls').read_text().splitlines()), 3)
            offline = check('--offline')
            self.assertEqual(offline['financial-ui-patterns']['reason'], 'offline')
            self.assertEqual(offline['financial-ui-patterns']['update_status'], 'up-to-date')
            env['FAKE_FAILURE'] = '1'
            failed = check('--max-age', '0')
            self.assertEqual(failed['financial-ui-patterns']['reason'], 'unreachable')
            self.assertEqual(failed['financial-ui-patterns']['update_status'], 'up-to-date')
            env['FAKE_AUDIT_FAIL'] = '1'
            self.assertEqual(check('--offline')['playwright']['update_status'], 'audit CLI failed: exit 7')
            env['RTB_UI_DESIGN_AUDIT_CMD'] = ''
            self.assertEqual(check('--offline')['playwright']['update_status'], 'delegated: rtb-financial-ui-audit not available')
            self.assertFalse(any(p.is_file() for p in home.rglob('*') if state not in p.parents and p != lock))

    def test_check_delegates_once(self):
        with tempfile.TemporaryDirectory() as home:
            fake = ROOT / 'tests/fixtures/fake_command.py'
            calls = Path(home) / 'calls'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(Path(home) / 'state'),
                       RTB_UI_DESIGN_AUDIT_CMD='"%s" "%s" audit' % (sys.executable, fake), FAKE_CALLS=str(calls))
            def check(*ids):
                result = subprocess.run([sys.executable, str(CLI), 'check', '--offline', '--json', *ids], env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                return {d['id']: d for d in json.loads(result.stdout)['dependencies']}
            self.assertEqual(check()['playwright']['update_status'], 'update_available')
            self.assertEqual(len(calls.read_text().splitlines()), 1)

    def test_shared_update_delegates_real_audit_status(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            fake = ROOT / 'tests/fixtures/fake_command.py'
            calls = home / 'calls'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(home), RTB_UI_DESIGN_HOME=str(home / 'state'),
                       RTB_UI_DESIGN_AUDIT_CMD='"%s" "%s" audit' % (sys.executable, fake), FAKE_CALLS=str(calls))
            result = subprocess.run([sys.executable, str(CLI), 'update', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            self.assertTrue(any(action['id'] == 'audit' for action in json.loads(result.stdout)['actions']))
            self.assertTrue(any(line.startswith('audit update ') for line in calls.read_text().splitlines()))

    def test_folder_hash_includes_cache_types_modes_and_unambiguous_frames(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            one, two = root / 'one', root / 'two'
            one.mkdir(); two.mkdir()
            (one / 'a').write_bytes(b'x\0b\0y')
            (two / 'a').write_bytes(b'x')
            (two / 'b').write_bytes(b'y')
            self.assertNotEqual(core.folder_hash(one), core.folder_hash(two))
            before = core.folder_hash(one)
            (one / '__pycache__').mkdir()
            (one / '__pycache__/x.pyc').write_bytes(b'code')
            self.assertNotEqual(before, core.folder_hash(one))
            before = core.folder_hash(two)
            (two / 'empty').mkdir()
            self.assertNotEqual(before, core.folder_hash(two))
            if os.name != 'nt':
                before = core.folder_hash(two)
                (two / 'a').chmod(0o755)
                self.assertNotEqual(before, core.folder_hash(two))

    def test_discover_unicode_and_validation_boundaries(self):
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'calls'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(Path(home) / 'state'),
                       RTB_UI_DESIGN_SKILLS_CMD='"%s" "%s" skills' % (sys.executable, fake), FAKE_CALLS=str(marker))
            for query in ('visualización', 'análisis de riesgo', 'a' * 80, 'financial'):
                with self.subTest(query=query):
                    result = subprocess.run([sys.executable, str(CLI), 'discover', query, '--json'], env=env, capture_output=True, text=True, encoding='utf-8')
                    self.assertEqual((result.returncode, result.stderr), (0, ''))
                    self.assertEqual(len(json.loads(result.stdout)['candidates']), 2)
                    self.assertEqual(marker.read_text(encoding='utf-8').splitlines()[-1], 'skills find ' + query)
            before = marker.read_bytes()
            for query in ('-option', 'a' * 81, *(f'x{c}y' for c in '&|<>^%!"()\n')):
                with self.subTest(query=query):
                    result = subprocess.run([sys.executable, str(CLI), 'discover', '--json', '--', query], env=env, capture_output=True, text=True, encoding='utf-8')
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, '')
                    self.assertEqual(result.stderr, 'invalid discover query\n')
                    self.assertEqual(marker.read_bytes(), before)

    def test_discover_rejects_shell_metacharacters(self):
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'calls'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home,
                       RTB_UI_DESIGN_SKILLS_CMD='"%s" "%s" skills' % (sys.executable, fake), FAKE_CALLS=str(marker))
            result = subprocess.run([sys.executable, str(CLI), 'discover', 'x"&echo INJECTED&"', '--json'], env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(marker.exists())

    def test_timeout_terminates_grandchild_writer(self):
        import time
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'marker'
            writer = Path(home) / 'writer.py'
            writer.write_text('import sys,time\nfrom pathlib import Path\np=Path(sys.argv[1])\nwhile True:\n with p.open("a") as f: f.write("x")\n time.sleep(.05)\n', encoding='utf-8')
            launcher = Path(home) / 'launcher.py'
            launcher.write_text('import subprocess,sys,time\nsubprocess.Popen([sys.executable,sys.argv[1],sys.argv[2]])\ntime.sleep(30)\n', encoding='utf-8')
            self.assertIsNone(core.run([sys.executable, str(launcher), str(writer), str(marker)], timeout=1.5))
            self.assertTrue(marker.exists())
            size = marker.stat().st_size
            time.sleep(.6)
            self.assertEqual(marker.stat().st_size, size)

    def test_timeout_kills_writer_after_launcher_exits(self):
        import time
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'marker'
            writer = Path(home) / 'writer.py'
            writer.write_text('import sys,time\nfrom pathlib import Path\np=Path(sys.argv[1])\nend=time.monotonic()+4\nwhile time.monotonic()<end:\n with p.open("a") as f: f.write("x")\n time.sleep(.05)\n', encoding='utf-8')
            launcher = Path(home) / 'launcher.py'
            launcher.write_text('import subprocess,sys\nsubprocess.Popen([sys.executable,sys.argv[1],sys.argv[2]])\n', encoding='utf-8')
            start = time.monotonic()
            self.assertIsNone(core.run([sys.executable, str(launcher), str(writer), str(marker)], timeout=1))
            self.assertLess(time.monotonic() - start, 3, 'timeout did not terminate descendant')
            size = marker.stat().st_size
            time.sleep(.3)
            self.assertEqual(marker.stat().st_size, size)

    def test_batch_metacharacters_rejected_before_execution(self):
        sys.path.insert(0, str(CLI.parent))
        from rtb_design import core
        with mock.patch.object(core.shutil, 'which', return_value='fake.cmd'):
            with mock.patch.object(core.subprocess, 'Popen') as popen:
                with self.assertRaisesRegex(ValueError, 'unsafe argument'):
                    core.run(['fake', 'x"&echo INJECTED&"'])
                popen.assert_not_called()

    def test_overridden_home_reaches_subprocess(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home)
            script = 'import sys; sys.path.insert(0,sys.argv[1]); from rtb_design.core import run; r=run([sys.executable,"-c","import os;print(os.environ[\'HOME\']);print(os.environ[\'USERPROFILE\'])"]); print(r.stdout, end="")'
            result = subprocess.run([sys.executable, '-c', script, str(CLI.parent)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [home, home])

    def test_corrupt_state_blocks_mutations(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / 'state'
            state.mkdir()
            path = state / 'state.json'
            path.write_text('{broken', encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(state), RTB_UI_DESIGN_AUDIT_CMD='')
            for operation in ('install', 'update', 'rollback'):
                result = subprocess.run([sys.executable, str(CLI), operation, '--offline'], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('state file corrupt', result.stderr)
                self.assertEqual(path.read_text(encoding='utf-8'), '{broken')

    def test_discover(self):
        with tempfile.TemporaryDirectory() as home:
            state = Path(home) / 'state'
            fake = ROOT / 'tests/fixtures/fake_command.py'
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(state),
                       RTB_UI_DESIGN_SKILLS_CMD='"%s" "%s" skills' % (sys.executable, fake), FAKE_CALLS=str(state / 'calls'))
            def discover(*args):
                result = subprocess.run([sys.executable, str(CLI), 'discover', 'financial', '--json', *args], env=env, capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                return json.loads(result.stdout)
            candidates = discover()['candidates']
            self.assertEqual(len(candidates), 2)
            self.assertTrue(candidates[0]['already_known'])
            self.assertEqual(candidates[1]['installs'], 1234)
            before = (state / 'calls').read_text()
            self.assertEqual(discover('--offline')['reason'], 'offline')
            self.assertEqual(before, (state / 'calls').read_text())

    def test_mcp_configuration_presence(self):
        with tempfile.TemporaryDirectory() as home:
            config = Path(home) / '.gentle-shell/agent/mcp.json'
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({'mcpServers': {'playwright': {'command': 'example'}}}), encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home, RTB_UI_DESIGN_HOME=str(Path(home) / 'state'))
            result = subprocess.run([sys.executable, str(CLI), 'status', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            deps = {d['id']: d for d in json.loads(result.stdout)['dependencies']}
            self.assertEqual(deps['playwright']['configuration'], 'configured')
            self.assertEqual(deps['playwright']['state'], 'configured')
            self.assertEqual(deps['chrome-devtools-mcp']['state'], 'not-configured')
            self.assertEqual(deps['chrome-devtools-mcp']['configuration'], 'not-configured')
            self.assertEqual(deps['axe-core']['state'], 'per-project (no --project)')

    def test_doctor_offline_does_not_probe_skills(self):
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'called'
            fake = Path(home) / 'fake.py'
            fake.write_text("from pathlib import Path\nPath(%r).write_text('called')\n" % str(marker), encoding='utf-8')
            env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=home,
                       RTB_UI_DESIGN_HOME=str(Path(home) / 'state'),
                       RTB_UI_DESIGN_SKILLS_CMD='"%s" "%s"' % (sys.executable, fake))
            result = subprocess.run([sys.executable, str(CLI), 'doctor', '--offline', '--json'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(marker.exists())
            self.assertIsNone(json.loads(result.stdout)['skills_cli_reachable'])


if __name__ == '__main__':
    unittest.main()
