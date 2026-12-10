# AWS integration status and later decisions

**Current instruction: try the project locally first; do not host or deploy it on AWS.** The future region is **US East (N. Virginia), `us-east-1`**. Nothing in this repository automatically deploys resources.

The Phase 2 adapters and local practice environment are implemented. Start with [the local guide](PHASE2_LOCAL_GUIDE.md). Boto3 calls are tested against Moto's S3/DynamoDB emulation; the Lambda worker runs locally against that simulated storage.

## Ready locally

- Versioned object upload, factor snapshots, exact hash/size verification and report artifacts.
- DynamoDB run state, individual rows, saved history and paginated retrieval.
- Duplicate-event exclusion, conditional processing leases, retries and a final-failure handler.
- Organization isolation at the HTTP boundary, CSV worker and result-read paths.
- React local practice mode with upload progress, saved-run reopening and stored run insights.
- Optional Cognito sign-in and Classic Bedrock action-group adapters, prepared but not connected live.
- A native CloudFormation template and a self-contained Lambda ZIP builder, both checked locally. No AWS CLI or SAM CLI is required to try the local application.

## A later live AWS connection

Using AWS services and hosting the React website are separate choices. The React interface could keep running on your computer while its backend connects to real AWS services. **Neither real cloud resource creation nor website hosting is being done now.**

When you choose to proceed, first review a concrete resource plan and costs. Then validate deployment permissions in the intended account/region, upload the reviewed Lambda artifact to a private artifact bucket, deploy the reviewed template, publish the factor CSV to its versioned S3 key, and create a demo Cognito user with an administrator-assigned organization ID. Real API, S3 event delivery, IAM and Cognito checks still need a controlled cloud smoke test at that point.

The current template describes a private encrypted/versioned S3 data bucket, an on-demand DynamoDB table, API Gateway HTTP API, Cognito user pool/client, API/worker/failure Lambdas, scoped IAM roles, seven-day log retention and a worker-error alarm. The data bucket, table and user pool are retained if the stack is deleted; deleting a stack will therefore not automatically erase data or eliminate every storage charge.

The template's optional monthly budget alert is disabled unless an email recipient is supplied. It covers the **whole account** at USD 5/month, not a project-only spending limit. Alerts do not stop spending. No budget or notification recipient has been configured.

Do not choose a free-tier assumption without checking the account. Later cost estimation must include storage and versions, requests, DynamoDB writes/reads, Lambda compute, API calls, logs/alarms, sign-in usage and any model tokens. Official pricing: [S3](https://aws.amazon.com/s3/pricing/), [DynamoDB](https://aws.amazon.com/dynamodb/pricing/), [Lambda](https://aws.amazon.com/lambda/pricing/), [API Gateway](https://aws.amazon.com/api-gateway/pricing/), [Cognito](https://aws.amazon.com/cognito/pricing/), [Bedrock](https://aws.amazon.com/bedrock/pricing/). Current local practice uses no billable AWS resources.

## Bedrock service change

The original prompt named Amazon Bedrock Agents. AWS now calls that product **Agents Classic**, and closed it to new customers on July 30, 2026. Existing eligible accounts can continue using it; new agent development should evaluate AgentCore. [AWS notice](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-classic-maintenance-mode.html).

The prepared optional Classic resources are disabled by default and intentionally produce two maintenance warnings in the local template check. Account eligibility, model availability and model access have not been verified. The template rejects enabling AI with placeholder model settings. Before any live AI step, choose a supported approach and model, review regional access and costs, and authorize the calls. The current synchronous HTTP adapter has a 29-second request budget; longer AI workflows would need asynchronous handling.

The stored-results retrieval function remains reusable regardless of the eventual AI orchestration choice. Any future agent must retrieve actual stored results, keep gas/approval subtotals separate, disclose missing coverage and avoid invented factors or guaranteed savings.

## Validation boundaries

The Lambda artifact bundles Boto3 and its dependencies rather than partially overriding the runtime SDK. It excludes local `.env`, user credentials, FastAPI, Moto and frontend files. [AWS packaging guidance](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html).

S3 may deliver duplicate event notifications, so successful local duplicate-event tests are part of the preparation. Actual event delivery and IAM are not reproduced by the practice server. [S3 notification behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html).

The calculation engine, missing-factor policy and synthetic-data labels are shared with Phase 1. This phase does not approve the two CEA factors or supply the seven missing factors. Australian benchmarking and assessed organizational inventory completeness also remain outside the local AWS integration step.
