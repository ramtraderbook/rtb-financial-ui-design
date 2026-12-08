import { summarize } from './summary.js';

const set = (id, value) => { document.getElementById(id).textContent = value; };
const formatNumber = value => new Intl.NumberFormat('en-US', { maximumFractionDigits: 20 }).format(value);
const money = value => {
  const sign = value < 0 ? '−' : '';
  const absolute = Math.abs(value);
  return sign + '$' + (absolute >= 1000 && absolute % 1000 === 0 ? formatNumber(absolute / 1000) + 'k' : formatNumber(absolute));
};
const change = value => (value > 0 ? '+' : '') + money(value);

try {
  const response = await fetch('./data/simulation.json');
  if (!response.ok) throw new Error('Data unavailable');
  const data = await response.json();
  const result = summarize(data);
  set('loss-frequency', formatNumber(result.lossFrequency * 100) + '%');
  set('loss-description', `${result.lossCount} of ${result.outcomes.length} paths end below the starting balance.`);
  set('starting', money(data.startingCapital));
  set('median', money(result.median));
  set('horizon', `${data.horizonSteps} steps`);
  set('worst', money(result.worst));
  set('best', money(result.best));
  set('worst-change', change(result.worst - data.startingCapital) + ' from start');
  set('best-change', change(result.best - data.startingCapital) + ' from start');
  set('percentiles', `P10 ${money(result.percentiles.p10)} · P50 ${money(result.percentiles.p50)} · P90 ${money(result.percentiles.p90)}`);
  if (result.maxDrawdown !== null) {
    set('drawdown', `Maximum drawdown: ${formatNumber(result.maxDrawdown * 100)}%`);
    document.getElementById('drawdown').hidden = false;
  }
  const ledger = document.getElementById('ledger');
  result.outcomes.forEach((outcome, index) => {
    const row = document.createElement('tr');
    [String(index + 1).padStart(2, '0'), money(outcome.value), change(outcome.change)].forEach((value, i) => {
      const cell = document.createElement('td');
      cell.textContent = value;
      if (i === 2 && outcome.change < 0) cell.className = 'loss';
      row.append(cell);
    });
    ledger.append(row);
  });
  document.getElementById('results').hidden = false;
} catch {
  document.getElementById('error').hidden = false;
}
