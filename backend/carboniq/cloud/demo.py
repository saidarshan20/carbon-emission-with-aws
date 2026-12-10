"""Loopback-only AWS practice server. Moto intercepts S3/DynamoDB calls; no real AWS credentials are used."""
from contextlib import asynccontextmanager
import json
import logging
import re
from pathlib import Path
from urllib.parse import quote
import boto3
from botocore.config import Config
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from moto import mock_aws
from starlette.requests import Request
from .api import route
from .config import CloudConfig
from .errors import ApiError
from .repository import RunRepository
from .service import CloudService, validate_id
from .worker import process_record

ROOT = Path(__file__).resolve().parents[3]
DEMO_ORG = "GPE-SYN-001"
logger = logging.getLogger(__name__)


def seed_service(session, config, factor_bytes):
    s3 = session.client("s3", endpoint_url=f"https://s3.{config.region}.amazonaws.com", config=Config(signature_version="s3v4"))
    args = {"Bucket": config.bucket}
    if config.region != "us-east-1":
        args["CreateBucketConfiguration"] = {"LocationConstraint": config.region}
    s3.create_bucket(**args)
    s3.put_bucket_versioning(Bucket=config.bucket, VersioningConfiguration={"Status": "Enabled"})
    s3.put_object(Bucket=config.bucket, Key=config.factor_key, Body=factor_bytes, ContentType="text/csv")
    dynamodb = session.resource("dynamodb", endpoint_url=f"https://dynamodb.{config.region}.amazonaws.com")
    table = dynamodb.create_table(TableName=config.table, BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"} for key in ("PK", "SK", "GSI1PK", "GSI1SK")],
        KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
        GlobalSecondaryIndexes=[{"IndexName": "RunsByOrganization", "KeySchema": [{"AttributeName": "GSI1PK", "KeyType": "HASH"}, {"AttributeName": "GSI1SK", "KeyType": "RANGE"}], "Projection": {"ProjectionType": "ALL"}}])
    return CloudService(config, s3, RunRepository(table))


@asynccontextmanager
async def lifespan(app):
    # Explicit dummy credentials and Moto are both required. Never fall back to a real profile.
    with mock_aws():
        session = boto3.Session(aws_access_key_id="local-testing", aws_secret_access_key="local-testing", region_name="us-east-1")
        config = CloudConfig(bucket="carboniq-local-practice", table="carboniq-local-results", region="us-east-1", mode="demo")
        app.state.cloud = seed_service(session, config, (ROOT / "dataset and other/carbon_ai_emission_factor_lookup_template.csv").read_bytes())
        yield


app = FastAPI(title="CarbonIQ local AWS practice server", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5174", "http://localhost:5174", "http://127.0.0.1:5173", "http://localhost:5173"], allow_methods=["GET", "POST"], allow_headers=["content-type", "authorization"])


def created_event(service, key, version):
    return {"eventName": "ObjectCreated:Put", "s3": {"bucket": {"name": service.config.bucket}, "object": {"key": quote(key), "versionId": version}}}


def run_worker(service, key, version):
    record = created_event(service, key, version)
    for attempt in range(3):
        try:
            process_record(record, service, f"local-invocation-{attempt}")
            return
        except Exception:
            logger.exception("Local worker attempt failed")
    match = re.fullmatch(r"uploads/([^/]+)/([^/]+)/activity\.csv", key)
    if match:
        service.repository.abandon(*match.groups(), version)


@app.post("/api/demo/upload/{run_id}")
async def local_upload(run_id: str, request: Request, tasks: BackgroundTasks, file: UploadFile = File()):
    service = request.app.state.cloud
    try:
        validate_id(run_id)
        item = service.repository.get(DEMO_ORG, run_id)
        if item["status"] != "UPLOADING":
            raise ApiError(409, "This run is already processing or finished.")
        data = await file.read(service.config.max_upload_bytes + 1)
        if len(data) > service.config.max_upload_bytes:
            raise ApiError(413, "File exceeds the 10 MiB upload limit.")
        response = service.s3.put_object(Bucket=service.config.bucket, Key=item["input_key"], Body=data, ContentType="text/csv")
        tasks.add_task(run_worker, service, item["input_key"], response["VersionId"])
        return JSONResponse(status_code=201, content={"mode": "demo", "run_id": run_id})
    except ApiError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    finally:
        await file.close()


@app.get("/api/demo/report/{run_id}")
def local_report(run_id: str, request: Request):
    try:
        return request.app.state.cloud.read_report(DEMO_ORG, validate_id(run_id))
    except ApiError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@app.api_route("/api/{path:path}", methods=["GET", "POST"])
async def local_api(path: str, request: Request, tasks: BackgroundTasks):
    service = request.app.state.cloud
    raw = await request.body()
    if len(raw) > 12000:
        raise HTTPException(413, "JSON request is too large.")
    try:
        body = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "JSON must be UTF-8.") from exc
    event = {"rawPath": f"/api/{path}", "body": body,
        "queryStringParameters": dict(request.query_params),
        "requestContext": {"http": {"method": request.method}, "authorizer": {"jwt": {"claims": {
            "sub": "local-practice-user", "token_use": "id", "custom:organization_id": DEMO_ORG}}}}}
    try:
        status, payload = route(event, service)
        if path in {"health", "config"}:
            payload.update(mode="demo", notice="Local AWS emulation. No real AWS resources or AI calls. Data is cleared when this server stops.")
        if path == "runs" and request.method == "POST" and payload.get("upload"):
            payload["upload"]["url"] = f"/api/demo/upload/{payload['run']['run_id']}"
        if path.endswith("/report") and request.method == "GET":
            payload["url"] = f"/api/demo/report/{path.split('/')[1]}"
        if path == "sample" and status == 202 and payload["run"]["status"] == "UPLOADING":
            item = service.repository.get(DEMO_ORG, payload["run"]["run_id"])
            version = service.s3.head_object(Bucket=service.config.bucket, Key=item["input_key"])["VersionId"]
            tasks.add_task(run_worker, service, item["input_key"], version)
        return JSONResponse(payload, status_code=status, headers={"cache-control": "no-store"})
    except ApiError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
