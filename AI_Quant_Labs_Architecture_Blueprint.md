# AI Quant Labs | Production architecture and delivery plan

15 December 2026 · v1.0 · Proposed for operator approval · Paper trading only

Companion to the [development roadmap](AI_Quant_Labs_Development_Roadmap.md). The local paper milestones run in the order M6 → M7 → M8. M5.5 follows M8.

## 1. What we are building

One operator can select an NSE company and a historical cutoff, inspect what was known, read a cited research note and follow any resulting paper order through approval, risk checks, simulated execution and reconciliation. The first useful release ends at the cited note. A later forward trial compares approved strategies under identical constraints.

### Agreed language

- **AI Quant Labs** is a personal quantitative research platform for Indian equities.
- **Committee** means specialized roles that may share a model. Agreement between roles is not independent evidence.
- **Autonomy** covers unattended research and simulated execution inside approved limits.
- **Learning** produces versioned experiments for review. It cannot change an active strategy.
- **Production readiness** means reproducible installation, authenticated access, traceable decisions, tested recovery and a path to cloud hosting.

### Decisions confirmed

| # | Choice | Why it matters |
|---|---|---|
| 1 | Start with permitted free sources | Measure coverage and delays before paying for missing capabilities. |
| 2 | Local scheduled operation | Keep costs low and account explicitly for PC downtime. |
| 3 | OpenAI first, replaceable adapter | Keep model IDs, API formats and pricing outside business logic. |
| 4 | Modular monolith and separate workers | Share transactions and contracts while isolating slow workloads. |
| 5 | Adaptive committee | Add roles only when they improve a measured outcome within budget. |
| 6 | Progressive hybrid strategy lab | Establish reproducible baselines before automating experiments. |
| 7 | Automatic recovery | Resume clean sessions and escalate unresolved discrepancies. |
| 8 | Hybrid professional dashboard | Combine dense analytics, research and operator controls. |
| 9 | Progressive assistant | Establish citation quality before adding actions. |
| 10 | Semi-autonomous paper trading | Approve each strategy version and its limits once. Routine compliant paper orders run automatically. Exceptions go to the operator. |

### Planning assumptions and dependencies

Use local PostgreSQL, synthetic sessions and scripted research through M8. Preserve long-only whole shares, ₹10,00,000 virtual starting cash per trial portfolio, end-of-day decisions, weekly rebalancing and next-session simulation. The 10 liquid NSE cash equities enter in M5.5. The operator must approve actual instruments, strategy versions and limits before activation. No broker connection or live order path is in scope.

The schedule assumes one experienced full-time developer. Hardware capacity, scheduled data rights, report access, model availability and pricing remain unverified. Treat Astra as a configurable research role until a supported model ID and account access are confirmed. No paid call is needed for M1. If permissions are missing, demonstrate with labelled fixtures and keep the affected release gate open.

## 2. System boundaries and stack

```mermaid
flowchart TD
  UI[Next.js operator dashboard] --> API[FastAPI modular application]
  API --> DB[(PostgreSQL)]
  S[Single scheduler] --> DB
  DB --> W[Python worker processes]
  W --> I[Ingestion and validation]
  I --> F[Immutable source files and Parquet]
  I --> DB
  F --> Q[DuckDB and simulation]
  W --> Q
  W --> R[Research and model gateway]
  R --> O[OpenAI adapter]
  R --> P[Recorded proposal]
  P --> V[Approval and deterministic risk checks]
  V --> E[Paper execution and reconciliation]
  E --> DB
  Q --> DB
```

| Layer | Selected tools and ownership |
|---|---|
| Web | Next.js, TypeScript, Tailwind, shadcn/ui. Server-backed views and a same-origin API. No model or database credentials in the browser. |
| Application | FastAPI, Pydantic, SQLAlchemy and Alembic. Modules own their writes and expose typed application services. Generate TypeScript types from OpenAPI. |
| Jobs | One APScheduler process creates durable PostgreSQL jobs. Workers claim leases, heartbeat and retry transient errors with bounded backoff. Separate queues for time-sensitive operations and heavy research. |
| Storage | PostgreSQL owns operational state and accounting. Checksummed source files hold originals. Parquet snapshots and DuckDB support repeatable analytics. Backtrader uses the same cost and fill rules as the paper simulator. |
| Research | pdfplumber initially, PaddleOCR for scans, Docling if extraction tests justify it. OpenAI Responses adapter first. LangGraph coordinates bounded workflows from M4. |
| Runtime | Podman Compose on the local machine, pinned dependencies and persistent volumes. Defer extra services and vector search until workload measurements justify them. |

