"""S3 event adapter with version pinning, hash checks, tenant enforcement and retries."""
from hashlib import sha256
import json
import logging
import re
from urllib.parse import unquote_plus
from uuid import uuid4
from ..csv_io import InputError, read_csv
from ..engine import calculate_csv
from ..schema import ACTIVITY_FIELDS
from .errors import ApiError
from .service import bounded_object, get_service, validate_id

logger = logging.getLogger(__name__)
KEY_PATTERN = re.compile(r"uploads/([A-Za-z0-9][A-Za-z0-9_-]{0,63})/([0-9a-f-]{36})/activity\.csv")


def process_record(record, service, owner):
    if not record.get("eventName", "").startswith("ObjectCreated:"):
        return "ignored"
    s3_event = record.get("s3", {})
    if s3_event.get("bucket", {}).get("name") != service.config.bucket:
        return "ignored"
    obj = s3_event.get("object", {})
    key = unquote_plus(obj.get("key", ""))
    match = KEY_PATTERN.fullmatch(key)
    if not match or not obj.get("versionId") or obj["versionId"] == "null":
        return "ignored"
    org, run_id = match.groups()
    validate_id(run_id)
    try:
        item = service.repository.get(org, run_id)
    except ApiError as exc:
        if exc.status == 404:
            return "ignored"
        raise
    if item["input_key"] != key:
        return "ignored"
    version = obj["versionId"]
    claimed = service.repository.claim(org, run_id, version, owner, service.config.lease_seconds)
    if not claimed:
        return "duplicate_or_superseded"
    try:
        data, _ = bounded_object(service.s3, service.config.bucket, key, version, service.config.max_upload_bytes)
        if len(data) != int(claimed["size_bytes"]) or sha256(data).hexdigest() != claimed["input_sha256"]:
            raise ApiError(422, "Uploaded content does not match the size/hash registered for this run. Create a new run.")
        activities = read_csv(data, ACTIVITY_FIELDS, max_rows=service.config.max_rows)
        if any(row["organization_id"] != org for row in activities):
            raise ApiError(403, "CSV organization_id must match the signed-in organization's assigned ID.")
        catalog, _ = service.catalog(claimed["factor_version_id"])
        if catalog.sha256 != claimed["factor_catalog_sha256"]:
            raise ApiError(422, "The pinned factor snapshot failed its integrity check.")
        report = calculate_csv(data, catalog, allow_reference=bool(claimed["allow_reference"]), max_rows=service.config.max_rows)
        # Cloud run identity is stable across retries; the engine remains unchanged.
        report.update(run_id=run_id, created_at=claimed["created_at"],
            storage={"mode": service.config.mode, "organization_id": org, "input_key": key, "input_version_id": version,
                     "factor_key": service.config.factor_key, "factor_version_id": claimed["factor_version_id"]})
        if service.config.mode == "demo":
            report["warnings"].append("AWS services were emulated locally; no live cloud resources or model calls were used.")
        report_bytes = json.dumps(report, ensure_ascii=True, separators=(",", ":")).encode()
        if len(report_bytes) > 64*1024*1024:
            raise ApiError(422, "The result report is too large. Upload fewer records per run.")
        service.repository.write_rows(org, run_id, report["results"])
        report_key = f"reports/{org}/{run_id}/report.json"
        response = service.s3.put_object(Bucket=service.config.bucket, Key=report_key,
            Body=report_bytes, ContentType="application/json")
        if not response.get("VersionId") or response["VersionId"] == "null":
            raise ApiError(503, "S3 versioning is required for result artifacts.")
        service.repository.finish(org, run_id, owner, report, report_key, response["VersionId"])
        return "completed"
    except (InputError, ApiError) as exc:
        if isinstance(exc, ApiError) and exc.status >= 500:
            service.repository.fail(org, run_id, owner, "Factor/storage service unavailable; AWS will retry.", retry=int(claimed["attempts"]) < 3)
            raise
        service.repository.fail(org, run_id, owner, str(exc))
        return "failed_validation"
    except Exception:
        retry = int(claimed["attempts"]) < 3
        service.repository.fail(org, run_id, owner,
            "Temporary AWS processing error; retry scheduled." if retry else "AWS processing failed after three attempts. Create a new run or ask the administrator to inspect logs.", retry=retry)
        logger.exception("Cloud processing failed; run_id=%s", run_id)
        raise


def handler(event, context):
    service = get_service()
    owner = getattr(context, "aws_request_id", None) or str(uuid4())
    return {"outcomes": [process_record(record, service, owner) for record in event.get("Records", [])]}
