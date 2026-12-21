# M7 · Local operations and learning

The control center connects the paper portfolio to an optional scheduler, scripted investment committee, weekly research, alerts and encrypted recovery. All sessions use synthetic prices and local PostgreSQL. No paid AI, market feed, broker, email or Telegram connection is needed. M8 will conduct its own forward trial before the deferred M5.5 integrations.

## Start or upgrade

1. Stop an older launcher with Ctrl+C. Keep the paired database and private settings together. On a fresh checkout, follow the [Windows staging instructions](../README.md). Rebuild the dashboard when updating from source.
2. Before starting, optionally set `AIQUANT_BACKUP_DIR` and `AIQUANT_RECOVERY_KEY_FILE` to private, absolute paths in the launcher environment or local .env. Choose a separate storage device for archives and a separate protected location for the key. The defaults are `.local/recovery/` and `.local/recovery.key`. The first archive creates the key. Preserve an offline copy of the key separately. A lost key makes encrypted backups unusable.
3. Restart **Start AI Quant Labs.cmd**. The standard launcher backs up an existing application schema before upgrading to 007. It leaves existing portfolios in manual mode. The one-time migration archive is in the backup directory. It predates the application backup journal.
4. Open [Overview](http://127.0.0.1:3001/). The sidebar connects the existing coverage, imports, company evidence, screener, committee, laboratory and portfolio screens. The top bar selects a portfolio, searches the paper universe, switches theme, opens Astra and stops the selected portfolio. The status strip distinguishes the synthetic date from system time and reports service health and simulated spend.
5. Use [Portfolios](http://127.0.0.1:3001/paper) to review and explicitly approve a separate trial account if needed. See the [M6 mandate](M6-paper.md). Approval alone never starts a schedule.

## Run a five-session demonstration

Select the account, then open [Automation](http://127.0.0.1:3001/operations#automation). Choose **Accelerated**, set one minute and opt into the scripted committee and weekly experiments if desired. Enter the operator password and choose **Start automation**. Keep the PC and local services running. The tab may be closed for processing. Use **Pause automation** after five closes for a short demonstration. Accelerated mode otherwise continues until paused, blocked or the mandate ends.

| Mode | Timing and recovery |
| --- | --- |
| Manual | Advance one simulated weekday from the paper desk and choose an optional fault scenario. |
| Scheduled | The next weekday at the configured IST time, default 16:00. The scheduler checks every 15 seconds. A window missed by a full weekday interval is recorded as missed. Outstanding intents expire and no new orders are created from that missed session. |
| Accelerated | One new simulated weekday per interval, default one minute. The clock restarts from the recovered session to avoid a burst after downtime. |

Each recurring plan records the selected approval. Changing the mandate requires an explicit new schedule. Pause stops unattended advances. The emergency stop also cancels queued orders, preserves the halt through restart and pauses automation. Resume the portfolio separately through the M6 authenticated review, then reauthorize the schedule. Acknowledging a notification never changes risk permissions.

The worker uses the same account lock as manual commands. One database transaction settles prior intents at the next eligible open, records prices, ranks the same P01–P50 universe, applies the approved strategy, checks risk, reconciles the ledger and commits the daily summary. Only the close can create a new intent. The session is the durable checkpoint. A crash before commit rolls back the session. Retries use the same account and step, with 15- and 30-second delays before suspension on the third failure.

## Decisions, performance and costs

- **Watchlist** shows the latest synthetic ranks and sector assignments. Stars are personal bookmarks. The search box covers paper symbols and sectors. The earlier screener and company-research demonstrations retain their independent fixtures.
- **Job history** shows queue age, attempts, timing by stage, session results and committee decisions. **Portfolios → Sessions** contains the underlying evidence. **Overview** shows portfolio value, drawdown, cash and sector weights, the last daily change, alerts and top signals.
- **Committee v1** can approve an existing target, hold it, halve it or recommend an explicit exit for a held company with weak trailing momentum. It checks liquidity, momentum and sector rank. It cannot introduce a new instrument, increase a target, change the approved limits or authorize execution. Python applies the M6 risk and settlement rules. When research is unavailable or the simulated budget runs out, new recommendations are withheld. Monitoring and reconciliation continue.
- **Preferences** controls simulated expenditure, capped at 200 US cents per processing day and 5,000 per month in India. Each committee proposal consumes two simulated cents. The provider figure is the sum of actual recorded research charges. No provider is contacted by M7.
- **Astra** answers local questions about exposure, recent vetoes, costs, failures and research using the current portfolio and saved records. It is a read-only scripted panel. It links to the strategy builder for operator drafts.
- **Incidents** groups recurring notifications by cause and account. Critical events require acknowledgement before resolution. Desktop notifications use the browser notification API on Windows, require permission and an open signed-in tab, and can be filtered by severity. Email and Telegram remain disabled.

## Weekly learning

Every five completed synthetic sessions, the worker reconciles company contributions including fees to the change in equity. It records held signals and subsequent price changes, execution outcomes, exceptions and simulated costs. A held signal's price change is an observation and excludes hypothetical trading costs.

Enabling weekly research creates one bounded hypothesis per cycle, within the ten-candidate limit. Depending on the review, it tests concentration, trailing stops, momentum filtering or a slower rebalance. The existing M5 queue compares the variant and frozen momentum benchmark on the laboratory's separate development and walk-forward partitions using full robustness settings. Identical requests reuse existing reports. The protected final period stays closed. A laboratory result is a controlled proxy test, separate from portfolio performance in the P01–P50 simulation.

The **Learning center** displays test state and links to saved reports. Both periods must match their benchmark data, have an available score, avoid candidate warnings, match or improve score and avoid worse drawdown to allow shortlisting. A human decision requires fresh authentication and is recorded once. Shortlisting only marks a research candidate. It cannot replace any active strategy. Execution of a new strategy still requires a compatible version and separate explicit mandate.

## Backup, rehearsal and disaster recovery

The worker queues an encrypted application backup after every completed session. **System health → Back up now** requests an additional copy. Backups use a transactionally consistent PostgreSQL snapshot, including source bytes, immutable reports, orders, configuration tables and review evidence. The launcher excludes credentials, login sessions, transient health data and the recovery key. Each archive has a per-file hash manifest. The rotation keeps the latest available archive in each of seven daily, four weekly and three monthly buckets. Migration archives are kept separately. The default local folder cannot protect against loss of the entire machine.

**Test restore** loads an archive in a fresh disposable schema. It compares table contents, regenerates the last stored session for each account and verifies every posted fill, cash balance and holding before rolling back the rehearsal. Check the incident feed for the result. Recovery failures require investigation. To rehearse from the project root using the local environment, use the following command with the selected archive path.

```powershell
.\.venv\Scripts\python.exe -m packages.core.ops.recovery "PATH_TO_ARCHIVE.aqb"
```

For recovery on a clean host, install the same release and its pinned dependencies. Restore private settings and the recovery key separately. Point the process environment at a new empty PostgreSQL database and the matching key file. Leave all services stopped. Use the command above with `--apply`. The importer refuses a nonempty application schema. Restore review files from the separate evidence directory printed on success. Run migrations to head if restoring an older archive. Review positions, queued orders, budgets and the saved session before restarting. Automatic schedules come back paused. Previous login sessions do not transfer. Avoid running two schedulers against separate copies of a portfolio.

The recovery targets are at most one session lost and four hours to restore. Verify these on the deployment hardware and external backup device. The local smoke test alone cannot establish off-device disaster recovery.

## Verification on 21 December 2026

The local Windows production build, TypeScript and dependency checks, 52 Python tests and the Edge walkthrough passed. Edge exercised the earlier workflows, 375-pixel overview, desktop chart, scripted assistant, theme switch, accelerated start and pause, watchlist, backup history and pipeline monitor. Browser requests stayed on loopback.

The scheduler test advanced a controlled clock through five consecutive sessions, submitting duplicate ticks and interrupting the second session after a posting. Reconnecting and retrying produced one settlement per filled intent. Other tests covered missed windows, exhausted retries, budget limits and acknowledgement while halted. A separate five-session run generated one research candidate and executed four full development and walk-forward reports. The candidate qualified for review. The active mandate stayed unchanged.

The migration rehearsal upgraded a disposable 006 database and recovered the pre-migration archive. A fresh 007 database on the same host recovered matching balances and source bytes. Tests rejected damaged archives, verified the last synthetic session and reproduced the ledger after weekly experiments. No operator portfolio was activated. Off-device restoration, desktop notification delivery at the Windows system level, hosted CI and Podman remain unverified.