### Proposed repository

```text
apps/web/                     dashboard and assistant
apps/api/                     HTTP routes, auth and composition
packages/core/                Python domain modules and adapters
  market/ evidence/ research/ strategies/ simulation/
  portfolio/ risk/ execution/ ledger/ audit/
packages/contracts/           schemas, generated clients and examples
workers/                      scheduler, job handlers and recovery
migrations/                   versioned PostgreSQL migrations
fixtures/                     synthetic inputs and expected results
tests/                        unit, integration, contract, browser and replay
infra/                        container definitions and Compose
docs/runbooks/                 startup, halt, backup, restore and incident response
docs/decisions/                architecture and operator decisions
```

Keep real data, credentials and backups outside Git. Use named volumes or configured storage paths. Workers call the same core services as the API. Only the ledger module posts accounting entries. Research has no execution capability.

### API contracts

Authenticate all business routes. POST /runs and POST /backtests return a job ID and accept an idempotency key. Reusing a key with a different payload fails. GET /runs/{id} returns status, cutoff and audit links. GET /companies/{id}/evidence accepts an as-of cutoff. GET /portfolio and GET /audit/{id} expose reconciled balances and provenance. POST /strategies/{id}/approve binds an immutable version and limits to a portfolio. POST /paper/halt and POST /paper/resume are operator-only, audited commands. Resume rechecks all blocking conditions.

## 3. Data model and evidence

| Relationship | Required invariant |
|---|---|
| provider → source_snapshot → document or bar_revision | Record permissions, checksum, retrieval time, parser version and immutable source location. Deduplicate identical imports while retaining each attempt. |
| instrument → symbol_history, membership, bar_revision, corporate_action | Stable instrument ID, dated symbol and universe intervals, exchange calendar and session. Preserve original and corrected records. |
| document → fact_revision → evidence_set_item | Page, table, period, currency, scale, reporting basis, normalized value and validation status. Each evidence set freezes exact revision IDs. |
| research_run → evidence_set, agent_call → proposal | Cutoff, run mode, prompt, model, input hash, response, usage, expiry and abstention reason. Store permitted audit artifacts separately from logs. |
| strategy → strategy_version → experiment or approval | Immutable parameters, hypothesis, code and dataset hashes, time splits, benchmark and result. Approval binds portfolio, version, rule set, operator and effective period. |
| proposal → risk_check → paper_order → fill → ledger_transaction → posting | Persist vetoes. Enforce unique intent and fill keys. Balance postings per transaction. Derive positions and cash from the ledger. |
| portfolio → reservation, reconciliation, halt_event | Isolate trial accounts. Persist open commitments, discrepancies, stop reason and operator resolution. |
| job → attempt → audit_event | Unique logical job per scheduled task, session and scope. Track lease, retries, reason and correlation ID. Keep run attempts distinct from business intents. |
| budget_period → spend_reservation → agent_call | Reserve daily and monthly capacity atomically. Track unknown charges until reconciled. |

Use UTC instants and Asia/Kolkata for display and session labels. Use exact decimal arithmetic and explicit rounding rules for monetary values. Store settled INR amounts to the paise, with separate USD cost accounting at sufficient precision for token usage.

### Data pipeline

1. Record permitted automation, retention, redistribution and external AI processing separately per source. Begin with manual CSV and approved reports. Enable scheduled adapters only after documenting permission.
2. Save raw bytes and checksum before parsing. Validate identity, calendar, freshness, duplicates, price ranges, units and corporate actions. Expose quarantine reasons and coverage by session.
3. Record event time, first public availability and ingestion time separately. Forward runs use only approved revisions available publicly and ingested by the cutoff. Historical reconstruction may use later imports with provable publication dates and must carry a reconstruction label. Exclude uncertain timestamps from verified tests.
4. Keep raw execution prices separate from adjusted research series. Apply only adjustments known by the cutoff. Use point-in-time membership and symbol mappings. Pin snapshot hashes for replay.
5. Preserve source pages and calculation inputs for every displayed number. Withhold conflicting facts. Show insufficient evidence when sources cannot support a conclusion.

