# CarbonIQ

**Phase 2 local AWS practice mode is ready.** To try the new upload/storage/history workflow on your computer, follow [the Phase 2 local guide](docs/PHASE2_LOCAL_GUIDE.md). Nothing has been hosted or deployed on AWS. Future AWS region: **US East (N. Virginia), `us-east-1`**. The Phase 1 instructions below still work.

A working local foundation for carbon intelligence across Indian solar and wind facilities: React interface, FastAPI backend and a deterministic Python calculation engine. Phase 1 runs without an AWS account, AWS API calls or cloud costs.

The supplied business document defines the accounting requirements. Its Streamlit recommendation is superseded by the explicit React requirement in your implementation prompt. Original documents and datasets remain unchanged in `dataset and other/`.

## Run in VS Code (Windows PowerShell)

Open this project folder in VS Code. Use **Terminal > New Terminal**, then select the project's `.venv` interpreter with **Python: Select Interpreter**. Python 3.11+ and a current supported Node.js release are required; this workspace was checked with Python 3.14 and Node 26.

Dependencies have been installed in this workspace. For a fresh checkout, run from the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
cd frontend
npm.cmd ci
cd ..
```

Do not overwrite an existing `.env` with personal configuration. Directly invoking the virtual environment's Python avoids PowerShell activation-policy problems. `npm.cmd` similarly avoids script execution-policy errors.

**Terminal 1 — backend**, from the project root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn carboniq.api:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — frontend**, from the project root:

```powershell
cd frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. API documentation is at **http://127.0.0.1:8000/docs**; health is at **http://127.0.0.1:8000/api/health**. Stop each server with Ctrl+C. Both servers bind to loopback for local use.

1. Click **Explore the synthetic sample**, or upload `dataset and other/carbon_ai_synthetic_operational_activity.csv` and click **Validate & calculate**.
2. Initially, no supplied factors are approved. Missing and unapproved records remain unknown. This is expected.
3. To see experimental electricity calculations, select **Enable experimental reference preview**, then run the sample or upload again. That setting applies to the next run and does not approve factors.
4. Filter by facility and reporting month. Inspect row evidence, search or filter statuses, and open the read-only factor register.
5. Click **Export run JSON** to retain results, source metadata and integrity hashes. Reports are held in browser memory until refresh; the backend does not persist uploads or runs in Phase 1.

If port 8000 is already occupied, choose a different backend port and set `$env:CARBONIQ_API_TARGET="http://127.0.0.1:8001"` in the frontend terminal before starting Vite. The Vite development proxy forwards `/api` to the backend. `npm run preview` serves the compiled frontend only: it needs a separately configured API origin through `VITE_API_BASE_URL` and matching backend CORS configuration.

