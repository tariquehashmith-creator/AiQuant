# AI Quant Labs | M1–M8

Local paper-only operations dashboard, manual CSV workspace, cited company research, synthetic stock screener, strategy lab, paper portfolio and paired forward trials. Paid research and external data access start disabled.

**M5.5** adds a separate [real-data workspace](http://127.0.0.1:3001/real). Follow the [setup and validation guide](docs/M5.5-real-workspace.md) for Supabase, manual source review, scheduled inbox imports, research costs and recovery. The local installation works without provider credentials. The smoke suite uses a second disposable database. Live acceptance is pending.

**Upgrading from M7** — Stop the previous launcher with Ctrl+C, preserve local settings and the recovery key, and run `npm.cmd run build --prefix apps/web` when updating from source. Restart **Start AI Quant Labs.cmd** to back up the existing database and apply migration 008. Open [Trial Center](http://127.0.0.1:3001/trials) to review the two frozen strategies. Installing the update keeps existing accounts separate and starts no trial. See the [M8 forward trial guide](docs/M8-forward-trial.md) for the simulated calendar, approvals, scorecard and reporting.

**Upgrading from M6** — Stop the older launcher with Ctrl+C and preserve the stopped database and paired private settings. On an existing installation, follow the staging commands below to update dependencies and rebuild if needed. Read the [M7 operations and recovery guide](docs/M7-operations.md) before choosing a backup directory and separate key location. Restart **Start AI Quant Labs.cmd** to create an encrypted pre-migration backup and apply migration 007. Existing paper accounts stay manual. Open [Automation](http://127.0.0.1:3001/operations#automation) to select a schedule and explicitly enable optional scripted review or weekly research.

**Upgrading from M5** — Stop the launcher with Ctrl+C. Back up the stopped local database and keep its paired .env private. Rebuild the web app when updating from source. Restart **Start AI Quant Labs.cmd** to apply migration 006. Open [Paper portfolio](http://127.0.0.1:3001/paper) to review the synthetic mandate. Approval and each session advance are manual. See the [M6 walkthrough](docs/M6-paper.md) for controls, assumptions and recovery.

**Upgrading from M4** — Stop the launcher with Ctrl+C and back up the stopped database and paired .env privately. Update Python and web dependencies and build with the staging commands below. Start **Start AI Quant Labs.cmd** to apply migration 005. Open [Strategy lab](http://127.0.0.1:3001/lab), choose **Use momentum baseline**, then **Run backtest**. The [M5 guide](docs/M5-strategy-lab.md) covers the simulation, research workflow and protected final period.

**Upgrading from M3** — Stop the launcher and back up the stopped database. Install the updated Python requirements and rebuild the web app using the staging commands below if using a fresh copy. The Windows launcher applies migration 004. Sign in and open [Stock screener](http://127.0.0.1:3001/screener). Choose **Run full screen** or open a saved run from **Decision journal**. See [the M4 guide](docs/M4-screening.md) for an example, profile rules, scheduling and recovery.

**Upgrading from M2** — Stop the current launcher with Ctrl+C. This workspace already has the new packages and production build. Start **Start AI Quant Labs.cmd** again, sign in and open [Company research](http://127.0.0.1:3001/research). Select **Load five samples** and **Generate local note**. The normal launcher applies migration 003 and keeps your operator credentials. For a fresh checkout or unstaged copy install requirements and rebuild using the commands below. See [the M3 research guide and test report](docs/M3-research.md).

**Upgrading from M1** — Stop the original launcher with Ctrl+C and start it again. Keep your existing .env and database. The launcher applies migration 002. Sign in, open [CSV workspace](http://127.0.0.1:3001/market) and choose **Load sample**. See the [CSV guide](docs/M2-market-data.md) for permissions, historical cutoffs and expected results.

## Windows quick start

This workspace already has the staged dependencies. Double-click **Start AI Quant Labs.cmd** or run this in PowerShell at the repository root.

```powershell
.\.venv\Scripts\python.exe infra/windows.py
```

Choose a private operator password on first run. Use 12–256 characters. Wait for the launcher to print the address, then open [the dashboard](http://127.0.0.1:3001) and sign in. Keep the terminal open. Stop with Ctrl+C. The launcher creates .env only when missing, initializes a local PostgreSQL cluster, migrates it, starts the API, scheduler, worker and packaged web server. Ports 3001, 8000 and 55432 must be available. If the dashboard port is occupied, append `--port 3010` and use the printed address. PostgreSQL must run as an ordinary local user. Keep the workspace private.

The scheduler automatically seeds the current Kolkata day's demo. Expect three accepted prices, one duplicate, one missing price and one split. AQ01 qualifies for the 14 December 2026 screen. AQ02 has no close that day. Select **Run check** to replay. The counts of *new* prices and actions should both be zero. Choose the previous run from history to review its original audit ID and counts.

## Stage a clean Windows x64 workspace

Use Python 3.14, Node 24 or 26 with npm, and Edge for browser tests. Staging downloads dependencies. Run at the root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix apps/web
npm.cmd install --prefix .local --save-exact @embedded-postgres/windows-x64@17.12.0-beta.19
$env:NEXT_TELEMETRY_DISABLED="1"
npm.cmd run build --prefix apps/web
```

The disposable demo uses ports 3011, 8011 and 55433, creates a temporary operator and database, applies migrations, runs pytest and Edge, and tears down its services. No personal password required. After staging you can disconnect external networking while leaving loopback available.

```powershell
.\.venv\Scripts\python.exe infra/windows.py --smoke
```

For individual operations in another terminal while the persistent Windows demo is running, use

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m workers.main seed
.\.venv\Scripts\python.exe -m pytest tests -q
```

## Podman Compose alternative

Requires running Podman, a Compose provider with health and completion dependencies, and Python for interactive credential setup. Skip setup if you already have a generated .env. Never use the placeholder example values. Do not start Windows and Compose simultaneously.

```powershell
python setup.py
podman compose pull db
podman compose build api web
podman compose up -d --no-build
podman compose ps
```

The migration service should exit successfully. Open the same dashboard URL. Explicit commands for migration, daily seed, isolated backend tests and shutdown follow.

```powershell
podman compose run --rm migrate
podman compose run --rm --no-deps worker python -m workers.main seed
podman compose run --rm --no-deps api python -m pytest tests -q -p no:cacheprovider
podman compose down
```

Rebuild after changing source. Keep .env paired with the existing database. For a disposable Compose reset only, `podman compose down -v` destroys project volumes. For a reversible Windows reset see [the runbook](docs/runbooks/M1.md).

## Verification and scope

- [M1 test report](docs/M1-test-report.md)
- [Decisions and outstanding data permissions](docs/decisions/M1.md)
- [API contract](packages/contracts/README.md)
- [Architecture](AI_Quant_Labs_Architecture_Blueprint.md) and [roadmap](AI_Quant_Labs_Development_Roadmap.md)

If Git reports sandbox ownership at this specific workspace, use `git -c safe.directory=D:/Test/AIQuant status` after verifying the directory belongs to this project. No global Git trust settings are needed.
