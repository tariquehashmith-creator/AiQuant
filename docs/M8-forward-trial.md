# M8 · Paired forward trial

## Start with the local dashboard

1. If an older launcher is still running, stop it with Ctrl+C. Keep the existing local database, private settings and backup key together for upgrades. Preserve a separate offline copy of the key away from the archives. Follow the [README](../README.md) to rebuild the web app if updating from source.
2. Launch **Start AI Quant Labs.cmd**. The launcher saves a pre-migration archive for an existing installation and applies migration 008. No trial is activated by installation.
3. Sign in and open [Trial Center](http://127.0.0.1:3001/trials). Choose a name, mode and market seed. A new seed changes the paths. Reusing a seed reproduces market inputs under the same scenario schedule. Operator actions, missed windows, budget exhaustion and retries can still change outcomes.
4. Choose **Review configuration**. Read the costs, market events, loss limits and scoring rules. Approval funds two new accounts with ₹10,00,000 of virtual cash each. Enter the operator password, confirm the mandate and choose **Activate trial** only when ready. The ordinary paper desk cannot independently trade, schedule or renew a trial account.
5. Keep local services running. The dashboard refreshes while open. Closing the browser leaves scheduled work running. **Pause** preserves queued orders. **Emergency stop** cancels them on both sides. Resume requires a documented review, authentication and a successful integrity check. Restarting the application alone does not clear a stop.

| Mode | How observations arrive |
|---|---|
| Manual | Advance one simulated session at a time. Duplicate requests for a completed index do nothing. |
| Accelerated | One session per interval, default one minute. The next interval begins from processing time. Allow extra time for failures and pauses. |
| Scheduled | One simulated session per weekday at the chosen IST time. A window missed by a full weekday interval expires outstanding orders and records the missed session. |

The simulation uses weekdays starting Friday 8 January 2027. These are synthetic timestamps, independent of the host clock. A trial stops after its 60th session. An extension requires a separately approved run. Keep accelerated evidence separate from weekday operation.

## Reading the comparison

Both portfolios use the [M6 execution rules](M6-paper.md), including whole shares, opening capacity, charges, reservations, a Friday decision and the next eligible opening price. Both rank the same 50 fictional companies on trailing 60-session returns. The scripted [M7 committee](M7-operations.md) can accept, hold, reduce or exit a proposed target on Astra's side only. Each strategy receives the current snapshot and its own holdings. The generator has independent synthetic warm-up history. The protected M5 final period remains unopened.

The same market snapshot feeds both portfolios. Six ten-session phases cover rising, sideways, falling, volatile, crash and recovery, and mixed conditions. Forced events include thin openings on sessions 2 and 32, a gap on 7, an Astra outage on 16, stale marks on 23, a crash on 42 and a missed opening on 52. These events test controls. Their inclusion limits how far the performance results generalize.

- **Overview** shows the equity difference in INR and the net-return difference in percentage points. **Performance** includes synchronized charts, daily return volatility, drawdown from the highest closing equity including starting capital, and gross traded value divided by starting capital.
- **Decision Intelligence** compares the original and revised target quantities at the next opening price. The estimated effect equals the difference in shares times the price change from that open to the fifth close. A hold retains prior shares. The estimate omits fees, capacity and risk vetoes. It is separate from actual accounting. Select a symbol to inspect the recorded evidence.
- **Risk Monitor** shows portfolio restrictions and exposure. A 2% daily loss or 8% decline from the risk peak blocks new exposure on that side. Reductions remain possible. A reviewed release resets only that side's risk peak. Performance drawdown still covers the entire trial.
- **Research Lab** records weekly contribution after fees, rejected orders and exceptions. Every five sessions it queues one hypothesis against the M5 development and walk-forward reference. Identical experiments reuse the saved result. Workers can finish after the trial. Reviewable candidates sort first, then by validation score. Shortlisting changes neither mandate.
- **Session Timeline** links observations to the actual simulated inputs, recorded processing time, cutoff, role output, intent checks, order IDs and postings. The screen labels sessions 1–60. Stored step indices start at zero.
- **Final Evaluation** exports two CSV rows per completed session, with integer paise, percentages and simulated cents. A PDF becomes available after all 60 sessions reconcile. A recorded operator decision is advisory. No provider or broker receives any request from the trial.

## Scorecard v1

These diagnostic thresholds are design choices for the fixture. Inspect them before activation. All component fractions are bounded between zero and one. Points round to two decimals before summation.

| Component | Points | Calculation |
|---|---:|---|
| Performance | 25 | Linear from −10% through +10% net return |
| Risk | 25 | Deduct up to half for drawdown reaching 16%, one quarter for daily volatility reaching 4% and one quarter for four new risk restrictions |
| Decisions | 20 | Share of non-flat company contributions that were positive across weekly reviews. Half credit when no observations exist |
| Efficiency | 15 | Deduct up to half each for 600% gross turnover and fees reaching 2% of starting capital |
| Reliability | 10 | Fraction of observations without abstention, stale or missed inputs or retry |
| Research cost | 5 | Linear decline to zero at 240 simulated cents. Actual provider cost stays zero |

M7's simulated daily and monthly limits apply across accounts in processing time. Each committee proposal consumes two simulated cents. An accelerated run may exhaust the daily allowance before the 60th session. A budget abstention withholds new recommendations while reconciliation continues. The scorecard uses simulated charges separately from trading fees.

A week counts toward weekly wins only if all five sessions were reliable on both sides. Ties earn neither side a win. With fewer than six comparable weeks or fewer than 48 reliable sessions on either side, the recommendation is **Extend**. Otherwise **Continue** requires a lead of at least five points and seven weekly wins. **Retire** requires a deficit of at least ten and seven weekly losses. Any remaining deficit of at least five produces **Revise**. Other outcomes produce **Extend**. Unresolved integrity failures block a verdict. These synthetic results cannot establish live profitability or model quality.

## Recovery and boundaries

The worker locks the trial row and both portfolios in one PostgreSQL transaction. Settlement, evidence, weekly records, checkpoints and a backup request commit together. A transient failure rolls both portfolios back. The worker retries after 15 and 30 seconds and blocks after the third failure. Ledger, mandate and integrity failures block immediately. Inspect **Incidents** and the timeline before resuming. Use the [encrypted recovery procedure](M7-operations.md) if a clean restore is needed. Restoration checks both ledgers and regenerates the market sequence. Active trials restore paused.

Run `.\.venv\Scripts\python.exe infra/windows.py --smoke` from the repository root on Windows. This uses disposable accounts and data. It does not enroll an operator portfolio in the formal trial.

## Verification on 21 December 2026

The local Windows production build, TypeScript, Python dependency checks, 59 Python tests and Edge walkthrough passed. The browser suite exercised the existing workflows, activation, pause and resume, both chart sizes, decision evidence, all seven Trial Center sections, the final operator decision and report downloads. The API and browser checks included concurrent dashboard refresh during paired settlement. The interrupted worker test rolled both legs back before retrying the same session. No fill was duplicated.

The manual Edge rehearsal and a separate accelerated run using a controlled clock both completed 60 synthetic sessions with seed 27. Each produced 12 weekly reviews and the advisory verdict **Extend**. The browser export contained 120 reconciled portfolio observations and a three-page PDF. The baseline ended at ₹9,57,398.74 and scripted Astra at ₹9,93,693.87. Both lost virtual capital. Astra led by 4.90 score points. Only six weeks qualified for the weekly comparison. Four Astra reviews hit the simulated processing-day budget, one encountered the scripted research outage, and stale inputs and a missed opening affected both sides. These fixture results do not predict live performance.

A separate disposable migration exercise preserved a funded M7 account and its approval, restored the pre-upgrade archive, recovered the active pair paused at session five, and verified the final encrypted archive and all three account ledgers. The 12 weekly candidates reused six distinct M5 lab jobs. Seven candidate records passed the review gate and five failed regression checks. No version was promoted. Lab jobs finish asynchronously, so the browser PDF can show pending research at export time.

All recovery exercises ran on one Windows host. A clean-machine restore, hosted CI, Podman and a real weekday-duration trial remain unverified. The formal operator trial has not started. Supabase, licensed market inputs and live model evaluation remain scheduled for M5.5 after M8.
