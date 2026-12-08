import re
import subprocess
import sys
import unittest
from urllib.parse import unquote, urlsplit
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'rtb-financial-ui-design'


class SkillStructureTests(unittest.TestCase):
    def test_frontmatter(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        match = re.match(r'^---\n(.*?)\n---\n', text, re.S)
        self.assertIsNotNone(match)
        fields = dict(re.findall(r'^(name|description):\s*(.+)$', match.group(1), re.M))
        self.assertEqual(fields.get('name'), SKILL.name)
        description = fields.get('description', '').strip('"\'')
        self.assertTrue(description)
        self.assertLessEqual(len(description), 1024)

    def test_references_exist(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        links = re.findall(r'\]\((references/[^)#]+)', text)
        self.assertTrue(links)
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((SKILL / link).is_file())

    def test_all_references_are_linked(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        links = set(re.findall(r'\]\((references/[^)#]+)', text))
        self.assertEqual({p.relative_to(SKILL).as_posix() for p in (SKILL / 'references').glob('*.md')} - links, set())

    def test_readme_relative_links_resolve(self):
        text = (SKILL / 'README.md').read_text(encoding='utf-8')
        for link in re.findall(r'\]\(([^)]+)\)', text):
            target = urlsplit(link)
            if not target.scheme and not target.netloc and target.path:
                with self.subTest(link=link):
                    self.assertTrue((SKILL / unquote(target.path)).exists())

    def test_description_has_bilingual_triggers_and_audit(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        description = re.search(r'^description:\s*(.+)$', text, re.M).group(1).lower()
        for trigger in ('rtb-financial-ui-audit', 'design', 'diseño'):
            self.assertIn(trigger, description)

    def test_documented_cli_names_exist_in_help(self):
        cli = SKILL / 'scripts/rtb_design_deps.py'
        def help_for(*args):
            result = subprocess.run([sys.executable, str(cli), *args, '--help'], capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            return result.stdout
        main_help = help_for()
        match = re.search(r'\{([^}]+)\}', main_help)
        self.assertIsNotNone(match)
        commands = set(match.group(1).split(','))
        flags = {command: set(re.findall(r'--[a-z][a-z-]+', help_for(command))) for command in commands}
        for path in (SKILL / 'SKILL.md', SKILL / 'references/maintenance.md'):
            text = path.read_text(encoding='utf-8')
            for command, arguments in re.findall(r'rtb-design-deps\s+([a-z][a-z-]*)([^`\n;]*)', text):
                with self.subTest(path=path, command=command, arguments=arguments):
                    self.assertIn(command, commands)
                    self.assertEqual(set(re.findall(r'--[a-z][a-z-]+', arguments)) - flags[command], set())

    def test_readonly_and_nonnative_fallback_are_explicit(self):
        skill = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        integration = (SKILL / 'references/gentle-design-integration.md').read_text(encoding='utf-8')
        self.assertIn('read-only tasks use `rtb-design-deps status --json`', skill)
        self.assertIn('Gentle contract paths are absent', integration)
        self.assertIn('ODD is inactive', integration)
        self.assertIn('do not invent a manifest or native handoff', integration)

    def test_docs_do_not_expose_internal_task_ids(self):
        for path in SKILL.rglob('*.md'):
            with self.subTest(path=path):
                self.assertNotRegex(path.read_text(encoding='utf-8'), r'\bT\d+\b')

    def test_proposal_discovery_and_critique_gates(self):
        skill = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        steps = skill.split('## Execution Steps', 1)[1].split('## Output Contract', 1)[0].lower()
        self.assertLess(steps.index('data-contract discovery'), steps.index('present three'))
        self.assertLess(steps.index('self-critique gate'), steps.index('present three'))

    def test_native_canvas_location_and_server_rule(self):
        integration = (SKILL / 'references/gentle-design-integration.md').read_text(encoding='utf-8').lower()
        self.assertIn('<session cwd>/design/<slug>/', integration)
        self.assertIn('worktrees are for implementation only', integration)
        self.assertIn('never start ad-hoc http servers when `gentle_design` is available', integration)

    def test_skill_is_compact_and_style_neutral(self):
        text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertLess(len(text.splitlines()), 250)
        self.assertNotRegex(text, r'#[0-9a-fA-F]{3,8}\b')
        self.assertNotRegex(text.lower(), r'font-family\s*:')

    def test_no_personal_absolute_paths(self):
        for path in SKILL.rglob('*'):
            if path.is_file() and path.suffix in {'.md', '.json', '.py', '.sh', '.cmd'}:
                with self.subTest(path=path):
                    text = path.read_text(encoding='utf-8')
                    self.assertNotRegex(text, r'(?i)C:\\Users\\|/home/[^/\s]+')


if __name__ == '__main__':
    unittest.main()
