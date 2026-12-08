import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'rtb-financial-ui-design' / 'scripts' / 'install_skill.py'
SKILL = SCRIPT.parent.parent


class InstallSkillTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = dict(os.environ, RTB_UI_DESIGN_USER_HOME=str(self.home), PYTHONDONTWRITEBYTECODE='1')
        self.links = [self.home / root / 'skills' / SKILL.name for root in ('.agents', '.claude')]
        self.bin = self.home / 'custom bin'

    def run_install(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), '--bin-dir', str(self.bin), *args], env=self.env, text=True, capture_output=True)

    def test_create_idempotent_uninstall(self):
        for _ in range(2):
            result = self.run_install()
            self.assertEqual(result.returncode, 0, result.stderr)
            for link in self.links:
                self.assertEqual(link.resolve(), SKILL.resolve())
            self.assertTrue((self.bin / 'rtb-design-deps').is_file())
            if os.name == 'nt':
                self.assertTrue((self.bin / 'rtb-design-deps.cmd').is_file())
        for _ in range(2):
            result = self.run_install('--uninstall')
            self.assertEqual(result.returncode, 0, result.stderr)
            for link in self.links:
                self.assertFalse(link.exists())
            self.assertFalse((self.bin / 'rtb-design-deps').exists())

    def test_dry_run_does_not_create(self):
        result = self.run_install('--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.bin.exists())
        self.assertFalse(self.links[0].parent.exists())

    def test_refuse_real_directory(self):
        self.links[1].mkdir(parents=True)
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.links[1].is_dir())
        self.assertFalse(self.links[0].exists())
        self.assertFalse(self.bin.exists())

    def test_refuse_foreign_link_and_uninstall(self):
        foreign = self.home / 'foreign'
        foreign.mkdir()
        self.links[1].parent.mkdir(parents=True)
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(foreign), str(self.links[1]))
        else:
            self.links[1].symlink_to(foreign, target_is_directory=True)
        for args in ((), ('--uninstall',)):
            result = self.run_install(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.links[1].resolve(), foreign.resolve())
            self.assertFalse(self.links[0].exists())

    def test_refuse_foreign_shim(self):
        self.bin.mkdir()
        shim = self.bin / 'rtb-design-deps'
        shim.write_text('foreign', encoding='utf-8')
        for args in ((), ('--uninstall',)):
            result = self.run_install(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(shim.read_text(encoding='utf-8'), 'foreign')
            self.assertFalse(self.links[0].exists())
