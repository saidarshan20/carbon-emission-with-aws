# Phase 2: try the AWS workflow on your computer

**Nothing is hosted or deployed on AWS.** Your requested future region is **US East (N. Virginia), `us-east-1`**. This version lets you try the AWS-shaped workflow locally before deciding whether to use real cloud resources.

## What has changed?

Phase 1 calculated a CSV and held the result in the browser. Phase 2 practice mode adds a file-storage step, background processing, stored run history and retrieval of saved results. The Python calculation engine and accounting rules are reused.

| Part | In local practice mode | Later, if you choose real AWS |
| --- | --- | --- |
| Website | React running on your computer | Hosting remains a separate decision |
| Backend API | Python running on your computer | API Gateway and Lambda adapters are prepared |
| File storage | Moto simulates S3 in memory | Private, encrypted, versioned S3 bucket |
| Processing | Calls the Lambda worker code locally | S3 event invokes the worker Lambda |
| Results | Moto simulates DynamoDB in memory | DynamoDB stores runs and individual results |
| Account boundary | Fixed fictional demo organization `GPE-SYN-001` | Cognito sign-in supplies an administrator-assigned organization |
| Run insights | Reads saved results and factor evidence | Same retrieval tool can support an AI assistant |
| AI chat | Disabled; no model calls | Must review the supported Bedrock approach and costs first |

Moto is a Python library that imitates AWS responses. We use **dummy credentials** with it. It is not a connection to your AWS account. The local practice server does not load the root `.env` or use your real AWS keys.

## Start it in VS Code

The dependencies are installed in this workspace. On a fresh setup, install them from the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev,cloud-dev]'
cd frontend
npm.cmd ci
cd ..
```

Open two terminals from the project root.

**Terminal 1: local practice backend**

```powershell
.\.venv\Scripts\python.exe scripts\run_cloud_demo.py
```

**Terminal 2: React practice interface**

```powershell
cd frontend
npm.cmd run dev:demo
```

Open **http://127.0.0.1:5174**. The practice API runs at **http://127.0.0.1:8001** and its interactive API documentation is at **http://127.0.0.1:8001/docs**. Both processes bind to your computer's loopback interface. Stop them with Ctrl+C in their terminals.

The original Phase 1 commands still use ports 8000 and 5173. Practice mode uses separate ports, so both versions can be tried without changing the original workflow. If a port is already occupied, stop the older process using that port before restarting it. Do not expose the practice backend publicly: its demo identity is intentionally fixed, rather than a real sign-in system.

## What to click

1. Look for the green **AWS practice mode — running on your computer** banner.
2. Select **Enable experimental reference preview** if you want experimental electricity figures, then click **Explore the synthetic sample**.
3. The file is saved to simulated S3. The processing worker validates it, runs the existing engine, saves individual rows in simulated DynamoDB, and saves a full report in simulated S3.
4. The result appears on the dashboard. The supplied data still produces 96 reference electricity calculations and 672 missing-factor records. Factors have not been invented or approved by this phase.
5. Refresh the browser. Your result is available in **Saved runs**; click its entry to reopen it without uploading or recalculating.
6. Select **Run insights** to retrieve the stored coverage, facility summaries and factor evidence. These are deterministic stored-data views, not an AI-generated answer.
7. Use **Export run JSON** to keep a copy on your computer. The export includes file/factor integrity hashes, object version IDs and `storage.mode="demo"`, clearly marking local emulation.
8. Try uploading the original operational activity CSV. The upload must use organization ID `GPE-SYN-001` in this practice environment. A file belonging to another organization is rejected by the worker.

**Practice runs survive a browser refresh, but stopping/restarting the backend clears the simulated storage.** Export reports you want to keep. Real DynamoDB/S3 persistence is not being claimed for this mode.

## What happens behind the scenes?

```mermaid
flowchart LR
  subgraph PC[Everything below runs on your computer]
    UI[React interface] --> API[Local API]
    API --> S3[Simulated S3 upload]
    S3 --> Worker[Existing Lambda worker code]
    Worker --> Engine[Deterministic carbon engine]
    Engine --> DB[Simulated DynamoDB results]
    Engine --> Report[Simulated S3 report]
    API --> DB
    API --> Report
    UI --> Insights[Stored run insights]
    Insights --> Report
  end
