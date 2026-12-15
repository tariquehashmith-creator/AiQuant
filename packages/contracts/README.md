# M1 contracts

All business calls use the HttpOnly quant_session cookie. POST also requires X-Quant set to 1. The browser uses the same-origin /api prefix. POST /login accepts a JSON password field. POST /logout revokes the session.

POST /runs accepts a UUID Idempotency-Key header and no parameters. It returns the job id. GET /runs lists the latest 30 jobs and live service names. GET /runs/{id} and GET /audit/{id} return the same immutable completed report with rows, events, source SHA-256, added price and split counts, and the coverage screen. Status is queued, complete or failed. An incomplete job has a null report. All timestamps include offsets. Fixtures use ISO session dates.

The M1 client declares types in apps/web/app/page.tsx. Contract examples are exercised by tests/test_m1.py. Generate shared OpenAPI types before adding M2 endpoints.
