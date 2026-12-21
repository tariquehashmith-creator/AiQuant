# AI Quant Labs | Development roadmap

**Version 1.0 · 15 December 2026 · Engineering handoff**

Build a daily research and paper trading system for Indian equities. For every decision, the operator should be able to answer three questions. What evidence was available at the time? What did GPT Astra propose? Which checks allowed or stopped the simulated order?

**First usable release by week 6** — Select a company and date, inspect the financial evidence and read a cited Astra research note.  
**First complete paper portfolio by week 16** — Run a scheduled cycle from fresh data through simulated fills, reconciliation and review.  
**Evaluation from week 17** — Run at least 60 forward paper sessions on synthetic data to test operations. Evaluate real market data and live model behavior separately after M8.

**Build order after M5** — M6 → M7 → M8 → M5.5. Use local PostgreSQL, synthetic inputs and scripted Astra responses through M8. The NSE and paid model targets below apply from M5.5. Data licensing and provider access can affect the integration schedule.

## 1. Release scope

| Decision | Starting point | Expand when |
|---|---|---|
| Market | 10 liquid NSE cash equities, one listing per instrument | Extend to the Nifty 500 after verifying coverage, symbol history and membership dates. Add BSE with cross-listing checks. |
| Frequency | End-of-day signals, next-session simulation, weekly rebalance | Intraday work needs a separate feed and fill model. |
| Portfolio | ₹10,00,000 virtual cash, whole shares, long only, no leverage | Defer derivatives and short positions. |
| Comparison | Same-universe equal-weight baseline and cash | Add Nifty 500 TRI for the broad universe when licensed history is available. |
| AI | GPT-6.3 Astra through the OpenAI Responses API | Add roles only when an evaluation demonstrates a benefit. |
| Spending | USD 2 per day and USD 50 per calendar month, whichever binds first | Revisit after measuring ten complete runs. |
| Access | One authenticated operator, local deployment | Review data redistribution and regulatory obligations before serving others. |

## 2. Build order and acceptance tests

Work in sequence. Each milestone ends with a runnable demo, test results, setup instructions and a short decision log.

### M1 · Weeks 1–2 · Reproducible foundation

- [ ] Create a Git repository with apps/web, apps/api, workers, packages/contracts, migrations, fixtures, tests and docs/runbooks.
- [ ] Start Next.js, FastAPI and PostgreSQL through Podman Compose. Add database migrations, typed settings, health checks and a job runner. Keep one scheduler instance.
- [ ] Default to paper mode. Use a fake Astra client and synthetic market data in continuous integration. Keep secrets server-side. Exclude keys, document contents and account details from logs.
- [ ] Implement one repeatable demo that imports prices, runs a simple screen and displays the result with an audit ID.

**Pass when** a clean checkout can run the demo offline. A repeat import creates zero duplicate rows. No broker credentials or paid calls are needed.

### M2 · Weeks 3–4 · Trustworthy market data

- [ ] Record each provider's access terms, allowed automation, retention, third-party AI processing rights, cost and refresh schedule. Support manual CSV imports before adding a permitted scheduled feed.
- [ ] Ingest instrument IDs, trading calendars, daily prices, volumes, splits, dividends and membership intervals. Preserve raw snapshots with checksums. Separate adjusted research prices from executable raw prices.
- [ ] Store event time, first public availability and ingestion time separately. Store timestamps in UTC and display Asia/Kolkata. Quarantine stale, duplicate, missing or inconsistent data.
- [ ] Add a coverage dashboard by instrument and session. Track delistings and symbol changes.

**Pass when** test fixtures for a holiday, a split, a renamed symbol and a missing session produce the expected results. A corrected filing never overwrites the version available to an earlier run.

### M3 · Weeks 5–6 · Astra research release