## 4. Research, committee and assistant

The gateway accepts a typed task, permitted evidence IDs, output schema and token ceiling. Validate citations against the frozen evidence set and recompute numerical claims. Record returned explanations, disagreements and uncertainty. Treat documents and model output as untrusted input. Cache by evidence, cutoff, role, model, prompt, schema and relevant strategy version. Replay uses recorded outputs with zero network calls.

Reserve worst-case spend against both proposed limits of USD 2 per day and USD 50 per calendar month before each billable attempt. Use Asia/Kolkata budget boundaries as a proposed default. Reconcile actual usage, retain uncertain reservations and block calls when pricing or capacity is unknown. Only the operator can raise caps.

| Earliest stage | Roles | Activation |
|---|---|---|
| M3–M4 | 1 Fundamental analyst, 2 Devil’s advocate, 3 Chief investment officer | Begin with one cited analyst note. Add challenge and synthesis against a single-prompt benchmark. |
| M4 | 4 Market intelligence analyst, 5 Technical analyst, 6 Valuation analyst | Screen passes and required inputs exist. |
| M5 | 7 Quant researcher, 8 Strategy developer, 9 Backtesting analyst | A versioned experiment is requested. |
| M6 | 10 Portfolio manager, 11 Risk analyst, 12 Execution analyst, 13 Compliance reviewer | Explain proposed changes and flag concerns. Application code enforces every limit. |
| M7 | 14 Performance analyst, 15 Learning reviewer | Reconciled weekly review produces experiment drafts. |
| After source validation | 16 News analyst, 17 Sentiment analyst, 18 Macroeconomic analyst, 19 Forensic accounting analyst, 20 Industry analyst | Only when relevant sources, permissions and evaluation results support the role. |

Start with up to five candidates per day. Compare citation accuracy, unsupported claims, missed contradictions, abstentions, latency and cost on the same labelled inputs. Promote a role only after recording an improvement and its cost. A timeout, invalid response, missing evidence or exhausted budget puts the affected AI decision on hold. Reconciliation and emergency controls continue.

**Assistant progression.** M3 provides read-only cited answers. M4–M5 add bounded screeners, backtests and draft strategies. M7 adds proposed schedules and portfolio changes requiring explicit operator confirmation. Assistant requests cannot approve strategies, alter limits, clear stops or submit orders. Routine approved strategy execution follows its own scheduled path.

## 5. Strategy laboratory and execution

Start with cash and same-universe equal weight as comparisons. Add the roadmap’s 60-session momentum example as a separate reproducible strategy. Freeze the exact selection, sizing, holiday and tie-breaking rules before testing. Progress from predefined rules to operator drafts, AI-assisted drafts and bounded hypothesis generation. Validate a restricted schema for universe, features, entry, exit, holding period and sizing. Reject executable model output.

Use chronological development, walk-forward and untouched final periods. Record failed trials, rejected fills, turnover, drawdown, exposure, volatility, net returns and cost sensitivity at twice normal friction. Apply versioned fees, taxes, spread, slippage, cash constraints and corporate actions. Label current-membership-only studies exploratory. Keep retrospective model commentary separate from forward evidence.

### Approval and order lifecycle

1. The operator approves a frozen strategy version, portfolio, universe, schedule, allowed actions and risk policy. A material change creates a new version requiring approval. Revocation blocks new orders and triggers review of outstanding intents.
2. On an eligible session, save inputs and proposals before the next execution window. NO_TRADE leaves holdings unchanged. Only an explicit exit can close a holding. Python calculates quantities independently.
3. Check active approval, reconciliation, emergency stop, data freshness, cash, whole shares, expiry and exposure including pending reservations. Proposed simulation limits are 10% per issuer and 25% per sector. Leave unused cash idle. A 2% daily equity loss or 8% drawdown blocks new exposure pending review. These parameters require operator approval before activation.
4. In one database transaction lock portfolio state, recheck limits, reserve cash or shares and insert a unique intent keyed by portfolio, strategy version, rebalance session, instrument and intent sequence. Retries reuse the key. Persist rejected checks and reasons.
5. Queue eligible orders for the next eligible open. Never fill a close-derived signal at that close. Recheck expiry, stop, gap price, cash and exposure at simulation. Record partial fills, completion, rejection, cancellation or expiry. Release unused reservations. Post each fill and its balanced ledger entries atomically.
6. Reconcile every session. Any unexplained difference blocks new orders. Notify the operator and require explicit resolution and resume after a hard stop. Ordinary compliant rebalances require no additional approval.

