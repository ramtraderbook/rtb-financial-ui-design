export function summarize(data) {
  const outcomes = (data.paths ? data.paths.map(path => ({ id: path.id, value: path.balances.at(-1) })) : data.terminalValues.map(value => ({ value })))
    .sort((a, b) => a.value - b.value);
  const values = outcomes.map(outcome => outcome.value);
  if (!values.length) throw new RangeError('At least one terminal value is required');
  const n = values.length;
  const rank = p => values[Math.ceil(p * n) - 1];
  const lossCount = values.filter(value => value < data.startingCapital).length;
  return {
    lossCount, lossFrequency: lossCount / n,
    median: rank(0.5),
    percentiles: { p10: rank(0.1), p50: rank(0.5), p90: rank(0.9) },
    worst: values[0], best: values[n - 1],
    maxDrawdown: data.maxDrawdown ?? null,
    outcomes: outcomes.map(outcome => ({ ...outcome, change: outcome.value - data.startingCapital }))
  };
}
