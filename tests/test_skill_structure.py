import re
import unittest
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