**Example.** A Friday close produces an approved intent for Monday. If Monday is a holiday, use the next eligible session within expiry. If the PC misses that execution window, the proposed conservative default is to expire the unfilled intent, log a missed opportunity and reassess with fresh evidence. A later reconstruction stays outside the forward ledger.

## 6. Dashboard and operator safety

Use a dark-first, desktop-first responsive layout with a light option, collapsible navigation and a contextual assistant panel. Persist paper mode, session date, data freshness, job health, budget and emergency stop in the header. Show text labels alongside status colors. Record reusable patterns in ui-registry.md after the first UI.

| Workspace | Primary operator task |
|---|---|
| Overview and markets | Check coverage, watchlist, accepted and rejected rows, portfolio value and unresolved exceptions. |
| Research and committee | Select company and cutoff, inspect source pages, compare conflicting claims, see costs and reasons for abstention. |
| Strategies and experiments | Compare versions, benchmarks, assumptions and failures. Approve a specific version and policy. |
| Portfolio, risk and orders | Inspect holdings, reservations, proposed weights, limits, vetoes, fills and reconciliation. |
| Journal and operations | Follow one audit ID across evidence, proposal, checks and postings. Inspect jobs, spending, recovery and settings. |

Bind local services to loopback and keep database ports private. Use one authenticated operator, hashed password, expiring server-side sessions, protected cookies and anti-forgery checks on writes. Require fresh authentication for limit increases and resume. Separate worker and web database permissions. Restrict file parsing to isolated workers with size and time bounds. Keep secrets, account details and document text out of logs. Store permitted evidence with restricted access and retention rules. Exclude credentials from backups of configuration and document separate secret restoration.

## 7. Operations, recovery and deployment

**Daily cycle.** After the exchange close, validate the calendar and feed, settle any eligible previously queued simulation using that session’s recorded market data, reconcile, screen, research and queue future intents on eligible days. Record both processing and simulated market timestamps. A newly created proposal can never consume an already observed open. Weekly reviews create experiments only.

**Restart.** Start Compose with the local runtime, acquire the scheduler lock, inspect durable checkpoints and expired leases, enumerate missed sessions, backfill permitted data and quarantine anomalies. Reconcile existing postings, expire missed intents and refresh stale evidence. Resume automatically only if approvals, freshness, ledger and stop checks pass. Preserve all missed days, outages and abstentions in trial reporting.

**Operations.** Track last successful session, queue age, stale inputs, retries, AI usage, pending reservations, duplicate attempts and reconciliation differences. Send local alerts and maintain an in-app incident queue. The emergency stop persists across restarts and prevents new execution while monitoring remains available.

**Recovery targets proposed for testing.** Back up PostgreSQL, source files, manifests and non-secret configuration after each completed session and before schema changes. Keep encrypted copies on a separate device. Aim to lose at most one session and restore within four hours. Restore to a clean environment and match ledger balances, snapshot checksums and replay hashes before declaring readiness. If state is uncertain, halt for operator review.

**Deployment.** Run offline fixture tests in CI, build pinned images, back up, apply migrations, start services, check readiness and run a synthetic smoke test. Rehearse rollback with a compatible prior image or restore the pre-migration backup. Cloud migration later requires private networking, TLS, managed secrets, storage migration, licensing review and a single active scheduler during cutover.

## 8. Revised delivery roadmap

Every milestone includes a runnable demo, reproducible test results, setup notes and a decision log. Dates are estimates. A failed gate delays dependent work.

