import { summarize } from './summary.js';

const set = (id, value) => { document.getElementById(id).textContent = value; };
export const money = (value, currency, thousands = true) => {
  const formatted = new Intl.NumberFormat('en-US', {
    style: 'currency', currency, minimumFractionDigits: 0,
    maximumFractionDigits: thousands ? 5 : 2
  }).format(Math.abs(value) / (thousands ? 1000 : 1));
  return (value < 0 ? '−' : '') + formatted + (thousands ? 'k' : '');
};
export const change = (value, currency) => (value > 0 ? '+' : '') + money(value, currency);
export const percentage = value => new Intl.NumberFormat('en-US', {
  style: 'percent', maximumFractionDigits: 1
}).format(value);

if (typeof document !== 'undefined') {
  try {
    const response = await fetch('./data/simulation.json');
    if (!response.ok) throw new Error('Data unavailable');
    const data = await response.json();
    const result = summarize(data);
    const amount = value => money(value, data.currency);
    const delta = value => change(value, data.currency);
    set('loss-frequency', percentage(result.lossFrequency));
    set('loss-description', `${result.lossCount} of ${result.outcomes.length} paths end below the starting balance.`);
    set('starting', amount(data.startingCapital));
    set('median', amount(result.median));
    set('horizon', `${data.horizonSteps} steps`);
    set('worst', amount(result.worst));
    set('best', amount(result.best));
    set('worst-change', delta(result.worst - data.startingCapital) + ' from start');
    set('best-change', delta(result.best - data.startingCapital) + ' from start');
    const pathCount = result.outcomes.length === 5 ? 'Five' : String(result.outcomes.length);
    set('ledger-description', `${pathCount} simulated paths, ordered by terminal balance. Amounts in ${data.currency} thousands.`);
    set('footer', `Illustrative fixture · ${result.outcomes.length} paths · ${data.currency} thousands · No trading or live connection`);
    const ledger = document.getElementById('ledger');
    result.outcomes.forEach(outcome => {
      const row = document.createElement('tr');
      [outcome.id, amount(outcome.value), delta(outcome.change)].forEach((value, i) => {
        const cell = document.createElement('td');
        cell.textContent = value;
        if (i === 2 && outcome.change < 0) cell.className = 'loss';
        row.append(cell);
      });
      ledger.append(row);
    });
    document.getElementById('results').hidden = false;
  } catch {
    set('error', 'Unable to load the synthetic example data.');
    document.getElementById('error').hidden = false;
  }
}
