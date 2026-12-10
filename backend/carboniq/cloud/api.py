"""API Gateway HTTP API payload-v2 adapter. JWT verification belongs to the authorizer."""
import base64
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
from uuid import uuid4
from botocore.exceptions import BotoCoreError, ClientError
from .errors import ApiError
from .service import SAFE_ORG, get_service, validate_id

logger = logging.getLogger(__name__)


def identity(event):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    org, user = claims.get("custom:organization_id"), claims.get("sub")
    if claims.get("token_use") != "id" or not user:
        raise ApiError(401, "Sign in with this application's Cognito account.")
    if not isinstance(org, str) or not SAFE_ORG.fullmatch(org):
        raise ApiError(403, "Your account needs an administrator-assigned organization ID.")
    return org, user


def body_json(event):
    raw = event.get("body") or "{}"
    if len(raw) > 12000:
        raise ApiError(413, "JSON request is too large. Upload CSV files directly to S3.")
    try:
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        result = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(400, "Malformed JSON request.") from exc
    if not isinstance(result, dict):
        raise ApiError(400, "Expected a JSON object.")
    return result


def route(event, service):
    org, user = identity(event)
    method = event.get("requestContext", {}).get("http", {}).get("method")
    path = event.get("rawPath", "").rstrip("/")
    if method == "GET" and path == "/api/health":
        return 200, {"status": "ok", "mode": "aws"}
    if method == "GET" and path == "/api/config":
        return 200, {"mode": "aws", "organization_id": org, "ai_enabled": bool(service.config.agent_id)}
    if method == "GET" and path == "/api/factors":
        catalog, version = service.catalog()
        return 200, {"sha256": catalog.sha256, "version_id": version, "factors": list(catalog.factors.values())}
    if method == "POST" and path == "/api/runs":
        return 201, service.create_upload(org, user, body_json(event))
    if method == "GET" and path == "/api/runs":
        return 200, {"runs": [service.repository.public(item) for item in service.repository.recent(org)], "limit": 20}
    if method == "POST" and path == "/api/sample":
        if org != "GPE-SYN-001":
            raise ApiError(403, "The bundled sample belongs to demo organization GPE-SYN-001. Upload a CSV for your own organization instead.")
        body = body_json(event)
        sample = Path(__file__).resolve().parents[1] / "assets" / "sample.csv"
        if not sample.is_file():
            sample = Path(__file__).resolve().parents[3] / "dataset and other" / "carbon_ai_synthetic_operational_activity.csv"
        if not sample.is_file():
            raise ApiError(503, "The deployment package does not contain the synthetic sample.")
        data = sample.read_bytes()
        result = service.create_upload(org, user, {"request_id": body.get("request_id", str(uuid4())),
            "file_name": "carbon_ai_synthetic_operational_activity.csv", "size_bytes": len(data),
            "sha256": sha256(data).hexdigest(), "allow_reference": body.get("allow_reference", False)})
        if result.get("upload"):
            service.s3.put_object(Bucket=service.config.bucket, Key=f"uploads/{org}/{result['run']['run_id']}/activity.csv", Body=data, ContentType="text/csv")
        return 202, {"run": result["run"]}
    match = re.fullmatch(r"/api/runs/([^/]+)(?:/(results|report|chat|insights))?", path)
    if match:
        run_id, action = validate_id(match[1]), match[2]
        if method == "GET" and action is None:
            return 200, service.repository.public(service.repository.get(org, run_id))
        if method == "GET" and action == "report":
            return 200, service.report_url(org, run_id)
        if method == "GET" and action == "results":
            query = event.get("queryStringParameters") or {}
            after = query.get("after")
            if after and not re.fullmatch(r"ROW#\d{6}", after):
                raise ApiError(400, "Invalid results cursor.")
            try:
                limit = int(query.get("limit", "100"))
            except ValueError as exc:
                raise ApiError(400, "Page limit must be an integer.") from exc
            if not 1 <= limit <= 100:
                raise ApiError(400, "Page limit must be between 1 and 100.")
            return 200, service.repository.rows(org, run_id, after=after, limit=limit)
        if method == "GET" and action == "insights":
            from .agent_tools import insights
            return 200, insights(service.read_report(org, run_id))
        if method == "POST" and action == "chat":
            return 200, service.chat(org, user, run_id, body_json(event).get("question"))
    raise ApiError(404, "API route not found.")


def handler(event, context):
    try:
        # Reject unauthenticated requests before loading any AWS clients.
        identity(event)
        status, payload = route(event, get_service())
    except ApiError as exc:
        status, payload = exc.status, {"detail": str(exc)}
    except (ClientError, BotoCoreError):
        logger.exception("AWS dependency error")
        status, payload = 503, {"detail": "An AWS service is temporarily unavailable. Try again."}
    except Exception:
        logger.exception("Unexpected API error")
        status, payload = 500, {"detail": "Request could not be completed. Ask the administrator to check this request's logs."}
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(payload)}
