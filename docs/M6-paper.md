# M6 · Paper portfolio

The paper desk is a manual, local simulation. Its 50 fictional instruments P01–P50 have a separate price history starting with a warm-up and the first simulated close on Friday 8 January 2027. Dates advance on weekdays. No broker, market data service or paid model participates. These sessions are independent of the M5 holdout and the future M8 trial.

## First walkthrough

1. If the dashboard is running, stop its launcher with Ctrl+C and restart **Start AI Quant Labs.cmd**. The launcher applies migration 006. On a fresh machine, follow the [Windows setup](../README.md) first.
2. Sign in and open [Paper portfolio](http://127.0.0.1:3001/paper). **Review paper mandate** shows the exact version, dates, limits, permitted actions, universe and fees. The operator must choose a name, re-enter their password and select **Approve simulation** to create a funded paper account. No approval is created by installing the migration or reviewing a lab result.
3. Choose **Advance session** with the normal scenario. Inspect the proposed targets and reasons. Friday close creates reservations. The ledger still contains only the initial virtual deposit.
4. Choose **Thin volume** and advance once. The Monday open permits one share per company. A partial fill releases the unused reservation and cancels the remainder. Compare **Orders**, **Holdings** and **Ledger**. Open **Sessions** to inspect timestamped evidence and scripted role output. The **Audit log** connects order IDs to approvals, proposals, vetoes and settlements.
5. Use **Emergency stop** to cancel queued intents and suspend orders in this portfolio. Refresh the page to verify persistence. **Review and resume** requires a resolution reason, fresh authentication, current prices and a matching ledger. Cancelled orders stay cancelled. **Revoke approval** stops new execution until an explicit renewal.

Use separate named accounts to compare scenarios from the same starting point. The controls affect only the selected local paper account. The order, posting and event tables show the latest 150 entries each. The sessions view shows the latest 60. Earlier records remain in PostgreSQL.

## Frozen mandate

The first executable paper policy is `paper-momentum-60-v1`. It models the M5 momentum idea on independent fixtures. M5 drafts and arbitrary strategy code cannot execute here. Each account starts with ₹10,00,000 in virtual cash. The mandate covers 60 simulated sessions including the first close. Renewal requires a new operator approval. A changed policy requires a fresh approval and matching version.

Each Friday, the scripted portfolio manager ranks the 50 companies by trailing 60-session return with ID as the tie-breaker. It proposes 10% targets for the top ten and explicit exits for names leaving the selection. The risk, execution and compliance roles provide context. Python derives whole shares and checks exposure independently. A no-trade decision leaves holdings unchanged. A target adjustment cannot silently liquidate a position.

Purchases use limits of 10% per issuer and 25% per sector, with a maximum of ten holdings. Existing weights can drift with prices. Available cash excludes outstanding commitments and prospective sale proceeds. Sales reserve shares. Standard fictional fees follow the [M5 cost guide](M5-strategy-lab.md) with fixed slippage. Capacity is 1% of the simulated opening volume. Repricing at the open can reduce or reject a fill. There is no same-close execution or carry-over of a missed order.

The loss monitor compares opening and closing values to the prior close and the peak. A 2% daily loss or 8% drawdown blocks increases pending review. Reductions remain permitted. Explicitly resuming after a loss review resets the peak reference to current equity. An emergency stop blocks both directions. Monitoring and accounting continue during a scripted research outage.

## Scenario controls

| Scenario | Effect on the selected session |
| --- | --- |
| Normal | Process the next synthetic open, then mark and review the close. |
| Thin volume | Limit opening volume to 100 shares per company. |
| Gap up | Increase simulated opening prices by 20% to exercise cash and exposure checks. |
| Market drop | Close 12% below the simulated opening price to exercise loss protection when invested. |
| Stale prices | Retain prior marks, block new signals and reject orders due at the missing open. |
| Research outage | Skip new research while processing previous valid intents and reconciling. |
| Missed open | Expire due orders. Never fill them retrospectively. |

## Persistence and recovery

The portfolio row serializes session processing. A retry for the same account, session and scenario returns the saved state. Conflicting inputs or skipped sessions fail. Unique intent and fill keys provide an additional guard. Each session commits approval checks, reservations, order transitions, postings and evidence together. An interrupted transaction rolls back.

All monetary ledger columns are integer paise. Each posting balances cash, securities at fill price, fees and capital. The service replays shares and cash against stored balances and checks reservations. A mismatch halts the account. Inspect the discrepancy before using **Review ledger repair**. Repair rebuilds balances from intact postings and keeps the halt active. A separate authenticated resume is required. If the postings cannot reconcile, leave the account halted and investigate the source records.

Run the [disposable smoke suite](../README.md) to exercise the paper flow without touching operator portfolios. Automatic scheduling, unattended recovery and weekly reports belong to M7.

## Verification on 21 December 2026

The production build, TypeScript checks, 45 Python tests and the Edge walkthrough passed locally on Windows. The temporary PostgreSQL cluster applied migration 006. Tests included concurrent duplicate submissions, a forced transaction rollback, reservation limits, stale and missed opens, partial fills, loss controls, a 60-session approval cycle and renewal. Reconciliation detected missing postings and a deliberately altered fee even when the entry still balanced.

Edge used a disposable operator and portfolio. It approved the mandate, exercised a Friday review and a thin-volume Monday open, checked the page at 375 pixels, halted execution, reloaded, authenticated the resume and inspected the ledger, session evidence and audit history. The test did not activate an operator account or use the protected M5 history.