```

The practice API explicitly triggers the worker after an upload because Moto does not provide the deployed Lambda execution environment. That tests our handler's behavior; it does not prove AWS's real event delivery, IAM, Cognito JWT verification or regional model access.

## Important safeguards implemented

- Uploads register a unique request ID, exact byte size and SHA-256 file hash. The worker verifies that the uploaded bytes match.
- Each run pins the exact S3 factor-object version and its hash before processing. Updating the factor catalog cannot change a run already created.
- Duplicate notifications do not create another calculation run. A conditional processing lease prevents two invocations from claiming the same input version at once.
- Results remain unavailable until processing is complete, even if a storage write fails midway. Retries rewrite deterministic row keys rather than appending duplicates.
- A final-failure handler is prepared for exhausted AWS retries and runtime timeouts. It does not overwrite completed runs or interrupt an active processing lease.
- Tenant keys are based on the trusted signed-in organization in the live API, not a request body's chosen organization. The worker also checks every CSV row's organization ID. Local practice fixes this identity to the fictional demo organization.
- Individual result rows are stored separately; the full report is not placed into one DynamoDB item. Rows can be read in pages of up to 100. Size checks bound CSV uploads (10 MiB), factor metadata and report artifacts.
- Every upload is a separate reporting run. Uploading the same file again under a new run ID does not add its totals to previous runs. Cross-run inventory consolidation remains future work.
- Missing factors remain null. Approved/reference results and CO₂/CO₂e stay separate. Synthetic data and incomplete inventory coverage remain visible.

## Files added for Phase 2

| File | Purpose |
| --- | --- |
| `backend/carboniq/cloud/config.py` | AWS configuration and local/demo mode marker |
| `backend/carboniq/cloud/service.py` | Boto3 connections, bounded S3 reads, upload policies, version-pinned report links and optional agent invocation |
| `backend/carboniq/cloud/repository.py` | DynamoDB run metadata, individual row storage, pagination and conditional processing state |
| `backend/carboniq/cloud/api.py` | API Gateway HTTP API adapter and trusted identity boundary |
| `backend/carboniq/cloud/worker.py` | S3 event validation and deterministic processing |
| `backend/carboniq/cloud/failure.py` | Records final async failures, including timeouts |
| `backend/carboniq/cloud/agent_tools.py` | Retrieves bounded, stored facts without calculating emissions through an LLM |
| `backend/carboniq/cloud/demo.py` | Local-only Moto server and simulated event delivery |
| `backend/tests/test_cloud.py` | Mocked AWS integration, failure, isolation and practice-server tests |
| `frontend/src/api.js` | Local/demo/AWS request handling and cloud upload/poll/download workflow |
| `frontend/src/AuthGate.jsx` | Prepared Cognito sign-in for a future live connection; unused in local practice |
| `frontend/src/CloudPanels.jsx` | Saved runs, stored insights and optional assistant panel |
| `frontend/src/api.test.js` | Upload, polling, sign-in and token-handling tests |
| `frontend/playwright.demo.config.js`, `frontend/e2e-demo/` | Full practice workflow tests on desktop/mobile |
| `scripts/run_cloud_demo.py` | Starts the local practice backend |
| `scripts/check_aws.py` | Optional, read-only identity check; not needed for local practice |
| `scripts/build_aws_package.py` | Creates a local ZIP of the engine, adapters and pinned Boto3 dependencies; does not upload it |
| `scripts/validate_infra.py` | Checks the future CloudFormation template locally |
| `infra/template.yaml` | Prepared resource definitions for a later AWS decision; never applied |

Verified on 25 November 2026: **87 backend tests, 8 frontend/component tests and 5 browser workflows passed**. The React production build and isolated Lambda-artifact import check passed. The local CloudFormation schema check reported zero errors and two acknowledged warnings for disabled Agents Classic resources.

## Testing commands

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\validate_infra.py
.\.venv\Scripts\python.exe scripts\build_aws_package.py
cd frontend
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
npm.cmd run test:e2e:demo
```

The browser checks cover reference preview, real CSV upload, reopening the same stored run after refresh, exact exports, evidence retrieval, desktop/mobile layout and the original Phase 1 workflow. A practice-server integration test explicitly blocks real Boto3 networking while exercising the sample and upload paths. This guards against an accidental fallback to real AWS calls in practice mode.

The template has no schema/relationship errors, but its optional **Agents Classic** resources produce two maintenance warnings. They are disabled by default. This is an acknowledged service-availability constraint, not a warning hidden by the validator. The installed Starlette test client also reports its existing HTTPX deprecation warning.

## AI availability needs a separate decision

As of July 30, 2026, **Amazon Bedrock Agents Classic is closed to new customers**. Existing eligible accounts can continue using it. AWS recommends AgentCore for new agent development. See the [AWS maintenance notice](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-classic-maintenance-mode.html).

The optional Classic adapter/template is kept for compatibility with the original project prompt and accounts that already qualify. It is disabled and cannot be enabled with the placeholder model configuration. Your account's eligibility and model access have not been checked. For a new account, we should review an AgentCore or other supported Bedrock approach before implementing the live AI step. No model has been selected or invoked, and the local UI does not pretend the stored insights are AI chat.

## What has not happened

No AWS hosting, CloudFormation stack creation, S3 upload to your account, DynamoDB provisioning, Cognito user creation or Bedrock model invocation has occurred. The earlier identity check only confirmed that your shared profile can authenticate. No Git push has been made. Hosting and real cloud integration remain later decisions, under your explicit instruction to try locally first.
