# M4 | Stock screening and research committee

M4 is an offline simulation. Its 50 companies, price series, trailing-year statements, evidence reviews and committee opinions are fictional. No broker, live model or market data provider participates. M5.5 is the planned integration phase. The results cannot establish trading performance or real model quality.

## Walkthrough

1. Follow the [Windows setup](../README.md), sign in and select **Stock screener**. A schedule starts automatically. A manual screen runs immediately.
2. Choose Balanced v1, select 18 December 2026 under **Reconstruct session** and run the full screen. Check SIM01's high score and SIM47's unit conflict. Filter to the five shortlisted names. **Compare profile** computes a second ranking against the identical stored snapshot without another committee run.
3. Click a company to see the split-adjusted trend, raw close, component scores, statement and snapshot digest. Check the heading above the results for the actual run profile and cutoff. Controls above that heading set the inputs for the next run.
4. In **Committee**, compare the first analyst's opinion with the CIO outcome and inspect each role's cited values. Choose SIM47 and select **Research SIM47** to see a hold. A single-company request evaluates the same universe for peer scoring, then reviews only the named company. It cannot override failed evidence checks.
5. Open **Decision journal** and replay a completed run. This reads stored JSON without recomputing scores, running the graph or contacting a provider. To generate a fresh run, choose a profile and optionally a date, then run the full screen again. Matching successful reviews come from cache.
6. In **Settings**, choose a base version and save under a new name or use the same name to add a version. A scheduled job keeps its own profile selection. Select the new version in the schedule explicitly to change future runs.

## Decisions and assumptions

- The generator in `fixtures/universe.py` uses a fictional Monday–Friday calendar from 1 January 2024, with a 15:30 Asia/Kolkata close. It retains up to 520 sessions per run. The examples include price regimes, quarterly synthetic statements, dividends, splits, weak cash flow, inactive listings and incomplete data. A cutoff uses the closing session, published events and simulated review dates. Explicit dates always create reconstructions. Actual processing time is recorded separately.
- Synthetic OHLCV snapshots use a dedicated generation path and checksummed, compressed storage in PostgreSQL. Existing M2 upload limits and M3 reports are untouched. M4 does not read operator CSV or PDF uploads. Each unique dataset uses storage until explicitly removed. Back up the database as it grows.
- Defaults require an active listing, 121 complete sessions including the latest close, short-window mean daily turnover of at least ₹5 crore, resolved actions and a reviewed INR statement published within 180 days. Ratios require positive prior revenue, revenue, equity and profit. Missing or conflicting evidence excludes the row and produces a hold on individual review.
- Each benchmark maps its zero and full anchors linearly onto 0–100 with clipping. The percentile is 100 × (average rank − 1) / (eligible count − 1), with 50 for one eligible company. Smaller leverage, volatility and drawdown score higher. The default mix is 50% absolute and 50% peer. The profile editor exposes all anchors and the mix. These are experimental settings.
- Growth compares trailing revenue to prior revenue. CFO margin and profit margin divide the relevant figure by revenue. Cash conversion divides CFO by profit. Returns compare the last split-adjusted close to the close 20, 60 or 120 sessions earlier. Annualized volatility uses sample deviation of daily simple returns × √252. Drawdown measures the largest fall from a running peak over the long window. Dividends stay separate. Liquidity uses raw close × volume in crores, averaged over short and medium windows, plus the medium-window share of nonzero volume sessions.
- Metrics are rounded to six decimals, component scores to three and equal-weight factor means to two. Profile weights sum to 100. Balanced uses 35/30/20/15, Conservative 45/15/25/15 and Aggressive 20/50/15/15 in fundamentals, momentum, stability and liquidity order. Final scores round to two decimals. Ties break by symbol. Up to five scores at or above 75 qualify by default. Grade boundaries stay at 85, 75, 60 and 40 when the shortlist threshold changes.
- The LangGraph workflow uses a single fundamental analyst as its baseline. Technical, valuation and sector checks run in parallel before the challenger and CIO. Absolute short return of at least 5% or short volatility of at least 25% triggers technical analysis. Valuation needs the share count. Market intelligence needs eligible sector peers. A skipped specialist records its reason. Opinions have zero cost and expire at the next synthetic close. Simulated capacity reserves space for six roles per review. Invalid outputs, timeouts and capacity failures hold the case. No orders are created.
- The journal stores original inputs, versions, roles, disagreement, reasons, elapsed time and outcome. The cache key covers the complete source digest, cutoff, ranked row, frozen profile, roles, script, prompt and schema versions. Bump the script or schema version when changing committee logic. Holds are retried on a new request.

