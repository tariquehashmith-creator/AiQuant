# M2 | CSV workspace

Sign in and open **CSV workspace**. Choose **Load sample** to store the offline synthetic snapshot. **Template** downloads the same CSV. The M1 demo is separate and continues to use its original JSON file. No provider connection, external AI or scheduled market feed runs.

## Reproduce the checks

1. Expect four covered instrument-sessions out of five. AQ02 lacks a close on 14 December. AQ03 delists that day and creates no missing slot. The synthetic 11 December holiday creates no expected slots. These dates are fictional market examples.
2. The full-file validation panel flags the repeated AQ01 bar and the bar supplied for a holiday. AQ01 changes symbol from ASTER to ASTERNEW. A 2-for-1 split adjusts 482.40 to 241.2000 for research. The original 482.40 is retained. AQ02's cash dividend is shown separately.
3. Select **Historical reconstruction**, enter 10 December 2026 at 18:00 IST and apply. Only the first three slots appear. The research value returns to 482.4000 and the filing reference is report-v1. Clearing the cutoff and applying restores report-v2. **Recorded locally** rejects any cutoff before the snapshot was ingested.
4. Change report-v2 to report-v3 in a copy of the template. Expand **Import a permitted CSV**, select the file, fill in its source and confirm storage permission. Switch snapshots to compare the original and updated reports.

## File contract

A snapshot is self-contained. Include the full trading calendar and membership history for the period. The app cannot detect a day omitted from the calendar itself. Do not append incremental provider exports. Repeating identical UTF-8 bytes and provider metadata reuses the same snapshot ID. Different files or metadata produce separate versions. Stored bytes are checksummed with SHA-256. No raw contents are sent to a third party.

Use the exact [CSV header and examples](../fixtures/market.csv). Maximum 500,000 bytes and 2,000 records, with at most 5,000 instrument × session combinations. Leave unused columns empty. Use ISO timestamps with offsets for event_at and available_at. The second records first publication. The server records ingestion time separately. PostgreSQL stores instants in timestamptz and the UI uses Asia/Kolkata dates and times.

| kind | Required information beyond timestamps |
|---|---|
| session or holiday | One calendar entry per date. Use session close as event time. |
| member | Stable id and traded symbol. Membership starts on event date and ends before the optional end date (YYYY-MM-DD). For a rename, end the prior interval and start another using the same ID. |
| delist | Stable id. Effective from event date onward. |
| bar | id, symbol, raw INR close and whole-share volume. Match the session close timestamp. Publication more than 24 hours later is treated as stale in this first version. |
| split | id and value as new shares per old share. Prior closes divide by ratios effective and public by the cutoff. |
| dividend | id and value as INR per share. No dividend reinvestment or total return adjustment. |
| filing | id and value as a reference token. Revisions share the same instrument and event instant with different publication times. Use a new snapshot for corrections. PDF extraction belongs to M3. |

Quarantine excludes duplicate rows, conflicting entries, wrong symbols, off-calendar bars and invalid values. A missing price remains an empty cell and cannot contribute to adjusted prices. Structural errors reject the file. Validation describes the whole snapshot, including rows outside a historical cutoff. A reconstruction is for inspection only. It must not enter the forward ledger.

## Source permissions

Provider terms, retention, cost, refresh schedule and permitted uses are operator declarations. Local retention is indefinite. Only upload files permitted for that use. Do not include passwords, account data or API keys in the file or metadata. Marking automation or external AI as allowed does not enable either. Commercial permissions, real calendar completeness and external provider integration remain unverified. See [the permission checklist](decisions/M1.md).

## API

Authenticated GET /market/sample downloads the fixture. POST /market accepts content and provider (see apps/api/market.py). GET /market lists snapshots. GET /market/{id} accepts optional cutoff with offset and historical=true for reconstruction. Browser routes use the /api prefix and the existing operator session.

## M2 test report · 15 December 2026

The production Next.js build passed. Seven pytest cases and one Edge walkthrough passed using an isolated PostgreSQL 17 cluster and ports 3011, 8011 and 55433. Run `.venv/Scripts/python infra/windows.py --smoke` from the project root to reproduce.

The migration test upgraded a populated M1 schema and preserved all three bars and the original report. Tests checked source checksums, denied storage, identical replay, correction history, time cutoffs, delayed publication, conflicts, holidays, corporate actions, symbol changes, delisting and missing prices. Edge loaded the sample, filtered the coverage table at 375px, reconstructed the first filing, uploaded a corrected file through the file picker and reopened the prior snapshot. No external page requests were observed.

The existing operator database was not migrated during testing. The normal launcher applies migration 002 on startup. Podman and real provider data remain untested. The existing Starlette test-client deprecation warning remains.
