import json
import math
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

    def test_fixture_values_and_distribution_geometry(self):
        data = json.loads((ROOT.parents[1] / 'fixtures' / 'monte-carlo-app' / 'data' / 'simulation.json').read_text(encoding='utf-8'))
        paths = data['paths']
        values = sorted(p['balances'][-1] for p in paths)
        self.assertEqual(values, sorted(data['terminalValues']))
        n = len(values)
        rank = lambda p: values[math.ceil(p * n) - 1]
        money = lambda x: f'${x / 1000:g}k'
        losses = sum(x < data['startingCapital'] for x in values)
        for board in ('01-risk-summary.html', '02-distribution.html', '03-percentiles.html'):
            html = (ROOT / board).read_text(encoding='utf-8')
            with self.subTest(board=board):
                for value in (f'{losses / n:.0%}', money(rank(.5)), money(values[0]), money(values[-1])):
                    self.assertIn(value, html)
        for board in ('01-risk-summary.html', '03-percentiles.html'):
            html = (ROOT / board).read_text(encoding='utf-8')
            rows = re.findall(r'<tr><td>(.*?)</td><td>(.*?)</td><td(?: class="loss")?>(.*?)</td></tr>', html)
            expected = []
            for path in sorted(paths, key=lambda p: p['balances'][-1]):
                delta = path['balances'][-1] - data['startingCapital']
                expected.append((path['id'], money(path['balances'][-1]),
                                 ('−' if delta < 0 else '+' if delta > 0 else '') + money(abs(delta))))
            self.assertEqual(rows, expected, board)
        html = (ROOT / '03-percentiles.html').read_text(encoding='utf-8')
        svg = ET.fromstring(re.search(r'<svg\b.*?</svg>', html, re.DOTALL).group())
        lines = list(svg.iter('polyline'))
        self.assertEqual(len(lines), 3)
        for line, p in zip(lines, (.1, .5, .9)):
            points = [tuple(map(float, point.split(','))) for point in line.attrib['points'].split()]
            self.assertEqual(len(points), data['horizonSteps'] + 1)
            for step, (_, y) in enumerate(points):
                step_values = sorted(path['balances'][step] for path in paths)
                percentile = step_values[math.ceil(p * n) - 1]
                self.assertAlmostEqual(y, 320 - (percentile / 1000 - 70) * 4)
        html = (ROOT / '02-distribution.html').read_text(encoding='utf-8')
        for value in values:
            self.assertIn(money(value), html)
        svg = ET.fromstring(re.search(r'<svg\b.*?</svg>', html, re.DOTALL).group())
        centers = [float(rect.attrib['x']) + float(rect.attrib['width']) / 2 for rect in svg.iter('rect')]
        self.assertEqual(len(centers), n)
        labels = {label.text: float(label.attrib['x']) for label in svg.iter('text') if label.text in map(money, values)}
        for value, center in zip(values, centers):
            self.assertIn(money(value), labels)
            self.assertLess(abs(labels[money(value)] - center), 40)
        for i in range(1, n):
            self.assertAlmostEqual((centers[i] - centers[0]) / (values[i] - values[0]),
                                   (centers[-1] - centers[0]) / (values[-1] - values[0]))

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