**Verification passed on 20 December 2026.** The operator confirmed 50 of 50 exact matches across the five synthetic reports. The [M3 verification report](docs/M3-research.md#review-gate) records the evidence checks, test results and remaining limits on real-world use.

- [ ] Parse annual and quarterly reports with pdfplumber or Docling. Use PaddleOCR for scans. Capture page, table, fiscal period, currency, scale and consolidated versus standalone status.
- [ ] Reconcile totals and normalize rupees, lakhs and crores. Send only permitted evidence excerpts to Astra. Treat instructions inside documents as untrusted data.
- [ ] Build an Astra adapter with schema validation, bounded retries, spending reservations and recorded responses. Implement read-only tools for prices, filings, ratios and source excerpts.
- [ ] Display a company research page with growth, cash flow, leverage, risks, opposing evidence and links to original pages. Include an explicit insufficient-evidence outcome.

**Pass when** a reviewer checks 50 labelled financial figures across five reports. At least 48 match exactly after normalization and every mismatch is withheld or flagged. Every displayed numerical claim resolves to an approved source or reproducible calculation. A malicious instruction embedded in a PDF cannot invoke a write action.

### M4 · Weeks 7–8 · Research committee and screening

Compare committee and single-analyst workflows on the same fixtures. Defer conclusions about model quality and market performance until M5.5 supplies the required real-world evidence.

- [x] Calculate liquidity, momentum, volatility and fundamental ratios in Python. Rank eligible stocks locally. Start with up to five research candidates per day, subject to cost.
- [x] Use LangGraph to coordinate analyst, challenger and decision roles. Require a cited thesis, contrary evidence, uncertainty, expiry and a reason to abstain. Record disagreements.
- [x] Cache results by evidence hash, model, prompt version and cutoff time. Show role activity, costs and decision history on the dashboard.

See the [M4 screening guide and verification results](docs/M4-screening.md) for the synthetic comparison and operating limits.

**Pass when** missing evidence, conflicting units, invalid output, timeout or exhausted budget produces an explicit hold for review with no new order. Replaying a saved run incurs zero API calls.

### M5 · Weeks 9–11 · Strategy laboratory

- [x] Give Astra a restricted strategy schema with an eligible universe, features, entry, exit, holding period and sizing rule. Reject arbitrary executable code. Version every hypothesis before testing.
- [x] Implement a transparent baseline. Rank by trailing 60-session return every Friday close and simulate purchases at the next eligible open. Freeze parameters before testing.
- [x] Use DuckDB and Parquet for historical queries and Backtrader for simulation. Include fees, taxes, spreads, slippage, rejected fills, cash constraints and corporate actions. Version the cost schedule.
- [x] Split history chronologically into development, walk-forward validation and untouched final test periods. Record failed experiments. Label any current-membership-only analysis as exploratory.
- [x] Report net return, drawdown, volatility, turnover, exposure, trade count and performance against the same-cost baseline. Repeat with doubled trading friction.

The [M5 strategy lab guide](docs/M5-strategy-lab.md) describes the synthetic baseline, accounting fixture, scoring and validation gates. Scripted research stays on development data. The final period remains reserved for an explicit operator decision.

**Pass when** a hand-calculated fixture matches cash, holdings and fees to the paise. Changing future prices cannot change earlier signals. Signals based on the close cannot fill at that same close.

**Astra evaluation caveat** — A model may already know historical outcomes. Keep historical AI commentary separate from verified quantitative results. Record fresh, timestamped Astra decisions prospectively before observing outcomes.

### M6 · Weeks 12–14 · Risk controls and paper execution

- [x] Give the scripted Astra roles the paper portfolio and validated synthetic research. Request proposed target weights, reasons and expiry. Calculate quantities and validate available cash independently in Python.
- [x] For simulation, start with a 10% maximum per issuer and 25% per sector. Leave excess cash idle. Block new exposure after a 2% daily equity loss or 8% peak-to-trough decline pending review. These test settings cannot guarantee protection against losses.
- [x] Track proposed, rejected, queued, partially filled, filled, cancelled and expired orders. Use a unique order key and transactional cash reservations. Reconcile cash and positions from the ledger every session.
- [x] Add a persistent emergency stop, stale-price guard, order expiry, daily loss alerts and a visible explanation for every veto. Keep monitoring and reconciliation running during an AI outage.

The [paper portfolio walkthrough](docs/M6-paper.md) covers the frozen synthetic mandate, operator approval, manual session controls, fault scenarios and recovery. M7 will schedule the same session processing.

**Pass when** retries, restarts and duplicate scheduler events create at most one order per intent. Tests demonstrate partial fills, gaps, insufficient cash, limit breaches and a stop that survives restart. Unexplained ledger differences block new orders.

### M7 · Weeks 15–16 · Operations and learning

- [x] Finish the overview, evidence viewer, strategy comparison, decision journal, exposure, paper orders and API spend screens. Show data freshness and paper mode prominently.
- [x] Schedule ingestion after each synthetic session, then validation, screening, scripted review, risk checks and queuing. Simulate against the next eligible session. Reconcile before the next cycle.
- [x] Connect alerts for missing data, cost limits, failed jobs and ledger mismatches. Back up PostgreSQL, raw files and configuration. Restore into an empty database and replay a stored day.
- [ ] Restore to a clean machine from a separate device. Replay a stored day, match the ledger and record elapsed recovery time.
- [x] Generate a weekly Astra review of missed opportunities, errors and costs. Store proposed changes in a separate experiment queue. Require regression tests and approval for promotion.

The [M7 operations guide](docs/M7-operations.md) documents the local rehearsal, manual activation, retry policy, incident handling and recovery procedure. A separate clean-machine exercise with an off-device archive remains a deployment check.

**Pass when** five consecutive replay sessions complete unattended, a deliberately failed session recovers without duplicate trades, and the restored ledger matches the original.

### M8 · Week 17 onward · Synthetic forward paper trial

The [Trial Center guide](docs/M8-forward-trial.md) covers the implemented workflow and the isolated verification rehearsal. The formal operator trial and its final decision remain separate milestones.

- [x] Implement paired accounts, forward snapshots, automated and manual processing, isolated weekly experiments, comparison reports and operator controls.
- [x] Rehearse 60 sessions on disposable accounts and verify paired rollback, recovery and 12 weekly reviews.
- [ ] Obtain operator approval, complete the formal trial and record the decision.

Run the baseline and scripted Astra strategy side by side for at least 60 synthetic trading sessions with identical starting cash, costs, timestamps and risk limits. Freeze each strategy version. Reveal fresh synthetic inputs one session at a time, keeping the M5 final period separate. Log every eligible day, including abstentions and outages.

| Weekly review | Release criterion |
|---|---|
| Reliability | Every session reconciled or explicitly halted. Zero duplicate fills and zero unresolved cash discrepancies. |
| Evidence | Every proposal links to timestamped inputs, model output, strategy version and risk decision. |
| Cost | Test limits using simulated charges. Report them separately from actual provider spend, which stays at zero. |
| Value | Compare net results, drawdown, turnover and blocked errors on fixtures. Use the results to assess operational behavior only. |
| Decision | Continue, revise or retire. Extend the trial when evidence is weak. No automatic promotion to live trading. |

### M5.5 · After M8 · Real data and infrastructure

The [implementation and operator checklist](docs/M5.5-real-workspace.md) separates local rehearsal from the live evidence required below. The existing M8 decision and trial remain independent.

- [ ] Connect Supabase, apply the migrations and verify access controls. Keep local PostgreSQL for development and isolate synthetic records from real data.
- [ ] Confirm provider permissions, then load daily open, high, low, close and volume history for the initial 10 NSE stocks. Include the trading calendar and corporate actions. Schedule daily updates.
- [ ] Check extraction, units, calculations and page references against permitted real issuer filings. Flag or withhold discrepancies.
- [ ] Verify OpenAI account access, pricing, spending limits and processing rights before an operator-approved live research test. Compare committee results with the single-analyst baseline.

**Pass when** a permitted dataset supports a reproducible screen and backtest, each research figure traces to its source, and the approved model run records usage and cost. Keep M8 fixture results separate from any evaluation using real inputs.

## 3. Implementation reference

### Services and storage

Keep the first release in one repository with a web app, API and background worker. Use TypeScript, Tailwind and shadcn/ui for the interface. Use FastAPI, Pydantic and APScheduler for the backend. Add pgvector when source retrieval needs semantic search. Defer Valkey, MLflow and separate monitoring services until measured workload requires them.

| Entity | Required fields or invariant |
|---|---|
| instrument, membership | Stable ID, exchange, symbol, effective date range |
| bar, corporate_action | Instrument, session, source version, raw values, adjustment event |
| document, fact | Checksum, source URL, available_at, page, period, unit, value, revision |
| research_run, agent_call | Run ID, cutoff, input hashes, model, prompt version, usage, cost, status |
| strategy, experiment | Version, hypothesis, split dates, parameters, benchmark, result hash |
| proposal, risk_check | Evidence IDs, target weight, expiry, rule version, outcome, reason |
| paper_order, fill, ledger | Unique intent key, quantity, price, charges, timestamp, balanced postings |

Expose authenticated endpoints for POST /runs, GET /runs/{id}, GET /companies/{id}/evidence, POST /backtests, GET /portfolio, GET /audit/{id} and POST /paper/halt. Return a job ID for long tasks. Restrict halt and resume to the operator and audit both actions.

### Example Astra output for a synthetic test

```json
{
  "run_id": "demo-001",
  "instrument_id": "FIXTURE-01",
  "as_of": "2026-12-14T12:00:00Z",
  "decision": "NO_TRADE",
  "target_weight": 0,
  "evidence_ids": ["filing-07-page-42", "validation-09"],
  "reason": "The cash flow table has conflicting unit labels.",
  "reconsider_when": "A reviewer verifies the units against the original filing."
}
```

Validate every referenced ID against the run's evidence set. A no-trade decision leaves existing holdings unchanged. Ignore target weight for that action. Use a separate explicit exit intent to close an existing position.

### Rollout of the 20 Astra roles

| Activate | Roles | Trigger |
|---|---|---|
| M3–M4 | Fundamental analyst, devil’s advocate, chief investment officer | New evidence or material change |
| M4 | Market intelligence, technical analyst, valuation analyst | Screen passes and inputs are complete |
| M5 | Quant researcher, strategy developer, backtesting analyst | New experiment |
| M6 | Portfolio manager, risk analyst, execution analyst, compliance reviewer | Candidate portfolio changes |
| M7 | Performance analyst, learning reviewer | Weekly reconciliation |
| After source validation | News, sentiment, macroeconomic, forensic accounting and industry analysts | Relevant licensed data available |

These roles share a model and may repeat the same mistakes. Test their incremental value against a single prompt. Keep permissions and risk checks in application code.

### Astra cost test

Use the configurable model ID gpt-6.3-astra. Verify account access and pricing before the first paid run. At USD 8 per million input tokens and USD 40 per million output tokens, a packet using 10,000 input and 2,000 billable output tokens across all calls costs about USD 0.16. Five packets over 22 sessions cost USD 17.60. The estimate excludes extra tool charges, retries, taxes and data subscriptions.

Reserve a worst-case amount before each request using input size and a capped output allowance. Reconcile actual billable usage afterward. Persist reservations across retries and restarts. Stop new calls when either cap would be exceeded. Never treat a missing response as free.

## 4. Optional broker integration after M5.5

Plan a separate engineering release. Broker and regulatory review determine its schedule.

1. Confirm the broker's onboarding route, API permissions, applicable hosting and static IP requirements, order tagging, registration, order types and rate limits. Record the current rules and broker confirmation.
2. Start with read-only position reconciliation. Exercise the adapter in a sandbox, including disconnects and unknown order status. Query status before any retry.
3. Require human review of each consequential real-money proposal. Display instrument, quantity, price limits, costs, current exposure, supporting evidence and risk warnings. Bind approval to one expiring proposal. Changes invalidate approval.
4. Isolate broker credentials from Astra. Recheck risk and freshness after approval. Keep live submission disabled until explicitly authorized and tested. Provide independent cancellation and a return to paper mode.

## 5. First developer assignment

Implement M1 only. Provide a README with setup, migration, seed, test and demo commands. Include two synthetic instruments, one split, one missing price and one deliberately duplicated record. Show accepted and rejected rows on the dashboard. Deliver the test report and identify outstanding data permissions before starting M2.

## Reference links

- [OpenAI model catalogue and pricing](https://developers.openai.com/api/docs/models)
- [GPT-6.3 Astra model documentation](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
- [OpenAI usage policies, including human review](https://openai.com/policies/usage-policies/)
- [SEBI retail algorithmic trading implementation timeline](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1759232056254.pdf)
- [NSE retail algorithmic trading FAQ](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail%20Algo_03112025_NSE.pdf)

Recheck these references and subsequent exchange notices before live deployment.
