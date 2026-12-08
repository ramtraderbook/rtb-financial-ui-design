# Financial integrity
Preserve calculations, formulas, metrics, units, decimal precision, historical and live data, backtests, Monte Carlo, sensitivity, robustness, Walk-Forward, paper versus real comparisons, determinism, API contracts, freshness states and trading logic.

Never: change engines, strategies, formulas or statistical results to fit a design; fabricate metrics; hide adverse results; use misleading scales; confuse units; remove critical information; impair live performance; or execute real financial operations. A missing metric is a separate proposal, not permission to change the backend.

Financial-ui-patterns' stocks 2 dp guidance is not universal: precision follows the instrument, venue tick size and context.

Clearly separate synthetic from real data and show a visible label containing `Synthetic` and `not live` on mockups using synthetic data, such as `Synthetic example · not live data`. Never present it as actual results.

Before marking a handoff implemented, verify that the diff shows no calculation or engine files changed, run the project's tests, and reconcile displayed values against source data.

Choose representations by asking: what decision and comparison is needed? What data, units, uncertainty, sample size, update rate and resolution exist? Which representation communicates them honestly and accessibly? Equity curves, drawdown, percentiles, distributions, sensitivity matrices, correlations, heatmaps, strategy comparisons, simulated paths, time series and market feeds are possibilities, not mandatory charts. Distinguish confidence intervals, predictive intervals and percentile bands; do not relabel one as another.
