# Financial integrity
Preserve calculations, formulas, metrics, units, decimal precision, historical and live data, backtests, Monte Carlo, sensitivity, robustness, Walk-Forward, paper versus real comparisons, determinism, API contracts, freshness states and trading logic.

Never change engines, strategies, formulas or statistical results to fit a design; fabricate metrics, hide adverse results, use misleading scales, confuse units, remove critical information, impair live performance or execute real financial operations. A missing metric is a separate proposal, not permission to change the backend.

Financial-ui-patterns' stocks 2 dp guidance is not universal: precision follows the instrument, venue tick size and context. The reviewed financial-ui-suite (MIT, @f060c1a) and dashboard-design (MIT, @2bbb2b5) are INSTALL-WITH-CAUTIONS; never auto-run `verify-financial-ui.sh` or `check-drift.sh`. Install only skill directories via skills CLI `--skill`, never plugin manifests. Dashboard-design's restrained token palette is an alternative, not a mandate.

Clearly separate synthetic from real data and show a visible `Synthetic example data` badge on mockups using synthetic data. Never present it as actual results.

Choose representations by asking: what decision and comparison is needed? What data, units, uncertainty, sample size, update rate and resolution exist? Which representation communicates them honestly and accessibly? Equity curves, drawdown, percentiles, distributions, sensitivity matrices, correlations, heatmaps, strategy comparisons, simulated paths, time series and market feeds are possibilities, not mandatory charts. Distinguish confidence intervals, predictive intervals and percentile bands; do not relabel one as another.
