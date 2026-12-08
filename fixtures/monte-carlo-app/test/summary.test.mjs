import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { summarize } from '../src/summary.js';

const data = JSON.parse(await readFile(new URL('../data/simulation.json', import.meta.url)));

test('synthetic sample metrics preserve adverse outcomes', () => {
  assert.equal(data.synthetic, true);
  const result = summarize(data);
  assert.equal(result.lossCount, 2);
  assert.equal(result.lossFrequency, 0.4);
  assert.equal(result.median, 100000);
  assert.deepEqual(result.percentiles, { p10: 80000, p50: 100000, p90: 130000 });
  assert.ok(result.percentiles.p10 <= result.percentiles.p50 && result.percentiles.p50 <= result.percentiles.p90);
  assert.equal(result.worst, 80000);
  assert.equal(result.best, 130000);
  assert.deepEqual(result.outcomes.map(x => x.change), [-20000, -10000, 0, 10000, 30000]);
  assert.equal(result.maxDrawdown, null);
});

test('even median, negative values, strict loss and optional drawdown', () => {
  const result = summarize({ startingCapital: 0, terminalValues: [-3, 0, 2, 4], maxDrawdown: -0.12345 });
  assert.equal(result.lossCount, 1);
  assert.equal(result.lossFrequency, 0.25);
  assert.equal(result.median, 0);
  assert.deepEqual(result.percentiles, { p10: -3, p50: 0, p90: 4 });
  assert.equal(result.worst, -3);
  assert.equal(result.maxDrawdown, -0.12345);
});

test('ledger retains path identities when sorting', () => {
  const result = summarize({ startingCapital: 100, terminalValues: [110, 80], paths: [
    { id: 'alpha', balances: [100, 110] }, { id: 'beta', balances: [100, 80] }
  ] });
  assert.deepEqual(result.outcomes.map(x => x.id), ['beta', 'alpha']);
});

test('money and percentage formatting avoids floating point artifacts', async () => {
  const { money, percentage, change } = await import('../src/app.js');
  assert.equal(money(100500, 'USD'), '$100.5k');
  assert.equal(money(100001.23, 'USD'), '$100.00123k');
  assert.equal(money(1.005, 'USD', false), '$1.01');
  assert.equal(money(80000, 'EUR'), '€80k');
  assert.equal(change(0, 'USD'), '$0k');
  assert.equal(percentage(7 / 25), '28%');
  assert.equal(percentage(11 / 20), '55%');
  assert.equal(percentage(1 / 3), '33.3%');
});

test('loading error alert starts empty and hidden', async () => {
  const html = await readFile(new URL('../index.html', import.meta.url), 'utf8');
  assert.match(html, /<p\s+id="error"\s+role="alert"\s+hidden\s*>\s*<\/p>/);
});

test('headline and metric values use tabular numerals', async () => {
  const css = await readFile(new URL('../styles.css', import.meta.url), 'utf8');
  for (const selector of ['.number', '.metrics dd', '.extreme']) {
    const rule = css.split('}').find(part => part.trimStart().startsWith(`${selector}{`));
    assert.ok(rule, `missing ${selector} rule`);
    assert.match(rule, /font-variant-numeric:\s*tabular-nums/);
  }
});

test('HTML does not embed computed metric strings', async () => {
  const html = await readFile(new URL('../index.html', import.meta.url), 'utf8');
  for (const value of ['40%', '$100k', '$80k', '$130k', '−$20k', '+$30k']) {
    assert.ok(!html.includes(value), `${value} must be rendered from data`);
  }
});
