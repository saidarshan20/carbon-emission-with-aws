"""S3 and Bedrock integration, separated from HTTP and the calculation engine."""
from functools import lru_cache
from hashlib import sha256
import json
import re
from uuid import UUID
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from ..factors import load_factors
from ..csv_io import InputError
from .config import CloudConfig
from .errors import ApiError
from .repository import RunRepository

SAFE_ORG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def validate_id(value):
    try:
        if str(UUID(value)) != value:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise ApiError(400, "A canonical UUID is required for the run/request ID.") from exc
    return value


def bounded_object(s3, bucket, key, version=None, max_bytes=10485760):
    args = {"Bucket": bucket, "Key": key}
    if version:
        args["VersionId"] = version
    response = s3.get_object(**args)
    body = response["Body"]
    try:
        if response["ContentLength"] > max_bytes:
            raise ApiError(422, "Stored file exceeds the processing size limit.")
        data = body.read(max_bytes+1)
    finally:
        body.close()
    if len(data) > max_bytes:
        raise ApiError(422, "Stored file exceeds the processing size limit.")
    return data, response.get("VersionId")


class CloudService:
    def __init__(self, config, s3, repository, bedrock=None):
        self.config, self.s3, self.repository, self.bedrock = config, s3, repository, bedrock

    def catalog(self, version=None):
        try:
            data, actual_version = bounded_object(self.s3, self.config.bucket, self.config.factor_key, version, 2*1024*1024)
            catalog = load_factors(data)
            if any(len(json.dumps(factor).encode()) > 8192 for factor in catalog.factors.values()):
                raise InputError("Factor metadata exceeds the cloud per-factor size limit.")
        except (ClientError, InputError) as exc:
            raise ApiError(503, "Publish a valid factor catalog to the versioned S3 factor key first.") from exc
        if not actual_version or actual_version == "null":
            raise ApiError(503, "S3 versioning must be enabled for the factor catalog.")
        return catalog, actual_version

    def create_upload(self, org, user, body):
        if not isinstance(body, dict):
            raise ApiError(400, "Expected a JSON object.")
        run_id = validate_id(body.get("request_id"))
        name, digest, size = body.get("file_name"), body.get("sha256"), body.get("size_bytes")
        if not isinstance(name, str) or not 1 <= len(name) <= 180 or not name.lower().endswith(".csv") or any(c in name for c in ("/", "\\", "\x00")):
            raise ApiError(400, "Provide a CSV base filename of at most 180 characters.")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ApiError(400, "Provide the file's lowercase SHA-256 hash.")
        if type(size) is not int or not 1 <= size <= self.config.max_upload_bytes:
            raise ApiError(400, "Upload size must be between 1 byte and 10 MiB.")
        reference = body.get("allow_reference", False)
        if type(reference) is not bool:
            raise ApiError(400, "allow_reference must be a JSON boolean.")
        # Retrying the same request keeps its original factor version.
        try:
            existing = self.repository.get(org, run_id)
        except ApiError as exc:
            if exc.status != 404:
                raise
            existing = None
        if existing:
            catalog_hash, version = existing["factor_catalog_sha256"], existing["factor_version_id"]
        else:
            catalog, version = self.catalog()
            catalog_hash = catalog.sha256
        key = f"uploads/{org}/{run_id}/activity.csv"
        item = self.repository.create(org, run_id, user, {"file_name": name, "input_sha256": digest,
            "size_bytes": size, "allow_reference": reference, "input_key": key,
            "factor_version_id": version, "factor_catalog_sha256": catalog_hash})
        result = {"run": self.repository.public(item)}
        if item["status"] == "UPLOADING":
            result["upload"] = self.s3.generate_presigned_post(
                Bucket=self.config.bucket, Key=key,
                Fields={"Content-Type": "text/csv"},
                Conditions=[{"Content-Type": "text/csv"}, ["content-length-range", size, size]], ExpiresIn=300)
        return result

    def report_url(self, org, run_id):
        item = self.repository.get(org, run_id)
        if item["status"] != "COMPLETED":
            raise ApiError(409, "The report is available after processing completes.")
        url = self.s3.generate_presigned_url("get_object", Params={"Bucket": self.config.bucket,
            "Key": item["report_key"], "VersionId": item["report_version_id"],
            "ResponseContentType": "application/json"}, ExpiresIn=300)
        return {"url": url, "expires_in": 300}

    def read_report(self, org, run_id):
        item = self.repository.get(org, run_id)
        if item["status"] != "COMPLETED":
            raise ApiError(409, "Select a completed run first.")
        data, _ = bounded_object(self.s3, self.config.bucket, item["report_key"], item["report_version_id"], 64*1024*1024)
        return json.loads(data)

    def chat(self, org, user, run_id, question):
        if not self.config.agent_id or not self.config.agent_alias_id or self.bedrock is None:
            raise ApiError(409, "The Bedrock assistant is not enabled in this deployment.")
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
            raise ApiError(400, "Enter a question of 1 to 1,000 characters.")
        if self.repository.get(org, run_id)["status"] != "COMPLETED":
            raise ApiError(409, "Select a completed run first.")
        # Tenant, user and selected run are bound server-side; never accept these from the model.
        session_id = sha256(f"{org}:{user}:{run_id}".encode()).hexdigest()
        response = self.bedrock.invoke_agent(agentId=self.config.agent_id, agentAliasId=self.config.agent_alias_id,
            sessionId=session_id, inputText=question.strip(), enableTrace=False,
            sessionState={"sessionAttributes": {"organization_id": org, "user_id": user, "run_id": run_id}})
        text = []
        for event in response["completion"]:
            if "chunk" in event:
                text.append(event["chunk"]["bytes"].decode("utf-8"))
            elif any(key.endswith("Exception") for key in event):
                raise ApiError(502, "The assistant could not complete this request. Try again.")
        answer = "".join(text)
        if not answer:
            raise ApiError(502, "The assistant returned no answer. Try again.")
        return {"answer": answer[:20000], "run_id": run_id,
                "notice": "AI suggestions require operational review; stored calculation results remain authoritative."}


@lru_cache(maxsize=1)
def get_service():
    config = CloudConfig.from_env()
    session = boto3.Session(region_name=config.region)
    s3 = session.client("s3", config=Config(signature_version="s3v4", retries={"max_attempts": 3}))
    repository = RunRepository(session.resource("dynamodb").Table(config.table))
    bedrock = session.client("bedrock-agent-runtime", config=Config(connect_timeout=3, read_timeout=24, retries={"max_attempts": 0})) if config.agent_id else None
    return CloudService(config, s3, repository, bedrock)
