"""Local configuration; cloud credentials do not belong in application source."""

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
DATA_DIR = ROOT / "dataset and other"
FACTOR_PATH = Path(os.getenv("CARBONIQ_FACTOR_PATH", str(DATA_DIR / "carbon_ai_emission_factor_lookup_template.csv")))
if not FACTOR_PATH.is_absolute():
    FACTOR_PATH = ROOT / FACTOR_PATH
SAMPLE_PATH = DATA_DIR / "carbon_ai_synthetic_operational_activity.csv"
ALLOWED_ORIGINS = os.getenv("CARBONIQ_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
MAX_UPLOAD_BYTES = int(os.getenv("CARBONIQ_MAX_UPLOAD_BYTES", "10485760"))
MAX_ROWS = int(os.getenv("CARBONIQ_MAX_ROWS", "10000"))
