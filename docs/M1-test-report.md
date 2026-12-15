# M1 verification | 15 December 2026

Windows x64, Python 3.14.6, Node 26.3.1, PostgreSQL 17 from @embedded-postgres/windows-x64 17.12.0-beta.19, Next.js 16.5.1, headless Edge. Use the [README](../README.md) smoke command to reproduce.

| Check | Observed |
|---|---|
| Production bundle and TypeScript | npm run build passed. Packaged standalone server served dashboard and API proxy. |
| Setup | Generated settings in a temporary directory with simulated password entry. Verified password hash format, absence of plaintext operator password and matching DB settings. Git ignores .env, .local, .venv and node_modules. |
| Backend | 3 pytest cases passed. Validation detected duplicate and missing entries. Typed settings rejected live mode and remote model. Isolated Alembic upgrade and downgrade worked. |
| Session controls | Anonymous access and wrong password rejected. Missing custom header rejected. Sign-in and logout passed. |
| Worker recovery | Child exited with code 42 after uncommitted inserts. Zero price rows survived. Retry completed. Duplicate request key returned the same job. |
| Fixture | First import added 3 prices and 1 split. 1 duplicate and 1 missing price reported. Only AQ01 eligible. Replay added 0 prices and 0 actions. Original report unchanged. |
| Browser | 1 Playwright test passed. Signed in, inspected 5 validation rows, filtered missing AQ02, ran a new check, verified changed audit ID and zero new records, checked 375px viewport width and signed out. |
| Repeatability | Passed again from a clean copy of nonignored project files with staged dependencies and built web assets. Fresh disposable PostgreSQL cluster, API, scheduler, worker and web process. Browser blocked non-loopback requests and observed none. npm offline and pip no-index enabled. Test services stopped successfully. |

## Open verification

- Podman and Docker were unavailable here. Compose startup, container image builds and hosted CI remain unverified.
- Host networking was not physically disconnected. The smoke test restricts the browser and does not enforce an OS-wide network block. Repeat with external adapters disconnected for strict offline certification.
- Starlette issued a test-client deprecation warning for httpx. Node reported a console color environment warning. Neither failed a test.
- Git was initialized under the sandbox account. The Windows administrator account required a per-command safe.directory setting. No global trust changes were made.
- No production feeds, paid AI calls, real accounts or broker connections were used. See the [permission checklist](decisions/M1.md) before M2.
