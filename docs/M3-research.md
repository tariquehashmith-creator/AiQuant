# M3 | Company research

Start the Windows launcher after stopping your previous instance. It applies migration 003 without editing M1 or M2 records. Sign in, open **Company research** and choose **Load five samples**. The first sample is AQ01, annual consolidated, ending March 2026. It displays 20% growth and a calculation using the two revenue rows. These are fictional numbers.

Select **Generate local note**. Local rules choose observations without calling an AI service. The evidence explorer answers five fixed questions from the same formula library. Select a page number to inspect a rendered copy of the exact source page. Use the CSV snapshot selector to see the last five matching raw prices by instrument ID. Verify the identity of the issuer before comparing independently imported datasets. Prices are separate from the statement calculations.

## Upload and review

Use a PDF you have permission to retain indefinitely. Enter the instrument, first public timestamp in India time, and a short source and rights reference. Do not include credentials or confidential details. Source metadata is supplied by the operator. The service records a separate import time and SHA-256 checksum. Repeated uploads of the same file and metadata return the existing report. Corrected PDFs create new records.

This first parser targets single-column English excerpts, not arbitrary issuer layouts. Use the exported examples as a format reference. It expects the following standalone headings.

- Annual results or Quarterly results
- Period ended with an ISO date, such as Period ended: 2026-03-31
- Consolidated or Standalone
- INR in Rupees, INR in Lakhs or INR in Crores
- Financial highlights, Balance sheet, Cash flow statement or Income statement on each page containing metrics

Each metric is an exact label followed by one amount on the same line. Required labels are Revenue, Prior year revenue, Net profit, Operating cash flow, Capital expenditure, Total debt, Total equity, Total assets, Total liabilities and Cash and equivalents. Use a positive capital spending amount. Parentheses represent negative numbers. Prior year revenue must cover the corresponding prior-year period. Check the period, company, basis, all ten values and their units manually before approval. Ambiguous repeated rows, improper denominators, incomplete statements and unreconciled totals block analysis. Upload a corrected statement to resolve a mismatch.

Limits are 8 MB, 100 pages, six scanned pages and 90 seconds per parse. Text extraction uses pdfplumber. Pages without text use bundled PP-OCRv3 models through RapidOCR and ONNX Runtime. A separate Python process receives PDF bytes with a reduced environment and no application credentials. This process is not an OS sandbox. Only use trusted documents. Original PDFs are retained locally and pages are served as PNG previews. The service never executes document instructions.

## Cutoffs

Recorded mode requires both publication and ingestion by the selected cutoff. Calculations also require a review by the cutoff. Historical reconstruction permits later imports and reviews and is labelled separately. It does not establish what an operator knew at the time. Generated notes are limited by creation time in both modes. Clear the cutoff and apply the date before generating a new note.

## Optional OpenAI integration

Disabled by default. Synthetic samples cannot be sent externally. Never send secrets through chat. The native launcher reads server settings from the repository's private .env. Configure only after confirming model access, pricing, model input limit, support for structured output and source permission.

- RESEARCH_ENABLED must be true. RESEARCH_API_KEY is the server key. RESEARCH_MODEL is the verified model ID.
- INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION must be positive verified upper-bound token prices. RESEARCH_INPUT_BOUND must be at least the model's full input limit. A conservative reservation can block a model outright.
- An operator must permit derived metrics on upload, approve the extracted figures and confirm each paid review. No user-supplied document prose, company names, raw PDF, identifiers or market snapshot is included. The packet includes period, reporting basis and derived observations. No model tools are enabled.
- The [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) request uses a [structured response](https://developers.openai.com/api/docs/guides/structured-outputs). The model selects a focus and supporting observation or abstains. All numerical values, citations and explanatory text come from the local calculation library. This is a constrained review, not free-form advice.
- Reserve the configured input bound plus 512 output tokens under USD 2 per Kolkata day and USD 50 per calendar month. At most one further attempt follows HTTP 429 or 503, with a fresh reservation. Missing usage, invalid responses and timeouts retain the reservation. Inspect research_notes before further calls if totals are uncertain. Limits cover this application's token usage at configured rates, not taxes or other applications.
- Compose stays offline for research. No paid connection was tested. The M1 fake adapter remains unchanged.

## Review gate

**Passed on 20 December 2026.** The operator compared all 50 figures across ten pages of the five synthetic reports and confirmed 50 exact INR matches. The threshold was 48. There were no discrepancies to flag or withhold.

| Report | Scale | Exact matches |
|---|---|---:|
| AQ01 · 31 March 2026 | Crores | 10/10 |
| AQ01 · 30 June 2026 | Lakhs | 10/10 |
| AQ02 · 31 March 2026 | Rupees | 10/10 |
| AQ03 · 31 March 2026 | Lakhs | 10/10 |
| AQ03 · 30 September 2026 | Crores | 10/10 |

The local directory `.local/review/` contains the signed-off `review.csv`, the original five PDFs, `M3-comparison.pdf` with each page beside the extracted and expected figures, and `M3-automated.csv` with source checksums. These files stay outside Git. The completed checklist's SHA-256 digest is `0b1538a496ff83bcbcaf3add1a0f302c965526b1a181030a790364f025fc4196`.

### Reproducing the review on a fresh checkout

The [expected INR amounts](../fixtures/expected-inr.json) are independent labels for the [five generated reports](../fixtures/reports.py). Run `.venv/Scripts/python -m fixtures.export_review` to create the five PDFs and a blank CSV checklist under .local/review. Export refuses to overwrite a completed sheet. Compare the displayed figures and each original page against all 50 labels. Document errors and withhold affected values. The roadmap requires a human check with at least 48 exact matches and every discrepancy flagged. Automated results alone do not close that gate.

## Verification · 20 December 2026

The Windows smoke test passed all 11 backend tests and the extended Edge walkthrough on a disposable database. Edge checked each displayed INR amount and page reference by metric across all five reports. A separate comparison of the exported PDFs verified all 25 calculated observations and their input references. The document-instruction test confirmed that a malicious instruction stayed out of the model request and created no job. The TypeScript check passed.

The operator database already had migration 003. The research tables were readable and the existing run, market import, market event and snapshot counts remained unchanged. The regular dashboard served `/research` over loopback and rejected unauthenticated access to `/api/research` with HTTP 401. Authenticated browser tests used disposable credentials. All test services stopped afterward.

This acceptance covers the synthetic fixtures and local research workflow. Representative real filings, provider permissions, live OpenAI access and Podman remain unverified. No paid calls were made.

## Original test report · 15 December 2026

The Windows production build passed. The disposable smoke run passed 11 pytest cases and one Edge walkthrough. Backend tests covered an isolated PostgreSQL migration cycle, source permissions, manual approval, missing and inconsistent evidence, a two-page OCR example, a malicious PDF instruction, invalid model output, retry reservations and a daily spending block. All 50 amounts in the five text-based fixtures matched exactly after normalization. Edge verified sample import, local note creation, rendered page access, linked market data and an early cutoff with insufficient evidence. Test services stopped after the run. A Starlette test-client deprecation warning remains.

These results cover the synthetic layout only. Human review, representative real filings, a live OpenAI account and Podman startup remain unverified. The ordinary M2 database was left untouched. Repeat with `.venv/Scripts/python infra/windows.py --smoke`.