On this machine npm required the Windows trust store for the corporate certificate chain. If installation reports `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, run `$env:NODE_USE_SYSTEM_CA="1"` in the terminal and retry with a Node release that supports the system trust store. TLS verification remains enabled.

## Configuration and AWS credentials

The root `.env` exists and is ignored by Git. It includes local limits, allowed frontend origins, the region `us-east-1`, blank credential fields and `AWS_PROFILE=saidarshan.sahu`, matching the shared profile found on this machine. Credential values were not read or copied. A read-only AWS identity check confirmed authentication; deployment permissions and model access have not been verified.

For future AWS integration, use your shared profile, or fill `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` in the root `.env`; temporary credentials also require `AWS_SESSION_TOKEN`. When switching to explicit keys, remove or comment out `AWS_PROFILE` so the intended method is unambiguous. Never put AWS credentials in the frontend or a `VITE_` variable: those values are public in the compiled application. Deployed Lambda functions should use an IAM role instead of local keys.

Phase 1 only reads local configuration. Boto3 adapters and a local AWS simulation are now available in Phase 2; no cloud resources have been created. Practice mode uses dummy credentials rather than this profile. A VS Code AWS extension connection and a shared profile are different configuration surfaces, so we will verify SDK access before the AWS phase.

## Project structure and file purposes

```text
Carbon emission checker/
+-- backend/
|   +-- carboniq/
|   |   +-- __init__.py           # Engine/package version
|   |   +-- api.py                # Local HTTP routes and upload handling
|   |   +-- csv_io.py             # Strict CSV parsing and file-level errors
|   |   +-- engine.py             # Validation, Decimal calculations and summaries
|   |   +-- factors.py            # Factor catalog loading and snapshot hash
|   |   +-- schema.py             # CSV contract and activity/scope/unit mappings
|   |   +-- settings.py           # Environment-based local configuration
|   +-- tests/
|       +-- conftest.py           # Source-data fixtures and CSV builder
|       +-- test_engine.py        # Accounting, validation and duplicate checks
|       +-- test_api.py           # Uploads, errors, sample, limits and CORS
+-- frontend/
|   +-- src/
|   |   +-- App.jsx               # Upload, dashboard, ledger and factor register
|   |   +-- App.test.jsx          # Browser component workflow checks
|   |   +-- main.jsx              # React entry point
|   |   +-- styles.css            # Responsive interface styles
|   |   +-- test-setup.js          # DOM testing matchers
|   +-- index.html                # HTML entry point
|   +-- package.json              # Frontend dependencies and scripts
|   +-- package-lock.json         # Resolved frontend dependency versions
|   +-- playwright.config.js     # Browser test servers and Edge configuration
|   +-- e2e/workflow.spec.js      # Full browser upload, export and mobile checks
|   +-- vite.config.js            # Development proxy, build and test settings
|   +-- .env.example              # Public frontend settings only
+-- scripts/
|   +-- inspect_datasets.py       # Reproducible data/workbook/document inspection
+-- docs/
|   +-- DATASET_FINDINGS.md       # Findings, mappings and validation rules
|   +-- dataset-inspection.json   # Generated counts, schemas and factor comparisons
|   +-- business-requirements-extract.txt # Extract of the supplied DOCX
|   +-- AWS_NEXT_STEPS.md         # Proposed next phase, without deployment
+-- dataset and other/            # Original supplied source files
+-- .env                         # Local configuration, ignored by Git
+-- .env.example                 # Template; credential values are blank
+-- .gitignore                   # Excludes credentials, caches and build output
+-- pyproject.toml               # Python package, dependencies and pytest configuration
+-- requirements.txt             # Development installation entry point
+-- requirements-lock.txt        # Installed Phase 1/2 Python dependency snapshot
+-- README.md
```

Generated virtual environments, caches, build output and screenshots are omitted. To reproduce the Python snapshot on the tested Python/platform, install `requirements-lock.txt`, then install the project with `pip install --no-deps -e .`. The snapshot is not a cross-platform lock: supported Python versions may need their own resolved dependency set.

## Calculation contract

`carboniq.engine.calculate_csv(csv_bytes, factor_catalog, allow_reference=False)` has no HTTP, filesystem, pandas, AWS or LLM dependency. A future Lambda handler can load bytes from S3 and call this same function.

The formula is **quantity × compatible emission factor**. There are no automatic unit conversions, inferred factors, illustrative fuel factors or avoided-emissions deductions. Exact Decimal kilogram values are returned as JSON strings. The dashboard converts them to numbers for display and formats tonne subtotals; the exported report retains the exact engine values.

The CSV must have all 20 operational columns, including source/QA metadata; extra columns are preserved but ignored for calculations. Empty fields are rejected except `scope3_category`, which must match the selected scope/activity mapping. One row represents one monthly aggregate per organization, facility and activity. Every occurrence of a duplicate ID or duplicate monthly aggregate is excluded. Separate transactions must first be consolidated to this contract.

Each result contains the original normalized activity, logical CSV record number, status, messages, factor snapshot, approval basis, gas basis and `emissions_kg` (or null). A run records UTC timestamp, engine version, unique run ID and SHA-256 hashes of the raw uploaded CSV and factor catalog. Group summaries cover facility, scope and month. UI ledger search/status filters affect the table; facility/month filters affect the selected dashboard subtotals.

| Status | Meaning |
| --- | --- |
| `calculated` | Compatible factor explicitly marked `APPROVED`, with source and source location |
| `calculated_reference` | Unapproved `REFERENCE_REVIEW_REQUIRED` factor used after explicit preview opt-in |
| `factor_missing` | Known factor key but no populated value; emissions remain null |
| `factor_review_required` | Populated factor has not been approved/allowed for this run |
| `invalid` | Activity or factor compatibility validation failed |
| `duplicate` | Duplicate ID or monthly aggregate; every occurrence excluded |

Factor status is a local catalog assertion, not independent certification. No supplied row is automatically approved. Catalog changes should be reviewed, documented and versioned; the local interface intentionally cannot approve or edit factors.

Approved CO₂, approved CO₂e, reference CO₂ and reference CO₂e are separate subtotals. An empty bucket is **null**, not zero. Even 100% calculated row coverage does not establish inventory completeness. `inventory_complete` stays false pending an assessed organizational boundary and source coverage. This project does not produce regulatory-ready inventories.

## Dataset findings

- **768 synthetic operational records**, four Indian facilities, eight monthly activities, April 2023–March 2025. No duplicate IDs, duplicate monthly aggregates or missing required values were found. The 384 blank Scope 3 category cells belong to Scope 1/2 rows and are expected.
- **Nine factor entries:** seven missing values; two CO₂-only grid references requiring review. Both match CEA `Results!M14` and `Results!N14` to the lookup's nine decimal places.
- **Default run:** 672 `factor_missing`, 96 `factor_review_required`, no calculated emissions.
- **Opt-in reference run:** 96 calculated electricity records (12.5% record coverage), 672 unresolved records; **1,192,070.7338662571 kg CO₂ reference subtotal**, entirely synthetic activity. This is not CO₂e or a complete footprint.
- **Australian reference:** 809 rows, including 670 facility rows and 139 corporate totals; CP1252 encoding, comma-formatted numeric fields, multiline column names and missing-value dashes. Keep it separate and exclude corporate totals from facility comparisons. Its notes also identify duplicate reporting of Callide C under two reporting entities.

See [detailed findings](docs/DATASET_FINDINGS.md) and [machine-readable inspection](docs/dataset-inspection.json).

## Test and inspect

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\inspect_datasets.py
cd frontend
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
```

