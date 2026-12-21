# M5 strategy lab

The lab runs local experiments on 50 fictional companies. The results are exploratory. The synthetic universe has fixed membership, and the model roles use scripts. There is no broker, paid inference or live market connection in this workflow. Supabase and permitted external data belong to M5.5.

## First experiment

1. Start **Start AI Quant Labs.cmd**, sign in and open [Strategy lab](http://127.0.0.1:3001/lab). Use the [staging steps](../README.md) on a clean machine.
2. Select **Use momentum baseline**. Keep **Development**, **Standard**, seed 17 and 1,000 paths. Select **Run backtest**. The worker saves results even if you leave the page.
3. Inspect the portfolio curve, benchmark comparison and drawdowns. Toggle chart series with the legend. Select a month for its return. In **Order ledger**, search for a company or status and expand the status to inspect charges. Open **Frozen configuration and provenance** for the rules, engine, request fingerprint and data checksum.
4. In **Strategy library**, customize a template or edit a copy. Describe the hypothesis, add nested AND/OR conditions and choose allocation, limits, fees and scoring weights. Validate and save. An identical configuration reuses its version. Changes under the same name create another version.
5. Compare up to four completed runs with the same history checksum. Use **Experiment journal** to inspect failed attempts, review status or replay a stored result. Replays use stored evidence and do not rerun the simulation.
6. For a frozen candidate, run **Walk-forward** with standard costs and **Full robustness tests**. Review the three annual folds, costs, stress cases, regimes and parameter sensitivity before considering **Final**.

## Data and timing

| Sessions | Purpose |
| --- | --- |
| 2016 | Warm-up for trailing features |
| 2017–2020 | Development and all parameter search |
| 2021–2023 | Continuous validation plus three independent annual folds, each starting in cash with the same fixed rules |
| 2024–2025 | Protected evaluation requiring explicit confirmation |

The generator uses the first 252 weekdays of each year, without exchange holidays. It writes only the required history prefix to temporary Parquet and reads it in chronological order with DuckDB. Splits adjust trailing price features. Quarterly financial inputs become available 20 sessions after period end plus one review session. Eligibility requires that review, 120 sessions of history, positive volume and at least ₹5 crore in average daily turnover over 20 sessions. The M4 Balanced factors are calculated on this synthetic history. Committee is a scripted feature with values −1, 0 and 1.

The baseline ranks by trailing 60-session price return at Friday close, breaking ties by ascending company ID. It targets the first ten eligible companies equally from ₹10,00,000. It buys whole shares, holds no short positions and leaves unused cash idle. Purchases are constrained to 10% per issuer and 25% per sector. Market moves can take existing exposure above a target. Other sizing methods use fixed amounts, scores, inverse volatility, risk per trade, rank or explicit percentages.

Backtrader advances the session clock. The local ledger applies corporate actions before opening trades, sells before buys at the same phase, then processes intraday fills. Signals from a close first become executable on the following session. Limits expire after that session. Partial fills leave no standing remainder. Stops on existing positions use the opening price for gaps and take priority when the daily range touches both stop and target. Cash, shares and final value are reconciled by replaying the ledger in paise. Open positions are marked to the last close.

## Costs and interpretation

Each version freezes its fictional cost settings. Default brokerage is 2 basis points capped at ₹20, trade tax is 10 basis points per side, exchange and regulator charges are 0.3 and 0.01 basis points, buy stamp duty is 1.5 basis points and each sale costs ₹15 for depository charges. The example applies 18% GST to brokerage, exchange and regulator charges. Half the 4 basis point spread applies on each side. Base slippage of 3 basis points scales with trailing volatility and order size. Participation is limited to 1% of prior session volume, adjusted for splits. Monetary charges round half up to paise.

Zero, standard, double and stress cases use friction multipliers of 0, 1, 2 and 3. Each case simulates fills again, so total costs need not scale exactly. Cash earns zero. The equal-weight and momentum benchmarks share starting capital, universe, cost schedule and scenario. Turnover counts both buys and sells against average portfolio value. Trade statistics count realized sales, including partial exits. Annualized statistics use 252 sessions and a zero risk-free rate. A dash means the ratio was undefined.

Full robustness adds midpoint price drops of 10%, 20% and 30%, a 15% opening gap, 20 sessions with 1% of normal liquidity, a missing open and one extra session of order delay. Each uses stress friction. The sensitivity grid varies holdings by two and the issuer limit by two percentage points within bounds. Final evaluation omits the grid. Monte Carlo resamples consecutive five-session blocks of net returns with a fixed seed. The bands describe the simulated sample only.

Default scoring weights are 25% risk-adjusted performance, 20% drawdown, 20% positive annual folds, 15% net growth, 15% stress and 5% costs. Scores with unavailable components are provisional and use only available weights. A final score uses the three folds from its saved validation run. The lab warns on fewer than 30 sales, undefined Sharpe, inactive folds or a sensitivity range over 20 percentage points.

## Controlled research

**AI research lab** runs the scripted researcher, strategy developer and backtesting analyst through LangGraph. Grid, seeded random, Optuna TPE and genetic search vary holding count, stop loss, trailing stop and holding duration. The objective is Sharpe minus fractional drawdown with a 10-point penalty for fewer than 30 sales. Each request allows up to 50 trials in up to five groups. Two PostgreSQL advisory locks limit simultaneous jobs. A trial can be opened as a draft for operator review.

Final evaluation requires a completed standard-cost walk-forward robustness run for that exact version without warnings. The first final request freezes its settings. Identical requests replay it, and changed requests are blocked for that version. Creating many similar versions and repeatedly looking at final results would compromise the holdout. Reserve it for the chosen candidate. Only a completed final evaluation without warnings and with a score can receive **Approve for M6 review**. That records a decision only. No orders or execution permissions are created.

## Verification

Run the disposable Windows test described in the [README](../README.md). The accounting fixture starts with ₹10,00,000, buys ten shares at ₹100.05 with ₹1 brokerage, applies a two-for-one split and ₹1.25 dividend per resulting share, then sells 20 at ₹55 with ₹1.10 brokerage. Expected ending cash is ₹10,00,122.40 with zero shares and ₹2.10 total brokerage. Tests use a stub report to check the final gate without reading 2024–2025.

### Local verification on 21 December 2026

The Windows production build, TypeScript and dependency checks, 30 pytest cases and one Edge walkthrough passed. The disposable database ran migrations through 005. A separate read-only check found revision 005 and four lab tables in the operator database. The launcher now serves an isolated copy of the web package so later builds can run without replacing files under an active server.

The tests altered future prices and profits, recomputed features and verified that earlier rankings, orders and portfolio values held steady. They exercised three annual validation folds, seven shocks, the nine-point sensitivity grid and 1,000 resampled paths. Each optimizer also replayed saved trial results in a restart fixture.

Edge completed the earlier dashboard workflows, ran the momentum baseline, checked the mobile report width at 375 pixels, rendered charts at 1,440 pixels, opened the comparison view, validated a nested condition, completed two grid trials, opened a draft and replayed the experiment. Browser requests stayed on loopback.

For a reproducibility check, the synthetic 2017–2020 baseline under standard costs returned 13.84% cumulatively with 27.09% maximum drawdown and 1,195 realized sales. These values describe one fictional fixture. The final partition was left unopened. Hosted CI, Podman, external providers and live model quality were outside this verification.
