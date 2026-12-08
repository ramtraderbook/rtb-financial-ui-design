import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'design' / 'monte-carlo-results'


class MonteCarloDesignAcceptance(unittest.TestCase):
    def test_native_manifest_and_self_contained_boards(self):
        manifest = json.loads((ROOT / 'design.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['feature'], 'odd/tasks/rtb-financial-ui-design.md')
        self.assertEqual(len(manifest['artboards']), 3)
        self.assertEqual(len({board['file'] for board in manifest['artboards']}), 3)
        for board in manifest['artboards']:
            with self.subTest(board=board['file']):
                self.assertTrue(board['tradeoff'])
                self.assertEqual((board['width'], board['height']), (1440, 900))
                html = (ROOT / board['file']).read_text(encoding='utf-8')
                self.assertNotRegex(html, r'(?i)https?://|<script\s+[^>]*src=|<link\s+[^>]*href=')
                self.assertRegex(html, r'(?i)synthetic')
                self.assertIn('5 paths', html)
                self.assertIn('40%', html)
                self.assertIn('$80k', html)
                self.assertIn('$130k', html)
                self.assertIn('aria-', html)
                self.assertIn('<main', html)
                self.assertIn('viewport', html)

    def test_chart_grid_items_can_shrink(self):
        for board in ('02-distribution.html', '03-percentiles.html'):
            with self.subTest(board=board):
                html = (ROOT / board).read_text(encoding='utf-8')
                rules = re.findall(r'(?<![\w.-])\.chart\s*\{([^}]*)\}', html)
                self.assertTrue(any(re.search(r'(?:^|;)\s*min-width\s*:\s*0\s*(?:;|$)', rule)
                                    for rule in rules))

    def test_svg_text_fits_vertically_with_font_allowance(self):
        for board in ('02-distribution.html', '03-percentiles.html'):
            html = (ROOT / board).read_text(encoding='utf-8')
            for svg_markup in re.findall(r'<svg\b.*?</svg>', html, re.DOTALL):
                svg = ET.fromstring(svg_markup)
                _, top, _, height = map(float, svg.attrib['viewBox'].split())
                for label in svg.iter('text'):
                    with self.subTest(board=board, label=label.text):
                        baseline = float(label.attrib['y'])
                        # Axis text uses a 14px font; allow one em above and
                        # a conservative quarter-em below the baseline.
                        self.assertGreaterEqual(baseline - 14, top)
                        self.assertLessEqual(baseline + 3.5, top + height)

    def test_distribution_and_percentile_fixture(self):
        distribution = (ROOT / '02-distribution.html').read_text(encoding='utf-8')
        paths = (ROOT / '03-percentiles.html').read_text(encoding='utf-8')
        for value in ('$80k', '$90k', '$100k', '$110k', '$130k'):
            self.assertIn(value, distribution)
            self.assertIn(value, paths)
        self.assertIn('nearest rank', paths.lower())
        self.assertIn('not a confidence interval', paths.lower())


if __name__ == '__main__':
    unittest.main()
