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
  assert.equal(result.median, 1);
  assert.deepEqual(result.percentiles, { p10: -3, p50: 0, p90: 4 });
  assert.equal(result.worst, -3);
  assert.equal(result.maxDrawdown, -0.12345);
});

test('HTML does not embed computed metric strings', async () => {
  const html = await readFile(new URL('../index.html', import.meta.url), 'utf8');
  for (const value of ['40%', '$100k', '$80k', '$130k', '−$20k', '+$30k']) {
    assert.ok(!html.includes(value), `${value} must be rendered from data`);
  }
});