| Phase | Delivery | Exit gate |
|---|---|---|
| M1 · Weeks 1–2 | Local authenticated dashboard, API, database, scheduler, worker and synthetic screen | Clean offline demo after dependencies are staged. Reimport adds zero duplicates. Audit ID resolves end to end. |
| M2 · Weeks 3–4 | Source permissions, CSV ingestion, coverage, snapshots and point-in-time data | Holiday, missing session, split, rename and filing correction fixtures pass. Prove earlier evidence remains unchanged. |
| M3 · Weeks 5–6 | First usable company research page, cited analyst and read-only assistant | At least 48 of 50 labelled figures across five reports match exactly. Flag or withhold all mismatches. Every displayed number is traceable. Malicious PDF cannot trigger writes. |
| M4 · Weeks 7–8 | Local screens, adaptive debate, cost controls and replay | Invalid evidence, model failure or exhausted budget blocks the affected proposal. Saved runs replay without API calls. Record comparison with one prompt. |
| M5 · Weeks 9–11 | [Local strategy lab](docs/M5-strategy-lab.md) with versioned rules and costs, synthetic Parquet history, DuckDB, Backtrader, a paise ledger and two PostgreSQL worker slots. Scripted agents explore development data only. | Reconcile cash, holdings and fees to the paise. Future data changes cannot affect earlier signals. No same-close fills. Freeze one final evaluation per version. |
| M6 · Weeks 12–14 | [Paper portfolio](docs/M6-paper.md) with operator approvals, deterministic risk checks, simulated orders and a balanced ledger | Test expired approval, duplicate session events, crashes, partial fills, gaps, stops and mismatches. One intent creates at most one order. |
| M7 · Weeks 15–16 | [Operations center](docs/M7-operations.md), opt-in schedules, scripted review, experiment queue and encrypted recovery | Five unattended replay sessions, one injected failure without duplicate trades and a clean restore with matching ledger. |
| M8 · Week 17 onward | At least 60 fresh synthetic sessions comparing frozen baseline and scripted Astra portfolios, separate from the M5 holdout | Identical starting cash, costs, timing and limits. Record every session. Zero duplicate fills, unresolved discrepancies or paid calls. Review evidence, reliability, simulated costs and comparative results weekly. |
| M5.5 · After M8 | Connect Supabase, permitted market data, real issuer filings and approved live OpenAI research. | Reproduce screening and backtesting on permitted data, verify source citations and reconcile model usage and cost separately from synthetic trials. |

The M8 trial informs a continue, revise or retire decision about operations. It cannot establish profitability or real model quality. Broker integration requires a separate design and approval.

The [M8 implementation](docs/M8-forward-trial.md) commits both M6 accounts, one shared market snapshot, paired metrics and decision evidence in a single transaction. Migration 008 keeps snapshots and metrics inside immutable trial session rows. It reuses paper orders and session reviews for decisions, M7 candidate records for isolated experiments, and the trial row for the frozen configuration and final evaluation. An operator can also choose to extend evidence collection with a separately approved trial.

## 9. M1 implementation plan for approval

| Order | Work | Verification |
|---|---|---|
| 1 | Initialize Git, preserve existing documents and skills, add ignore rules, repository layout, dependency locks and sample settings. | Confirm no secrets or local data are tracked. Document supported runtime and offline prerequisites. |
| 2 | Compose web, API, PostgreSQL, scheduler and worker. Add authenticated operator setup, health checks, typed paper-only settings and a fake model adapter. | Start from a clean database. Verify anonymous business requests fail and external calls are disabled. |
| 3 | Add migrations for instruments, sessions, import attempts, raw snapshots, bars, corporate actions, validation results, jobs, runs and audit events. | Apply migrations to an empty DB, verify uniqueness and rehearse rollback on disposable data. |
| 4 | Seed two synthetic instruments and two sessions. Provide four expected price slots, three valid rows, one duplicate row and one absent slot. Record one split separately. | First pass accepts three prices, rejects one duplicate, flags one missing slot and stores one split. Exact replay adds zero prices or actions. Preserve the original report. |
| 5 | Queue a deterministic latest-session coverage screen. Display accepted rows, exclusions, reasons and audit trail. | Place the missing slot on the second instrument’s latest session. Only the first instrument qualifies. A retry returns the same business result. |
| 6 | Add unit, database, API and browser tests, offline CI demo, README, runbook, test report and data permissions checklist. | Restart a worker mid-import, submit a duplicate job and verify one committed result. Repeat on a clean checkout with network disabled after staging images and dependencies. |

The README must provide the exact setup, migration, seed, test, demo, shutdown and reset commands once implemented. M1 ends with a review of missing data rights, installation evidence and test failures. Paid calls, production feeds, broker credentials and subsequent milestones are outside M1.

**Approval requested** — authorize M1 only. This document records a design proposal. No software has been implemented or tested.
