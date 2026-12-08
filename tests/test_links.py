import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import reviewed_update
import test_staging

A, B, CLI = test_staging.A, test_staging.B, test_staging.CLI


class SkillsLockWriteTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest

    def test_foreign_entry_added_after_read_is_merged(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        path = self.home / '.agents/.skill-lock.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        initial = {'version': 3, 'skills': {'base': {'old': True}, 'other': {'keep': 1}},
                   'dismissed': {'keep': True}, 'extra': 'keep'}
        path.write_text(json.dumps(initial), encoding='utf-8')
        read_lock = backup.read_lock
        calls = []

        def concurrent_read():
            data = read_lock()
            calls.append(1)
            if len(calls) == 1:
                foreign = dict(data, skills=dict(data['skills'], foreign={'added': True}))
                path.write_text(json.dumps(foreign), encoding='utf-8')
            return data

        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(backup, 'read_lock', side_effect=concurrent_read):
            backup.write_lock_entry('base', {'new': True})
        expected = dict(initial, skills={'base': {'new': True}, 'other': {'keep': 1}, 'foreign': {'added': True}})
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), expected)
        self.assertEqual(len(calls), 2)

    def test_unchanged_entry_does_not_rewrite_lock(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        path = self.home / '.agents/.skill-lock.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        original = b'{ "version": 3, "skills": {"base": {"keep": 1}}, "dismissed": {} }\n'
        path.write_bytes(original)
        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(core, 'atomic_write', wraps=core.atomic_write) as write:
            backup.write_lock_entry('base', {'keep': 1})
            backup.write_lock_entry('missing', None)
            backup.write_lock_entry('base', None, defaults_only=True)
        write.assert_not_called()
        self.assertEqual(path.read_bytes(), original)


class FailedInstallStagingRaceTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def check_staging_race(self, kind):
        self.manifest['agent_discovery']['codex'].append('~/.codex/skills')
        self.write_manifest()
        self.env.update(FAKE_ADD_FAIL='1', **{'FAKE_RACE_' + kind: '1'})
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (1, ''), result.stdout)
        self.assertIn('failed: install destination already exists', result.stdout)
        foreign = self.home / '.codex/skills/base'
        if kind == 'DEST':
            self.assertEqual((foreign / 'foreign').read_text(), 'other installer')
        else:
            self.assertTrue(foreign.is_junction() if os.name == 'nt' else foreign.is_symlink())
            target = foreign.resolve()
            self.assertEqual(target.name, 'base')
            self.assertTrue(os.path.samefile(target.parent, self.home / '.agents/skills'))
        self.assertFalse((self.home / '.agents/skills/base').exists())
        self.assertFalse((self.home / 'state/state.json').exists())
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), 0)

    def test_failed_install_preserves_directory_created_during_staging(self):
        self.check_staging_race('DEST')

    def test_failed_install_preserves_junction_created_during_staging(self):
        self.check_staging_race('LINK')


class RedirectedAncestorTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def redirect(self, link, target):
        try:
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(target), str(link))
            else:
                link.symlink_to(target, target_is_directory=True)
        except OSError as error:
            self.skipTest('directory link unavailable: ' + str(error))

    def legacy_backup(self, backup, core):
        paths = [self.home / '.agents/skills/base', self.home / '.codex/skills/base']
        for path in paths:
            path.mkdir(parents=True)
            (path / 'content').write_text('backup')
        record = {'paths': [str(path) for path in paths]}
        manifest = {'agent_discovery': {'agents': ['~/.agents/skills'], 'codex': ['~/.codex/skills']}}
        stamp = backup.create('base', record)
        meta_path = core.STATE / 'backups/base' / stamp / 'meta.json'
        meta = json.loads(meta_path.read_text())
        for item in meta['copies']:
            item.pop('discovery_root')
        meta_path.write_text(json.dumps(meta))
        return paths, record, manifest, stamp

    def test_restore_legacy_backup_without_discovery_root(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(core, 'STATE', self.home / 'state'):
            paths, record, manifest, stamp = self.legacy_backup(backup, core)
            for path in paths:
                (path / 'content').write_text('updated')
            backup.restore('base', stamp, manifest, 'base', record['paths'])
            self.assertEqual([(path / 'content').read_text() for path in paths], ['backup', 'backup'])

    def test_restore_legacy_backup_rejects_either_redirected_root_before_mutation(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(core, 'STATE', self.home / 'state'):
            paths, record, manifest, stamp = self.legacy_backup(backup, core)
            for index, path in enumerate(paths):
                with self.subTest(root=index):
                    ancestor = path.parent.parent
                    original = self.home / ('original-' + str(index))
                    outside = self.home / ('outside-' + str(index))
                    (outside / 'skills/base').mkdir(parents=True)
                    sentinel = outside / 'skills/base/sentinel'
                    sentinel.write_text('foreign')
                    ancestor.rename(original)
                    self.redirect(ancestor, outside)
                    with mock.patch.object(backup.shutil, 'copytree', wraps=backup.shutil.copytree) as copy:
                        with self.assertRaisesRegex(ValueError, 'invalid backup destination'):
                            backup.restore('base', stamp, manifest, 'base', record['paths'])
                        copy.assert_not_called()
                    self.assertEqual(sentinel.read_text(), 'foreign')
                    self.assertEqual((paths[1 - index] / 'content').read_text(), 'backup')
                    backup.remove(ancestor)
                    original.rename(ancestor)

    def check_parent_segment_restore(self, redirected):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        step = self.home / 'step'
        step.mkdir()
        path = self.home / 'step/../skills/base'
        path.mkdir(parents=True)
        content = path / 'content'
        content.write_text('backup')
        record = {'paths': [str(path)]}
        manifest = {'agent_discovery': {'test': [str(self.home / 'skills')]}}
        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(core, 'STATE', self.home / 'state'):
            stamp = backup.create('base', record)
            content.write_text('updated')
            if redirected:
                step.rename(self.home / 'original-step')
                target = self.home / 'target'
                target.mkdir()
                self.redirect(step, target)
                with mock.patch.object(backup.shutil, 'copytree', wraps=backup.shutil.copytree) as copy:
                    with self.assertRaisesRegex(ValueError, '^invalid backup destination$'):
                        backup.restore('base', stamp, manifest, 'base', record['paths'])
                    copy.assert_not_called()
                self.assertEqual(content.read_text(), 'updated')
                self.assertTrue(backup.is_link(step))
            else:
                self.assertEqual(backup.restore('base', stamp, manifest, 'base', record['paths']), record)
                self.assertEqual(content.read_text(), 'backup')

    def test_restore_parent_segment_plain_directories(self):
        self.check_parent_segment_restore(False)

    def test_restore_parent_segment_redirect_rejected(self):
        self.check_parent_segment_restore(True)

    def test_install_rejects_redirected_ancestor(self):
        outside = self.home / 'outside'
        (outside / 'skills').mkdir(parents=True)
        self.redirect(self.home / '.agents', outside)
        result = self.install()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertFalse((outside / 'skills/base').exists())
        self.assertFalse(any(c[:2] == ['skills', 'add'] for c in self.calls()))

    def test_restore_rejects_redirected_ancestor(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        self.assertEqual(self.install().returncode, 0)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        outside = self.home / 'outside'
        (outside / 'skills/base').mkdir(parents=True)
        sentinel = outside / 'skills/base/sentinel'
        sentinel.write_text('foreign')
        with mock.patch.object(core, 'HOME', self.home), mock.patch.object(core, 'STATE', self.home / 'state'):
            stamp = backup.create('base', record)
            (self.home / '.agents').rename(self.home / 'original-agents')
            self.redirect(self.home / '.agents', outside)
            with self.assertRaises(ValueError):
                backup.restore('base', stamp, self.manifest, 'base', record['paths'])
        self.assertEqual(sentinel.read_text(), 'foreign')


class JunctionRootTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def test_install_refuses_junction_discovery_root(self):
        try:
            import _winapi
            create = _winapi.CreateJunction
        except (ImportError, AttributeError):
            self.skipTest('NTFS junctions unavailable')
        outside = self.home / 'outside'
        outside.mkdir()
        sentinel = outside / 'sentinel'
        sentinel.write_bytes(b'unchanged')
        root = self.home / '.agents/skills'
        root.parent.mkdir()
        try:
            create(str(outside), str(root))
        except OSError as error:
            self.skipTest('NTFS junction unavailable: ' + str(error))
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (1, ''), result.stdout)
        self.assertEqual(sentinel.read_bytes(), b'unchanged')
        self.assertFalse((outside / 'base').exists())
        self.assertFalse((self.home / 'state/state.json').exists())
        self.assertFalse(any(c[:2] == ['skills', 'add'] for c in self.calls()))


class InstalledJunctionTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def test_external_installed_junction_rejected_by_install(self):
        if os.name != 'nt':
            self.skipTest('NTFS junctions unavailable')
        test_staging.StagedInstallTests.test_install_rejects_external_link_target(self)

    def setUp_junction_install(self):
        if os.name != 'nt':
            self.skipTest('NTFS junctions unavailable')
        (self.home / '.codex').rmdir()
        (self.home / '.claude').mkdir()
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        link = self.home / '.claude/skills/base'
        self.assertTrue(link.is_junction())
        return link

    def redirect(self, link):
        import _winapi
        outside = self.home / 'outside'
        outside.mkdir()
        (outside / 'SKILL.md').write_bytes((link / 'SKILL.md').read_bytes())
        os.rmdir(link)
        _winapi.CreateJunction(str(outside), str(link))
        self.assertEqual(Path(os.path.realpath(link)), Path(os.path.realpath(outside)))
        return outside

    def test_external_installed_junction_rejected_by_update(self):
        link = self.setUp_junction_install()
        outside = self.redirect(link)
        state = self.home / 'state/state.json'
        before = state.read_bytes()
        adds = len(self.calls())
        self.env['FAKE_HEAD'] = B
        result = subprocess.run([sys.executable, str(CLI), 'update', 'base', '--max-age', '0'],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (1, ''), result.stdout)
        self.assertIn('linked skill target', result.stdout)
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual((outside / 'SKILL.md').read_bytes(), (link / 'SKILL.md').read_bytes())
        self.assertFalse(any(c[:2] == ['skills', 'add'] for c in self.calls()[adds:]))
        self.assertFalse((self.home / 'state/backups/base').exists())

    def test_external_installed_junction_rejected_by_rollback(self):
        link = self.setUp_junction_install()
        self.env['FAKE_HEAD'] = B
        result = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        stamp = next((self.home / 'state/backups/base').iterdir()).name
        outside = self.redirect(link)
        original = (outside / 'SKILL.md').read_bytes()
        state = self.home / 'state/state.json'
        before = state.read_bytes()
        result = subprocess.run([sys.executable, str(CLI), 'rollback', 'base', '--to', stamp],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (1, ''), result.stderr)
        self.assertIn('linked skill target', result.stderr)
        self.assertEqual(state.read_bytes(), before)
        self.assertTrue(link.is_junction())
        self.assertEqual(Path(os.path.realpath(link)), Path(os.path.realpath(outside)))
        self.assertEqual((outside / 'SKILL.md').read_bytes(), original)


class NestedLinkTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def test_backup_rejects_nested_links_and_hash_does_not_read_target(self):
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core, hashing
        self.assertEqual(self.install().returncode, 0)
        skill = self.home / '.agents/skills/base'
        outside = self.home / 'outside'
        outside.mkdir()
        sentinel = outside / 'secret'
        sentinel.write_bytes(b'outside bytes')
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        kinds = ['junction', 'symlink'] if os.name == 'nt' else ['symlink']
        created = []
        for kind in kinds:
            with self.subTest(kind=kind):
                link = skill / ('nested-' + kind)
                try:
                    if kind == 'junction':
                        import _winapi
                        _winapi.CreateJunction(str(outside), str(link))
                    else:
                        link.symlink_to(outside, target_is_directory=True)
                except (OSError, AttributeError) as error:
                    continue
                created.append(kind)
                self.addCleanup(backup.remove, link)
                with mock.patch.object(core, 'STATE', self.home / 'state'):
                    with self.assertRaisesRegex(ValueError, 'nested skill link'):
                        backup.create('base', record)
                original = hashing.folder_hash(skill)
                sentinel.write_bytes(b'changed outside')
                self.assertEqual(hashing.folder_hash(skill), original)
                sentinel.write_bytes(b'outside bytes')
                self.assertEqual(sentinel.read_bytes(), b'outside bytes')
                backup.remove(link)
        if not created:
            self.skipTest('no nested links can be created')

    def test_junction_created_after_restore_validation_is_not_copied(self):
        if os.name != 'nt':
            self.skipTest('NTFS junctions unavailable')
        import _winapi
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        self.assertEqual(self.install().returncode, 0)
        skill = self.home / '.agents/skills/base'
        outside = self.home / 'outside'
        outside.mkdir()
        sentinel = outside / 'secret'
        sentinel.write_bytes(b'outside bytes')
        probe = self.home / 'probe'
        try:
            _winapi.CreateJunction(str(outside), str(probe))
        except OSError as error:
            self.skipTest('NTFS junction unavailable: ' + str(error))
        backup.remove(probe)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        original_bytes = (skill / 'SKILL.md').read_bytes()
        with mock.patch.object(core, 'STATE', self.home / 'state'), mock.patch.object(core, 'HOME', self.home):
            stamp = backup.create('base', record)
            source = self.home / 'state/backups/base' / stamp / '0'
            original = backup.shutil.copytree
            def race(src, dst, *args, **kwargs):
                if Path(src) == source:
                    _winapi.CreateJunction(str(outside), str(source / 'late'))
                return original(src, dst, *args, **kwargs)
            with mock.patch.object(backup.shutil, 'copytree', side_effect=race):
                with self.assertRaisesRegex(ValueError, 'nested skill link'):
                    backup.restore('base', stamp, self.manifest, 'base', record['paths'])
        self.assertEqual(sentinel.read_bytes(), b'outside bytes')
        self.assertEqual((skill / 'SKILL.md').read_bytes(), original_bytes)
        self.assertFalse((skill / 'late').exists())

    def test_junction_created_after_validation_is_not_copied(self):
        if os.name != 'nt':
            self.skipTest('NTFS junctions unavailable')
        import _winapi
        from unittest import mock
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design import backup, core
        self.assertEqual(self.install().returncode, 0)
        skill = self.home / '.agents/skills/base'
        outside = self.home / 'outside'
        outside.mkdir()
        (outside / 'secret').write_bytes(b'outside bytes')
        probe = self.home / 'probe'
        try:
            _winapi.CreateJunction(str(outside), str(probe))
        except OSError as error:
            self.skipTest('NTFS junction unavailable: ' + str(error))
        backup.remove(probe)
        record = json.loads((self.home / 'state/state.json').read_text())['deps']['base']
        original = backup.shutil.copytree
        def race(source, destination, *args, **kwargs):
            if Path(source) == skill:
                _winapi.CreateJunction(str(outside), str(skill / 'late'))
            return original(source, destination, *args, **kwargs)
        with mock.patch.object(core, 'STATE', self.home / 'state'), \
             mock.patch.object(backup.shutil, 'copytree', side_effect=race):
            with self.assertRaisesRegex(ValueError, 'nested skill link'):
                backup.create('base', record)
        self.assertEqual((outside / 'secret').read_bytes(), b'outside bytes')
        self.assertFalse(any((self.home / 'state/backups/base').glob('*/0/late/secret')))


class HashCompatibilityTests(unittest.TestCase):
    setUp = test_staging.StagedInstallTests.setUp
    write_manifest = test_staging.StagedInstallTests.write_manifest
    install = test_staging.StagedInstallTests.install
    calls = test_staging.StagedInstallTests.calls

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], env=self.env,
                              capture_output=True, text=True)

    def check_tree_tampering(self, prepare, tamper, expected_error):
        sys.path.insert(0, str(CLI.parent))
        self.addCleanup(sys.path.remove, str(CLI.parent))
        from rtb_design.hashing import folder_hash

        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        skill = self.home / '.agents/skills/base'
        prepare(skill)
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        baseline = folder_hash(skill)
        self.assertTrue(baseline.startswith('v2:'))
        data['deps']['base']['installed_hash'] = baseline
        state.write_text(json.dumps(data))
        original = self.home / 'original'
        shutil.copytree(skill, original, symlinks=True)
        tamper(skill)
        self.assertNotEqual(folder_hash(skill), baseline)
        changed = folder_hash(skill)
        before = state.read_bytes()
        adds = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        self.env['FAKE_HEAD'] = B
        rejected = self.run_cli('update', 'base', '--max-age', '0')
        self.assertEqual((rejected.returncode, rejected.stderr), (1, ''), rejected.stdout)
        self.assertIn(expected_error, rejected.stdout)
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(folder_hash(skill), changed)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), adds)
        shutil.rmtree(skill)
        shutil.copytree(original, skill, symlinks=True)
        updated = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(updated.returncode, 0, (updated.stdout, updated.stderr))
        meta_path = next((self.home / 'state/backups/base').glob('*/meta.json'))
        meta = json.loads(meta_path.read_text())
        copy = meta_path.parent / meta['copies'][0]['key']
        self.assertEqual(folder_hash(copy), baseline)
        tamper(copy)
        self.assertEqual(folder_hash(copy), changed)
        before = state.read_bytes()
        current = folder_hash(skill)
        adds = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        rollback = self.run_cli('rollback', 'base', '--to', meta_path.parent.name)
        self.assertEqual((rollback.returncode, rollback.stdout), (1, ''))
        error = 'nested backup link; manual action required' if 'nested skill link' in expected_error else 'backup copy hash mismatch'
        self.assertEqual(rollback.stderr, 'rollback failed: ' + error + '\n')
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(folder_hash(skill), current)
        self.assertEqual(folder_hash(copy), changed)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), adds)

    def test_executable_bit_change_rejected_by_update_and_rollback(self):
        if os.name == 'nt':
            self.skipTest('Windows chmod does not support executable-bit changes')
        def prepare(root):
            (root / 'asset').write_bytes(b'payload')
            (root / 'asset').chmod(0o644)
        def tamper(root):
            (root / 'asset').chmod(0o755)
        self.check_tree_tampering(prepare, tamper, 'locally modified')

    def test_file_replaced_by_directory_rejected_by_update_and_rollback(self):
        def prepare(root):
            (root / 'asset').write_bytes(b'payload')
        def tamper(root):
            (root / 'asset').unlink()
            (root / 'asset').mkdir()
        self.check_tree_tampering(prepare, tamper, 'locally modified')

    def test_file_replaced_by_link_rejected_by_update_and_rollback(self):
        probe = self.home / 'link-probe'
        target = self.home / 'target'
        target.write_bytes(b'payload')
        try:
            probe.symlink_to(target)
        except OSError:
            self.skipTest('file symlink unavailable')
        probe.unlink()
        def prepare(root):
            (root / 'asset').write_bytes(b'payload')
        def tamper(root):
            (root / 'asset').unlink()
            (root / 'asset').symlink_to(target)
        self.check_tree_tampering(prepare, tamper, 'nested skill link')

    def test_length_framing_rejects_ambiguous_file_sets(self):
        # Legacy path-NUL-content concatenation yields a\0Xb\0Y for both sets.
        def prepare(root):
            (root / 'a').write_bytes(b'Xb\0Y')
        def tamper(root):
            (root / 'a').write_bytes(b'X')
            (root / 'b').write_bytes(b'Y')
        self.check_tree_tampering(prepare, tamper, 'locally modified')

    def test_legacy_and_mixed_backup_hashes_reject_hidden_content(self):
        result = self.install()
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        state = self.home / 'state/state.json'
        data = json.loads(state.read_text())
        skill = self.home / '.agents/skills/base'
        second = self.home / 'other/base'
        second.parent.mkdir()
        shutil.copytree(skill, second)
        self.manifest['agent_discovery']['other'] = [str(second.parent)]
        self.write_manifest()
        data['deps']['base']['paths'].append(str(second))
        data['deps']['base']['installed_hash'] = 'a' * 64
        state.write_text(json.dumps(data))
        status = self.run_cli('status', '--json')
        self.assertEqual((status.returncode, status.stderr), (0, ''))
        self.assertIn('unknown-baseline', status.stdout)
        hidden = skill / '__pycache__'
        hidden.mkdir()
        (hidden / 'extra.pyc').write_bytes(b'extra')
        self.env['FAKE_HEAD'] = B
        before = state.read_bytes()
        adds = len([c for c in self.calls() if c[:2] == ['skills', 'add']])
        rejected = self.run_cli('update', 'base', '--max-age', '0', '--force')
        self.assertEqual((rejected.returncode, rejected.stderr), (1, ''), rejected.stdout)
        self.assertIn('legacy baseline verification', rejected.stdout)
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual(len([c for c in self.calls() if c[:2] == ['skills', 'add']]), adds)
        (hidden / 'extra.pyc').unlink()
        hidden.rmdir()
        # Return to the recorded single-agent topology for a real backup.
        data['deps']['base']['paths'].remove(str(second))
        state.write_text(json.dumps(data))
        updated = reviewed_update(self, self.home, self.env, B, '--max-age', '0')
        self.assertEqual(updated.returncode, 0, (updated.stdout, updated.stderr))
        meta_path = next((self.home / 'state/backups/base').glob('*/meta.json'))
        meta = json.loads(meta_path.read_text())
        original = meta['copies'][0]
        shutil.copytree(meta_path.parent / original['key'], meta_path.parent / '1')
        other = dict(original, path=str(second), discovery_root=str(second.parent), key='1')
        meta['copies'].append(other)
        meta['record']['paths'].append(str(second))
        original['hash'] = 'a' * 64
        data = json.loads(state.read_text())
        data['deps']['base']['paths'].append(str(second))
        state.write_text(json.dumps(data))
        (meta_path.parent / '1' / '__pycache__').mkdir()
        (meta_path.parent / '1' / '__pycache__' / 'extra.pyc').write_bytes(b'extra')
        meta_path.write_text(json.dumps(meta))
        before = state.read_bytes()
        current = (skill / 'SKILL.md').read_bytes()
        rollback = self.run_cli('rollback', 'base', '--to', meta_path.parent.name)
        self.assertEqual((rollback.returncode, rollback.stdout), (1, ''))
        self.assertEqual(rollback.stderr, 'rollback failed: legacy backup does not match installed revision\n')
        self.assertEqual(state.read_bytes(), before)
        self.assertEqual((skill / 'SKILL.md').read_bytes(), current)
        self.assertEqual((second / 'SKILL.md').read_text(), '---\nname: base\n---\n' + A)
