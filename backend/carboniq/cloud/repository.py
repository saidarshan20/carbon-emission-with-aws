"""DynamoDB storage with tenant-scoped keys and conditional processing leases."""
from datetime import datetime, timezone
import json
import time
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key
from .errors import ApiError, LeaseBusy


def partition(org, run_id):
    return f"ORG#{org}#RUN#{run_id}"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class RunRepository:
    def __init__(self, table):
        self.table = table

    def get(self, org, run_id):
        item = self.table.get_item(Key={"PK": partition(org, run_id), "SK": "META"}, ConsistentRead=True).get("Item")
        if not item:
            raise ApiError(404, "Run not found.")
        return item

    def create(self, org, run_id, user, request):
        item = {"PK": partition(org, run_id), "SK": "META", "organization_id": org,
                "run_id": run_id, "created_by": user, "created_at": now_iso(),
                "status": "UPLOADING", "attempts": 0, **request}
        item.update(GSI1PK=f"ORG#{org}", GSI1SK=f"{item['created_at']}#{run_id}")
        try:
            self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
            return item
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            existing = self.get(org, run_id)
            same = ("input_sha256", "size_bytes", "file_name", "allow_reference")
            if any(existing.get(key) != request.get(key) for key in same):
                raise ApiError(409, "This request ID already belongs to a different upload.") from exc
            return existing

    def recent(self, org):
        return self.table.query(IndexName="RunsByOrganization", KeyConditionExpression=Key("GSI1PK").eq(f"ORG#{org}"),
                                ScanIndexForward=False, Limit=20).get("Items", [])

    def claim(self, org, run_id, version, owner, lease_seconds):
        item = self.get(org, run_id)
        if item["status"] in {"COMPLETED", "FAILED"}:
            return None
        if item.get("input_version_id") and item["input_version_id"] != version:
            return None
        now = int(time.time())
        try:
            response = self.table.update_item(
                Key={"PK": partition(org, run_id), "SK": "META"},
                UpdateExpression="SET #s=:processing, input_version_id=:v, lease_owner=:owner, lease_until=:until ADD attempts :one",
                ConditionExpression="(#s=:uploading OR #s=:retry OR (#s=:processing AND lease_until<:now)) AND (attribute_not_exists(input_version_id) OR input_version_id=:v)",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":processing": "PROCESSING", ":uploading": "UPLOADING", ":retry": "RETRYABLE",
                                           ":v": version, ":owner": owner, ":until": now+lease_seconds, ":now": now, ":one": 1},
                ReturnValues="ALL_NEW")
            return response["Attributes"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            current = self.get(org, run_id)
            if current["status"] in {"COMPLETED", "FAILED"} or current.get("input_version_id") != version:
                return None
            raise LeaseBusy("Run is already processing; retry this event later.") from exc

    def write_rows(self, org, run_id, rows):
        # Preflight every item before any writes. Leave room under DynamoDB's 400 KiB limit.
        items = []
        for row in rows:
            payload = json.dumps(row, separators=(",", ":"), ensure_ascii=True)
            if len(payload.encode()) > 300000:
                raise ApiError(422, "An activity result is too large to store. Reduce per-record metadata.")
            items.append({"PK": partition(org, run_id), "SK": f"ROW#{row['csv_record_number']:06d}", "payload": payload})
        with self.table.batch_writer() as writer:
            for item in items:
                writer.put_item(Item=item)

    def finish(self, org, run_id, owner, report, report_key, report_version):
        self.table.update_item(
            Key={"PK": partition(org, run_id), "SK": "META"},
            UpdateExpression="SET #s=:done, completed_at=:at, summary_json=:summary, report_key=:key, report_version_id=:version REMOVE lease_owner, lease_until, #err",
            ConditionExpression="#s=:processing AND lease_owner=:owner",
            ExpressionAttributeNames={"#s": "status", "#err": "error"},
            ExpressionAttributeValues={":done": "COMPLETED", ":processing": "PROCESSING", ":owner": owner,
                                       ":at": now_iso(), ":summary": json.dumps(report["summary"]), ":key": report_key, ":version": report_version})

    def fail(self, org, run_id, owner, message, *, retry=False):
        self.table.update_item(
            Key={"PK": partition(org, run_id), "SK": "META"},
            UpdateExpression="SET #s=:state, #err=:error REMOVE lease_owner, lease_until",
            ConditionExpression="#s=:processing AND lease_owner=:owner",
            ExpressionAttributeNames={"#s": "status", "#err": "error"},
            ExpressionAttributeValues={":state": "RETRYABLE" if retry else "FAILED", ":processing": "PROCESSING", ":owner": owner, ":error": message})

    def rows(self, org, run_id, *, after=None, limit=100):
        if self.get(org, run_id)["status"] != "COMPLETED":
            raise ApiError(409, "Results are available after processing completes.")
        query = {"KeyConditionExpression": Key("PK").eq(partition(org, run_id)) & Key("SK").begins_with("ROW#"),
                 "ConsistentRead": True, "Limit": limit}
        if after:
            query["ExclusiveStartKey"] = {"PK": partition(org, run_id), "SK": after}
        response = self.table.query(**query)
        return {"results": [json.loads(item["payload"]) for item in response.get("Items", [])],
                "next_cursor": response.get("LastEvaluatedKey", {}).get("SK")}

    def abandon(self, org, run_id, version):
        """Mark exhausted async events failed, without interrupting an active lease."""
        try:
            self.table.update_item(
                Key={"PK": partition(org, run_id), "SK": "META"},
                UpdateExpression="SET #s=:failed, #err=:error REMOVE lease_owner, lease_until",
                ConditionExpression="attribute_exists(PK) AND #s<>:done AND #s<>:failed AND (attribute_not_exists(input_version_id) OR input_version_id=:v) AND (attribute_not_exists(lease_until) OR lease_until<:now)",
                ExpressionAttributeNames={"#s": "status", "#err": "error"},
                ExpressionAttributeValues={":failed": "FAILED", ":done": "COMPLETED", ":v": version,
                    ":now": int(time.time()), ":error": "AWS exhausted processing retries. Ask the administrator to inspect the worker logs, then create a new run."})
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            current = self.get(org, run_id)
            if current["status"] not in {"COMPLETED", "FAILED"} and current.get("input_version_id", version) == version:
                raise LeaseBusy("Wait for the active processing lease before recording failure.") from exc

    @staticmethod
    def public(item):
        fields = ("run_id", "organization_id", "file_name", "created_at", "completed_at", "status", "error", "input_sha256", "factor_catalog_sha256")
        response = {key: item[key] for key in fields if key in item}
        response["size_bytes"] = int(item["size_bytes"])
        response["reference_preview_enabled"] = bool(item["allow_reference"])
        if "summary_json" in item:
            response["summary"] = json.loads(item["summary_json"])
        return response
