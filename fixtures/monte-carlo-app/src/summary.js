export function summarize(data) {
  const values = [...data.terminalValues].sort((a, b) => a - b);
  if (!values.length) throw new RangeError('At least one terminal value is required');
  const n = values.length;
  const rank = p => values[Math.ceil(p * n) - 1];
  const lossCount = values.filter(value => value < data.startingCapital).length;
  return {
    lossCount, lossFrequency: lossCount / n,
    median: n % 2 ? values[(n - 1) / 2] : (values[n / 2 - 1] + values[n / 2]) / 2,
    percentiles: { p10: rank(0.1), p50: rank(0.5), p90: rank(0.9) },
    worst: values[0], best: values[n - 1],
    maxDrawdown: data.maxDrawdown ?? null,
    outcomes: values.map(value => ({ value, change: value - data.startingCapital }))
  };
}