The role budget in Settings ranges from zero to six simulated slots per company. Choose a value below six to exercise the hold without making a paid request. Slot counts are separate from the M3 dollar limits.

## Operations

Migration 004 adds four tables for immutable profile versions, schedule settings, the work queue with results and review cache. The Windows launcher applies the migration. Keep the original database settings. Avoid downgrading a retained database.

By default the scheduler starts at 16:00 IST. Validation, ranking, shortlisting and committee review follow at five-minute intervals. The worker stores each completed stage and next due time in the same transaction as the stage output. A crash rolls back only the active stage. The next worker resumes due jobs. Three caught failures across a run mark it failed. Inspect the stage and error class in the journal, fix the cause and submit a new run. The schedule creates at most one job per simulated session. First start or re-enabling begins with the latest due weekday. After downtime it catches up from the last queued date in batches of up to 14 calendar days. Changes leave queued work intact.

All routes under `/screener` require an operator session. Browser requests use the `/api` prefix. Writes also require the existing custom header. GET the root for settings, POST `/profiles` or `/schedule` to change future runs, POST `/runs` with a UUID idempotency key to queue, and GET `/runs` with an optional offset for history. GET `/runs/{id}` for progress or replay, and `/runs/{id}/compare?profile=2` for comparison.

Run `.venv/Scripts/python infra/windows.py --smoke` after building. This creates a disposable database and uses local Edge. See `tests/test_screen.py` and `apps/web/coverage.spec.ts` for checks.

## Verification · 20 December 2026

The Windows production build, TypeScript check, dependency check, 16 pytest cases and one Edge walkthrough passed. The browser ran the full screen, compared profiles, opened company and committee views, verified a conflicting-unit hold, replayed a result and saved a custom version. It checked page width at 375 pixels and captured the desktop rankings. Browser requests stayed on loopback.

Backend checks included a split with flat adjusted prices, tied ranks, a later price and statement that must leave earlier results unchanged, a zero-candidate screen, failure holds, duplicate scheduling, missed sessions, transaction rollback, cached reviews and replay with the review function disabled. Podman, hosted CI and external services were not exercised.

The 18 December 2026 fixture contained 25,974 bars across 520 sessions. Of 50 companies, 41 met the default evidence and liquidity requirements. A single analyst and the six-role workflow used the same evidence. The table counts changes from the first analyst's view to the final CIO decision.

| Profile | Top five in rank order | Changed outcomes |
|---|---|---|
| Balanced | SIM01, SIM02, SIM06, SIM05, SIM07 | 2 of 5 |
| Conservative | SIM01, SIM02, SIM06, SIM05, SIM07 | 2 of 5 |
| Aggressive | SIM01, SIM06, SIM02, SIM07, SIM19 | 2 of 5 |

SIM02 and SIM07 moved from Favourable to Watchlist in all three profiles. The valuation specialist skipped SIM07 because its share count was missing. These differences demonstrate the effect of the scripted decision rules. They say nothing about the quality of a real model or subsequent returns.

The operator database upgraded from 003 to 004 after a stopped-cluster backup. Counts in the six checked tables for prior runs, market imports, events, snapshots, reports and research notes stayed unchanged. Automated tests used a disposable PostgreSQL database. Credentials and review files stayed local.
