"""Local HTTP adapter. Future S3/Lambda code should call engine.calculate_csv directly."""

from typing import Annotated
import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from . import __version__, settings
from .csv_io import InputError
from .engine import calculate_csv
from .factors import load_factors

app = FastAPI(title="CarbonIQ local API", version=__version__)
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
logger = logging.getLogger(__name__)


def calculate(data: bytes, allow_reference: bool) -> dict:
    try:
        catalog = load_factors(settings.FACTOR_PATH.read_bytes())
    except (OSError, InputError):
        logger.exception("Unable to load the configured factor catalog")
        raise HTTPException(503, "Factor catalog is unavailable or invalid. Check backend configuration.")
    try:
        return calculate_csv(data, catalog, allow_reference=allow_reference, max_rows=settings.MAX_ROWS)
    except InputError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/health")
def health():
    return {"status": "ok", "version": __version__, "mode": "local"}


@app.get("/api/factors")
def factors():
    try:
        catalog = load_factors(settings.FACTOR_PATH.read_bytes())
    except (OSError, InputError):
        raise HTTPException(503, "Factor catalog is unavailable or invalid.")
    return {"sha256": catalog.sha256, "factors": list(catalog.factors.values())}


@app.post("/api/calculate")
async def upload(file: Annotated[UploadFile, File()], allow_reference: Annotated[bool, Form()] = False):
    try:
        if not file.filename or not file.filename.lower().endswith(".csv"):
            raise HTTPException(415, "Upload an operational activity .csv file.")
        data = await file.read(settings.MAX_UPLOAD_BYTES + 1)
        if len(data) > settings.MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File exceeds the {settings.MAX_UPLOAD_BYTES:,} byte upload limit.")
        return await run_in_threadpool(calculate, data, allow_reference)
    finally:
        await file.close()


@app.post("/api/sample")
def sample(allow_reference: Annotated[bool, Form()] = False):
    try:
        data = settings.SAMPLE_PATH.read_bytes()
    except OSError as exc:
        raise HTTPException(503, "Bundled synthetic sample is unavailable.") from exc
    return calculate(data, allow_reference)