Backend tests include exact reference/approved calculations, separate gas buckets, zero quantities, missing values, malformed files, invalid periods/units/factor applicability, duplicate exclusion and the full supplied CSV. Frontend tests exercise upload, explicit reference opt-in, unknown emissions, table filtering and API failure handling. End-to-end tests use the installed Microsoft Edge browser and start local servers when needed; the config expects the root `.venv` on Windows. Inspection regenerates the JSON findings and document extract.

Verified results: **87 backend tests, 8 frontend/component tests and 5 browser workflows passed**. The React production build passed. Desktop and 390px mobile layouts were checked; the export preserves exact engine subtotals and null missing emissions.

The backend suite initially encountered the execution sandbox's Windows temporary-directory restriction; rerunning outside that sandbox passed. Normal local VS Code execution does not use that sandbox. The installed Starlette version reports an upstream deprecation warning for its HTTPX-based test client; it does not affect the passing tests.

## Next phase

See [AWS next steps](docs/AWS_NEXT_STEPS.md). The AWS storage/worker adapters, authenticated API adapter and stored-results retrieval are now implemented and tested in local emulation. Live AWS connection, website hosting and live AI remain separate future decisions; the original Agents product also has an availability change explained in the roadmap. Deployment or any cloud spend requires your explicit approval. No code has been pushed to Git.
